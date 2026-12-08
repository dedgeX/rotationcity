"""Spike (throwaway): bundle coin pictures as small data: URIs for the artifact build.

Artifact pages can't load remote images, so each picture is fetched once, shrunk to 96px
WebP and written into chunk files of at most 120 pictures (the review limits data: URIs per file).

usage: python3 -I images.py <out_dir> <day_file.json>...
"""
import base64, concurrent.futures as cf, io, json, os, sys, urllib.request
from PIL import Image

# IPv6 to the API is broken on this network and Python tries it first (80 s per call); use IPv4 only.
import socket as _socket
_gai = _socket.getaddrinfo
_socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, _socket.AF_INET, *a, **k)


MAX_BYTES = 3_000_000


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"user-agent": "Mozilla/5.0 bagmig-spike"})
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES: return url, None
        im = Image.open(io.BytesIO(raw)); im.seek(0); im = im.convert("RGBA")
        im.thumbnail((96, 96))
        buf = io.BytesIO(); im.save(buf, "WEBP", quality=70)
        return url, "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return url, None


def main():
    out, files = sys.argv[1], sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    want = {}
    for f in files:
        d = json.load(open(f))
        for m, n in d["nodes"].items():
            if n.get("img") and (n["in_w"] >= 3 or n.get("src")): want[m] = n["img"]
    by_url = {}
    with cf.ThreadPoolExecutor(8) as ex:
        for url, uri in ex.map(fetch, sorted(set(want.values()))): by_url[url] = uri
    ok = {m: by_url[u] for m, u in want.items() if by_url.get(u)}
    mints = sorted(ok); index = {}
    for i in range(0, len(mints), 120):
        name = f"img_{i // 120}.json"
        json.dump({m: ok[m] for m in mints[i:i + 120]}, open(os.path.join(out, name), "w"))
        index[name] = len(mints[i:i + 120])
    json.dump(index, open(os.path.join(out, "img_index.json"), "w"))
    print(f"pictures: {len(ok)} of {len(want)} coins, {len(index)} files, "
          f"{sum(len(v) for v in ok.values()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

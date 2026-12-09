# Rotation City

**Where memecoin sellers went.** Every day we take a few thousand wallets that just sold one of
Solana's most-traded memecoins and watch what they buy over the next 24 hours. The result is drawn
as a city: each coin they rotated into is a building, and the tallest towers are where the most
sellers ended up.

Live: **https://rotationcity.fun**. Data by [CoinGecko API](https://www.coingecko.com/en/api)
(onchain, Solana). Built for the CoinGecko × Superteam "Long Tail" hackathon.

A price chart shows what a coin did. Rotation City shows what its crowd did next: whether sellers
went back to the same few coins, piled into a fresh launch, or scattered. It also tests whether that
crowd's next picks went anywhere (mostly they did not, see [What happened next](#what-happened-next)).

---

## Reading the map

| In the city | In the galaxy | Means |
|---|---|---|
| Tower height | Planet size | Wallets that bought the coin (linear: twice the height = twice the wallets) |
| Tower width | Glow size | Dollars those wallets spent on it |
| Colour | Glow colour | Risk tier: coin age × crowd size (see below) |
| District (ground tint) | n/a | Coin age: launch (under 24 h), fresh (1–3 days), midtown (3–30 days), old town |
| Little houses | Small dots | The next 45 coins after the top 25 |
| Crane | NEW badge | Launched in the 24 hours before the watch ended |
| Smoke | Orange dashed ring | One of the day's sold coins (a source) |
| Bolt | Bolt | Most buyers arrived inside one hour (see [Fleets](#fleets-and-launch-snipers)) |
| Arcs | Comet streams | For a selected coin: which coins its buyers had just sold, and where its sellers went |

Views: **Most bought**, **Rising** (biggest gain in share of buyers since the day before),
**New coins**, **Fleets**, **Copycats** (coins sharing one symbol). **Hide launch snipers** redraws
everything without the wallets tagged as snipers. **What happened next** colours each coin by its
price move the day after. **Play** runs through the days.

Counts are wallets, not people: one trader can run several wallets. Nothing here is advice.

---

## How CoinGecko API is used

Every number on the map comes from CoinGecko's onchain API (Solana network). No other data source.

| Step | Endpoint | What it gives us |
|---|---|---|
| Which coins are being sold | `/onchain/networks/solana/pools?sort=…`, `/trending_pools`, `/tokens/multi` | The day's most-traded memecoins, saved every 3 hours so past days are ranked from coins that were live then |
| Who sold them | `/onchain/networks/solana/tokens/{mint}/trades/range` | Every sell of those coins, hour by hour, so we can sample a few thousand sellers |
| What the sellers bought next | `/onchain/networks/solana/wallets/{wallet}/trades` | Each sampled wallet's trades in the 24 hours after it sold: the rotation itself |
| Coin facts | `/onchain/networks/solana/tokens/multi?include=top_pools`, `/tokens/{mint}/pools` | Name, symbol, image, market cap, liquidity, pool creation time (coin age) |
| What happened next | `/onchain/networks/solana/pools/{pool}/ohlcv/day` | Daily closes, for the price during the buying and the day after |

The key is used only by the scripts and the server worker; the browser loads static files and never
sees it. A 3,000-wallet day costs about 4,000 calls.

## How Solana is used

- **Onchain data:** the whole map is Solana DEX activity: real sells and buys by Solana wallets,
  across pump.fun, PumpSwap, Raydium, Meteora and the other venues CoinGecko indexes.
- **Wallet connection and transactions:** each coin's panel has a Jupiter swap box. You connect a
  Solana wallet and swap from the map; coins in the red tier open on selling (see
  [Swapping](#swapping)).

---

## The model

Everything below happens in [`research/spike/bubble_day.py`](research/spike/bubble_day.py) unless
another file is named. One run produces one *day file*: the coins, the flows between them, and the
counts behind both. No wallet address is ever written to a published file.

### 1. Which coins count as "sold"

A **day** is one UTC day of sells. The sold coins are the day's most-sold Solana memecoins:

- **Memecoin** means the token's pool is on a launchpad or meme venue (`pump-fun`, `pumpswap`,
  `raydium-launchlab`, `meteora-dbc`, `letsbonk-fun`) or its mint ends in `pump` / `bonk`.
  SOL, stablecoins, wrapped BTC and liquid-staking tokens are never counted as memecoins.
- **Candidates** come from CoinGecko's top Solana pools by 24 h volume and by transaction count
  (10 pages each) plus trending pools, merged with a rolling list that
  [`candidates.py`](research/spike/candidates.py) saves every 3 hours.
- **Ranking:** each candidate is probed for one hour of the day (14:00–15:00 UTC): distinct wallets
  that sold at least $50 of it. A coin qualifies with 10+ sellers and sellers at least 25% of
  buyers; up to 80 coins with the most sellers are kept (on a quiet day only 10–30 qualify). Ranking by sellers, not volume, keeps out wash-traded
  pools (hundreds of "buyers", a handful of sellers, millions in volume).

The **last 24 hours** view works the same way on live data: sells between 30 and 6 hours ago, ranked
by today's 24 h unique sellers, with a similar anti-wash rule (100+ sellers, sellers ≥ 25% of buyers,
at least $20 of volume per trader).

### 2. Which sellers

- For each sold coin, sells of $50 or more are collected from twelve 1-hour slices spread over the
  day (up to 600 trades per slice).
- Each wallet is assigned to the coin it **sold last** that day. That is its *source*.
- From this pool of distinct sellers (2,000 to 10,000 a day), **up to 3,000 are drawn at random**
  with a seed fixed per day, so a rerun draws the same wallets.

### 3. Following each seller

For each sampled wallet we read its swaps from its last sell to 24 hours later (one call, up to 300
swaps). A buy counts as a **rotation** when:

- it happened after the sell,
- the coin is not SOL, a stablecoin, wrapped BTC or a staking token (those are cash, not a pick),
- the coin is not the one the wallet just sold,
- it is worth at least $10.

Each wallet counts **once per coin**: its first buy of that coin, with the dollars of all its buys
of it.

**Bots are set aside.** A wallet with 300+ swaps in its 24 hours is treated as a bot and excluded
from every count (about 1 in 10 sampled wallets). They are reported, not hidden: the panel says how
many were dropped.

### 4. The city's numbers

| Field | Meaning |
|---|---|
| `in_w` | Wallets that rotated into the coin (tower height) |
| `in_usd` | Dollars they spent on it (tower width) |
| `out_w` | Sampled wallets whose last sell was this coin (sources only) |
| share | `in_w` ÷ wallets that bought anything that day |
| edge `s → d`, `w` | Wallets that sold `s` and then bought `d` (kept when 2+) |

Coins bought by fewer than 3 sampled wallets are dropped, except sources.

### 5. Coin labels

- **Age:** hours from the coin's first pool to the end of the watch. The first pool is the earliest
  `pool_created_at` among the coin's top pools ([`enrich.py`](research/spike/enrich.py)); using only
  the top pool would make a graduated pump.fun coin look brand new.
- **New coin:** under 24 hours old.
- **Rising:** change in share of buyers since the previous day, in points.
- **Copycats:** coins with the same symbol (case-insensitive). The one people most likely mean is the
  one with the deepest liquidity.
- **Parking coin:** in the day's top 20 on 3+ days and older than a week. Sellers park profits there;
  it says where money sits, not what's next.

### Fleets and launch snipers

Two different patterns, both about wallets moving together:

- **Fleet (bolt):** 12+ of a coin's buyers, and at least 60% of them, made their first buy inside
  one hour. Or its biggest source sent 8+ wallets, at least half of that flow, inside one hour. That reads as one call, a bundle or one
  trader's wallets, not a crowd.
- **Launch snipers** ([`retag.py`](research/spike/retag.py)): 8+ sampled wallets made their first
  buy of a coin within 10 minutes of its first pool (from 2 minutes before). Those wallets are
  tagged, and every count has a twin without them (`in_wc`, `in_usd_c`, `out_wc`, edge `wc`). That
  is what **Hide launch snipers** shows.

### What happened next

[`outcomes.py`](research/spike/outcomes.py) asks: if you had seen this map, would the crowd's picks
have kept going?

Sells happen on day D and buys are followed until the end of D+1, so a daily map is published at the
end of D+1. The honest test is the move **after** that:

```
next = close(D+2) / close(D+1) − 1     (daily USD close of the coin's top pool)
```

`next` is left empty until the D+2 candle has closed, so a partial day is never counted.

Pooled over the twelve days with a complete next day (Nov 25 – Dec 6, 2026), for coins **under a week old**:

| Wallets that rotated in | Median next-day move | Coins up |
|---|---|---|
| 2 to 4 | −4% | 590 of 2,125 |
| 5 to 9 | −5% | 542 of 1,938 |
| 10 to 24 | −9% | 313 of 1,199 |
| 25 or more | **−24%** | 116 of 545 |

The bigger the crowd that rotated into a young coin, the worse its next day. That is why the map
reads as **where bags end up**, not as a buy list. It is also where the colours come from:

| Colour | Tier | Median next-day move |
|---|---|---|
| Red | Under a week old, 25+ wallets | −24% |
| Orange | Under a week old, 10–24 wallets | −9% |
| Yellow | Under a week old, under 10 wallets | −4% |
| Blue | A week old or more | −2% |

The legend recomputes these medians from whatever days the site holds.

---

## Limits

- **A sample, not a census.** Up to 3,000 wallets a day out of 2,000–10,000 sellers of up to 80 coins.
  Small coins (2–4 wallets) are noisy one by one; read them in aggregate.
- **Twelve days is a short backtest.** The numbers are pooled over those days, in one market regime.
  More days are being collected; the medians on the site update as they land.
- **Survivor bias in backfilled days.** Days up to Dec 7, 2026 were collected after the fact, ranking
  candidates that were still trading at collection time. Coins that died in between are under-represented. Days collected as
  they happen, with the rolling candidate list, do not have this problem.
- **Wallets ≠ people.** One trader with ten wallets looks like ten sellers. The fleet and sniper tags
  catch the obvious packs, not all of them.
- **Prices are pool closes.** A coin's "next day" uses its top pool's daily close; thin pools move a
  lot on little volume.
- **The 300-swap bot cut is a blunt rule.** Some heavy human traders are dropped; some slow bots stay.

---

## Swapping

A coin's panel has a Jupiter swap box (Jupiter's own widget, run from your own wallet; we never hold funds or keys). Coins in the red tier (under a week old, 25+ wallets) open on selling the coin for SOL, because those fell hardest the next day; every other coin opens on buying it with SOL. Swaps made here carry a 0.5% referral fee to Rotation City, of which Jupiter keeps 20%. The fee is set in `JUP_REF` / `JUP_FEE` in `research/spike/bubbles/index.html`. Nothing on the map is advice.

## Privacy

- Published files hold coins, pools and counts. **No wallet address is ever published.**
- The collector keeps raw follow results locally for re-tagging, with each wallet replaced by a
  salted hash. That folder (`research/data/`) is git-ignored and never deployed.

---

## Running it

Python 3.10+, standard library only (plus Pillow for `images.py`). You need a CoinGecko API key with
onchain endpoints, in the environment as `CG_PRO_API_KEY`. Copy [`.env.example`](.env.example) to
`.env`, fill it in and `set -a; . ./.env; set +a`. Never commit `.env`.

```bash
cd research
set -a; . ../.env; set +a              # CG_PRO_API_KEY (or keep it in ~/.longtail.env for collect_loop.sh)
export BUBBLE_SLICES=12              # 1-hour seller slices per day

python3 -I spike/bubble_day.py data/bubbles/d3k 80 3000                  # last 24 hours
python3 -I spike/bubble_day.py data/bubbles/d3k 80 3000 2026-12-08 \
        data/bubbles/cands_merged.json                                    # one UTC day
python3 -I spike/retag.py   data/bubbles/d3k 10                           # launch-sniper tags
python3 -I spike/enrich.py  data/bubbles/d3k/day_*.json                   # coin age, liquidity
python3 -I spike/outcomes.py data/bubbles/d3k/outcomes.json data/bubbles/d3k/day_*.json
python3 -I spike/images.py  data/bubbles/d3k/img data/bubbles/d3k/day_*.json data/bubbles/d3k/bubbles.json
python3 -I spike/build_site.py data/bubbles/d3k /tmp/site                # static site
```

A 3,000-wallet day costs about 4,000 API calls.

To preview, serve the built folder: `python3 -m http.server -d /tmp/site 8000`.

## The continuous fetch

On the server a worker container runs [`research/spike/pipeline.sh`](research/spike/pipeline.sh)
in a loop (every 15 minutes):

- every 3 hours it saves the memecoins that are live, so later days are ranked from coins that were
  trading then, not only from today's survivors;
- it collects each UTC day once its sells have had 24 hours to be followed (after 01:00 UTC two days
  later), then refreshes the launch-sniper tags; a failed day is retried on the next cycles;
- every 12 hours it refreshes the last 24 hours view;
- once a day it fetches next-day prices for the four most recent days (older days are final);
- when anything changed it rebuilds the site into a new folder and switches a symlink, so visitors
  never see a half-written build.

About 14,000 API calls a day. Collection stops when the key has fewer than 40,000 calls left or after
`COLLECT_UNTIL`; the site stays up with the data it has.

## Deploying

One VPS, one Docker Compose file ([`deploy/compose.yml`](deploy/compose.yml)): Caddy serves the
current build with automatic HTTPS for `$DOMAIN`, and the worker keeps it fresh. Only the proxy
publishes ports.

```bash
# on the server, once: ~/rotationcity/.env with DOMAIN=your.domain and CG_PRO_API_KEY=...
deploy/deploy.sh [ssh-host]     # pulls main into ~/rotationcity/app and (re)starts proxy + worker
```

Data lives in `~/rotationcity/data` (day files, candidates, `pipeline.log`), builds in
`~/rotationcity/www`.

## Layout

```
research/spike/    the pipeline: collector, tags, outcomes, site build, the worker loop, the map (bubbles/index.html)
research/probe/    early experiments that shaped the model
deploy/            Docker Compose (Caddy + worker) for the VPS, and the deploy script
```

---

Made by the team behind [dEdge](https://app.dedge.pro). Data from the CoinGecko onchain API.

Licensed under [MIT](LICENSE).

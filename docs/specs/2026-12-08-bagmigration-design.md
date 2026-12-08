# BagMigration: design

Status: draft for owner approval · 2026-12-08
Target: CoinGecko "Long Tail" Solana hackathon (Superteam Earn), track
**Analytics, Data & Media**. Submissions close at the end of 15 Dec 2026 (UTC);
results 22 Dec.

Evidence behind every claim below: `research/2026-12-08-findings.md`.

## 1. Intent

Every memecoin has a price chart. Nobody shows what happens to its *crowd*. BagMigration
takes a Solana memecoin and answers: **when its traders sold, which coins did they pile into
next?** The answer is a report and a shareable card, plus a daily page of the day's
biggest migrations ("21% of $Suzy's sellers moved into $P=NIS, 6.6× the normal rate").

Who it's for:
- **Memecoin traders** whose coin just dumped: where did the crowd go, and is the coin
  they're eyeing being fed by refugees from a dead one?
- **Community managers, KOLs and memecoin media**, who will quote, argue with and
  share the numbers. Every crash is a new story.

Why someone uses it next week (the hackathon's usefulness test): a new set of coins
crashes every day, and the daily page is refreshed every day.

Why this wins on the judging criteria:
- Uses CoinGecko's on-chain wallet and trade data at scale (thousands of calls a report).
- Built entirely on Solana on-chain swap data.
- Every number can be checked: sample sizes and method are on the card.

Owner decisions so far: this idea (BagMigration); a new open-source repo; no dependency on
dEdge's data or services (dEdge appears only as the maker's credit); data from the
CoinGecko API.

## 2. What the data supports (from the probe)

- About 82–85% of non-bot sellers of a crashed coin buy another coin (≥ $10) within 72h;
  median about 1 hour after selling.
- Their **first** buy is spread across 180–245 coins (the top one gets 4–9%). A single
  dominant "next coin" does not happen.
- **"Bought at any point in 72h", compared against other crowds, shows real migrations:**
  20.4% of $Suzy's sellers bought $P=NIS, against 3.1% of $Blip's sellers (~6.6×).
  Coins everyone buys ($PUMP, $SPCX, $BITCOINER: 9–17% from every crowd) are popularity,
  not migration.
- Clear migrations are **not on every coin**: of the two candidate links tested on full
  data, one held and one didn't. "No clear migration" is a common, honest outcome, and the
  product must present it well.
- So the product's core number is **lift**: how much more likely this crowd was to buy X
  than a comparable crowd trading at the same time.

## 3. Goals, non-goals, anti-goals

Goals (hackathon scope):
1. On-demand report for any Solana token: sellers → bot filter → 72h follow → destinations
   ranked by lift, with share, baseline, sample size and money moved.
2. A flow diagram (source → top destinations, "other coins", "nothing new", and a
   separate "bots excluded" bar) and a shareable image card with the headline.
3. A daily "Today's migrations" home page, generated automatically from coins that crashed,
   including chains (A → B → C) when one report's top destination is itself a crashed coin
   with its own report.
4. A methodology page in plain words.
5. Submission package: public repo, README with "How CoinGecko API is used" / "How Solana
   is used", `.env.example`, 3-minute demo video, screenshots, CoinGecko attribution.

Stretch, only after goals 1–5 are done:
- "My bags": connect a Solana wallet (read-only public key), list memecoins held
  (CoinGecko wallet balances), and show for each whether its sellers are leaving and to where.
- A copy-ready X post text under each report (no auto-posting).

Non-goals: trading, alerts, price predictions, accounts or logins, payments, an API or
MCP for third parties, chains other than Solana.

Anti-goals (a failure even if it works):
- A headline that is really a bot fleet or a coin that's just popular everywhere.
- Anything framed as "buy what the migrants buy". It describes the past; it is not a signal.
- Naming or profiling individual wallets. Aggregates only (wallets are public, but this
  is not a doxxing tool).
- Illustrative or invented numbers anywhere in the live product or demo.
- A CoinGecko key in the repo, in client code, or in logs.

## 4. Constraints

- **Hackathon rules:** new work from 1 Dec; CoinGecko data must be core; must use Solana;
  public GitHub repo; a judge must be able to run it from the README; demo ≤ 3 min;
  attribute CoinGecko wherever its data is shown; leaked keys or fabricated results
  disqualify.
- **API budget:** Analyst access is 500k calls a month and 500 per minute, free until
  31 Dec. A full report on a big coin costs about 600–950 calls, too many for open lookups.
- **Time:** 7 days, one person plus Claude.
- **Hosting:** the owner runs a single VPS with Docker Compose; no CI/CD.
- **Token names are untrusted** (a fake "USDC" mint and a copycat "SUZY" mint both showed
  up in the probe). Always show the mint and link to its CoinGecko page; search accepts a
  mint, and a name search must show every match with its volume.

## 5. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (picked)** | One TypeScript repo: Next.js app (pages + share images) plus a Node worker process for report jobs, SQLite for the job queue and cached reports. Docker Compose on the owner's VPS. | One language and one deploy. Next.js is already used for dEdge's public web, and its built-in image generation gives the share cards. Cost: the ~150-line Python probe must be ported to TypeScript. |
| B | Python engine (the probe as-is, behind FastAPI) plus a Next.js front end. | Reuses tested code, but two languages and two services to wire, test and document in 7 days. Judges must set up both. |
| C | A static site regenerated daily by a cron script; no on-demand lookups. | Cheapest and safest on API budget, but nobody can check *their* coin, so it fails "would someone use it next week?" and the demo is a slideshow. |

Picked A (Claude's call; the owner handed over the build choices). B's reuse benefit is
small because the probe is short; C fails the core use case.

## 6. Design

### 6.1 Report engine (`src/engine/`, pure functions + a CoinGecko client)

Input: token mint. Output: a report JSON (shape in 6.4).

1. **Resolve the coin:** token info + pools (`/onchain/networks/solana/tokens/{mint}`,
   `/tokens/{mint}/pools`). Reject SOL, stablecoins and other base assets.
2. **Pick the source window:** the coin's peak-volume day in the last 7 days (daily
   OHLCV of its main pool). Window = that day 00:00 UTC + 36h. If the peak is less than
   24h ago, the report is marked **"early"** (most sellers have little follow time).
3. **Collect sellers:** `/onchain/networks/solana/tokens/{mint}/trades/range` (covers
   all of the coin's pools) in 1-hour slices, with `trade_volume_in_usd_greater_than=50`,
   `per_page=300`, and `meta.next_cursor` paging until empty. **The default page is 100
   rows, and omitting paging silently truncates.** Cap at 300 range pages per report; if
   the cap is hit, the report says the seller list is partial. Per wallet: last sell
   time and total USD sold.
4. **Sample:** at most **300 sellers**, chosen at random with a fixed seed derived from
   the mint and window, so reruns give the same sample. The sample size is shown.
5. **Follow each seller:** `/onchain/networks/solana/wallets/{w}/trades?from=<last sell>&to=<min(+72h, now−2min)>&per_page=300`.
   - **Bot-like:** ≥ 300 trades in the follow window. Excluded and counted separately.
   - **Destinations:** distinct coins bought for ≥ $10 that aren't base assets or the
     source coin.
   - **Also recorded:** first such buy (coin, hours after the sell), whether they re-bought
     the source coin, and follow hours.
6. **Baseline and lift:** see 6.2.
7. **Headline:** the destination with the highest lift that passes **all** of: ≥ 20
   buyers, share ≥ 10%, lift ≥ 2.0. If none passes, the headline says so honestly
   ("No clear migration: $X's sellers scattered across N coins").

Base assets (never destinations): wSOL, SOL, USDC, USDT, USD1, WBTC, cbBTC and the
major SOL liquid-staking tokens (JitoSOL, mSOL, JupSOL, bSOL). The list lives in one file.

### 6.2 Baseline (the part that makes the numbers honest)

**Control crowd for day D:** sellers (≥ $50) on day D of the day's top 10 memecoin pools
by volume (no base-asset pairs), sampled to 300 with a seed from the date. "Top pools on
day D" is taken from that day's snapshot of top/trending pools, saved by the daily job
from launch on. For days before the first snapshot (backfill from Dec 1), it is rebuilt
from the daily OHLCV of today's top/trending pools plus pools created since D−14. This is
approximate: dead pools have dropped out of today's lists. The methodology page says so.

**Stored wallet by wallet, not as a share table.** For each control wallet: its source
coin, last sell time, and every buy (coin, USD, hours after the sell). This is needed for
the two rules below.

**Same follow length on both sides.**
- The daily job re-follows the control crowds of the last 3 days, so each one reaches
  the full 72h. Calls go only from the last fetched trade forward.
- When computing a lift, each control wallet only counts buys within the report crowd's
  median follow length. A report with 43h of follow is compared with 43h of control
  behaviour, and "early" reports are compared fairly.

**Fair exclusions, applied per report:**
- Control wallets that are also in the report's crowd are dropped.
- For destination X, the baseline share is computed only over control wallets whose
  source coin is not X. Those whose source is X could never count as buying it.

Lift = share in this crowd / baseline share. When the baseline share is 0, use a floor
of 1 / control size and display "> N×". Reports for day D wait for (or build) the day-D
control crowd. A lookup on a day with no control crowd yet builds it first, at about
1,300 extra calls; that is fine within the budget below.

**Checkpoint, Dec 10, before any UI work:**
- Build the Dec 4 control crowd and rerun $Suzy (HLXa8…pump).
- Pass: $Suzy → $P=NIS shows lift ≥ 3×, and $PUMP/$SPCX stay below 1.5×.
- If it fails: fall back to the cross-crowd baseline the probe used (the same share
  across other crashed coins' crowds in the same week). It demonstrably works but needs
  ≥ 3 reports per week. The methodology page then describes that instead.

Cost: about 1,300 calls to build a crowd + about 900 a day for re-follows.

### 6.3 API budget

| Item | Calls | Per day |
|---|---|---|
| Control crowd build (10 pools' sellers + 300 follows) | ≤ 1,300 | 1 |
| Control re-follows (last 3 days' crowds) | ~900 | 1 |
| Report (300-seller sample, ≤ 300 range pages) | ~370–600 | daily page: 5; lookups: max 20 new a day |
| Total | | ≈ 16k/day → ≈ 370k through 31 Dec (+ ~10k one-off backfill) |

- Reports are cached for 12 hours.
- Past the daily lookup cap, the page explains it and offers to queue the coin for the
  next day.
- Concurrency 6, with backoff on HTTP 429.
- A budget counter in SQLite, also visible on the methodology page, stops new jobs at 90%
  of the monthly allowance.

### 6.4 Report JSON (stored, and served as `/t/{mint}.json`)

```
{ mint, symbol, name, coingecko_url, window: {from, to, early},
  follow_hours: {median}, sellers_total, sampled, bots_excluded, humans,
  moved_share, nothing_new_share, rebought_share,
  destinations: [{ mint, symbol, buyers, share, baseline_share, lift, usd_bought,
                   median_hours_to_buy, coingecko_url }],   // top 10 by lift
  first_move: { distinct_coins, top_share },
  headline: { text, destination_mint | null },
  control: { day, size }, generated_at, method_version }
```

### 6.5 Pages

- `/`: **Today's migrations.**
  - Each of the day's 5 crashed coins (chosen by the daily job) with its headline and a
    mini flow diagram.
  - A chain strip when reports link up (A → B → C).
  - A search box for any token.
- `/t/[mint]`: the full report.
  - Headline, flow diagram (source → top 5 destinations by lift, "other coins",
    "nothing new"; bots shown as a separate excluded bar).
  - Table: share, baseline, lift, buyers, money moved.
  - "Early" banner when it applies, a methodology box and CoinGecko attribution.
  - While the report is computing: a progress state and polling (about 30–60 s).
- `/t/[mint]/opengraph-image`: the share card.
  - Headline, the top 3 destinations with share and lift, and the sample line
    ("300 sellers sampled · 62 bots excluded · 72h").
  - Attribution: "Data: CoinGecko API". Maker line: "by dEdge".
- `/methodology`: section 6 in plain words, including the limits (other wallets,
  round-trippers, bots).

Visual direction: dark background, one accent color per destination, consistent between
the page and the card. The builder may take dEdge's web theme tokens as a starting point.

### 6.6 Daily job (worker, 06:00 UTC)

1. Build the control crowd (6.2).
2. Pick 5 crashed coins.
   - Candidates: top and trending Solana pools.
   - Criteria: pool created in the last 14 days, peak daily volume ≥ $1M in the last
     3 days, close now ≥ 50% below that day's high.
   - Rank by peak volume; skip coins reported in the last 3 days.
3. Run their reports.
4. Detect chains: a top destination (passing the headline bar) that is itself one of
   the last 7 days' reported coins.

### 6.7 Repo and operations

- **Layout:** `src/engine` (pure, unit-tested on recorded fixtures from `research/data`),
  `src/coingecko` (typed client: key from `CG_PRO_API_KEY`, never sent to the browser),
  `src/app` (Next.js), `worker/`, `research/` (probe and findings as committed).
- **Running it:** `docker compose up` runs web + worker. `npm run report <mint>` runs a
  report from the command line, so a judge can test the engine without the UI.
- **Tests:** engine unit tests on fixtures (bot filter, base assets, paging with cursor,
  lift and its floor, follow-length matching, exclusions, headline bar, seeded sample).
  Plus one end-to-end report replayed from recorded raw API responses. No live API calls
  in tests.
- **Recorded data (committed):** raw CoinGecko responses for the $Suzy report and its
  Dec 4 control crowd, recorded on Dec 10 (~2k calls).
  - **Wallet addresses are replaced** by a consistent salted hash before committing.
    Mints, amounts and times are kept.
  - The probe's `research/data/` stays git-ignored.
- **Judges without an Analyst key:** live mode needs Analyst+ endpoints. `npm run report --
  --replay fixtures/suzy` and `npm run dev -- --replay` run the full engine and UI from
  the recordings with no key. The README leads with the hosted site, then replay mode,
  then live mode with your own key.
- **README:** setup, `.env.example`, "How CoinGecko API is used" (endpoint list),
  "How Solana is used", screenshots, method summary, limits, MIT license.

### 6.8 Schedule (UTC)

| Day | Work |
|---|---|
| Dec 9 | Scaffold; CoinGecko client; engine steps 1–5 with fixture tests; CLI report |
| Dec 10 | Control crowd + lift + headline; SQLite cache and job queue; budget counter |
| Dec 11 | Report page + flow diagram + methodology |
| Dec 12 | Daily job + home page + chains; share card |
| Dec 13 | Deploy to VPS; README; attribution pass; stretch if ahead |
| Dec 14 | Demo video, screenshots, build-in-public posts (tag @coingecko_api, @superteam) |
| Dec 15 | Buffer; submit by 18:00 UTC |

## 7. Left to the builder

- The flow-diagram library (d3-sankey or a hand-rolled SVG).
- The exact visual style, within 6.5.
- How the trades/range slicing adapts to busy hours.
- SQLite library and schema.
- Exact copy and wording, within the anti-goals.

## 8. Open: owner's decisions

Needed by **Dec 9** (blocks day 1):
1. Where the public GitHub repo lives (dedgeX org or elsewhere), and its name.
   "BagMigration" is the working product name.

Needed by **Dec 12**:
2. Domain and host for the live demo.
   - If it's the existing production VPS, the deploy is two containers (web + worker)
     with a SQLite volume, behind the existing reverse proxy, likely under 1 GB of disk.
   - Free disk and memory must be checked first: that VPS filled its disk on 2026-11-05.
3. Whose X account posts the build-in-public updates (tag @coingecko_api, @superteam).

After the hackathon:
4. The free key ends on 31 Dec: keep the site running on a paid CoinGecko plan
   (price not checked), freeze it as replay-only, or take it down.

## 9. Calls made by Claude (please check)

- Track: Analytics, Data & Media (not AI Agents).
- Stack: Next.js + Node worker + SQLite on the VPS (approach A).
- Core number: lift against a same-day control crowd with matched follow length; the
  headline bar is ≥ 20 buyers, share ≥ 10%, lift ≥ 2.0.
- Bots: ≥ 300 trades in the follow window. Dust: next buy < $10. Sells counted: ≥ $50.
  Follow window: 72h. Sample: 300 sellers.
- Aggregates only in the UI; anonymized wallets in committed recordings.
- No auto-posting to X; "My bags" (wallet connect) is a stretch goal only.

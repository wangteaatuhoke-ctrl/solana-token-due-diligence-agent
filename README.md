# Solana Token Due-Diligence Agent

**Long Tail hackathon (Superteam × CoinGecko) — AI Agents track.**
Built during the hackathon window (Dec 2026) by a builder in Indonesia.

Give the agent a Solana token mint address. It pulls live onchain market
data from the CoinGecko API and returns a short, explainable risk memo:
liquidity, volume-vs-liquidity, FDV-vs-liquidity, pool age, holder
concentration, mint/freeze authority, and GT Score — each factor with its
points and the reason behind them, plus a data-confidence percentage.

**Read-only by design.** No wallet connect, no signing, no trading, no
financial advice. The risk score is this agent's own transparent rule set,
**not** a CoinGecko field. Market data by **CoinGecko** (attribution).

## Why

New Solana tokens launch every minute. The first questions a careful buyer
asks are always the same — *how deep is the liquidity, how new is the pool,
who holds the supply, can the dev still mint or freeze?* — but answering
them means hopping between explorers and DEX pages. This agent answers all
of them in one memo, in seconds, with every number traceable to its source,
and it says "unknown" (lowering confidence) instead of guessing when data
is missing.

## How it works

```
mint address ──► CoinGecko onchain API (network = solana)
                   ├─ /tokens/{address}?include=top_pools  price, FDV, mcap,
                   │                                        liquidity, volume, pools
                   ├─ /tokens/{address}/info               GT Score, holders,
                   │                                        mint/freeze authority
                   └─ /tokens/{address}/top_holders        (--deep, Analyst+)
                 ──► defensive parser (missing = unknown, never fake zero)
                 ──► transparent scoring rules (see agent.py: score())
                 ──► Markdown memo or JSON
```

### How CoinGecko API is used

| Endpoint | Used for |
|---|---|
| `GET /onchain/networks/solana/tokens/{address}?include=top_pools` | price, market cap, FDV, total liquidity (`total_reserve_in_usd`), 24h volume, top pools (age, reserve, buys/sells, 24h price change) |
| `GET /onchain/networks/solana/tokens/{address}/info` | GT Score, holder count + top-10 distribution, mint/freeze authority, honeypot flag |
| `GET /onchain/networks/solana/tokens/{address}/top_holders` (`--deep`) | largest-holder concentration (Analyst plan and above) |

Auth: Analyst plan → base `https://pro-api.coingecko.com/api/v3`, header
`x-cg-pro-api-key`. The key is read from `.env` only and is never committed.
A free Demo key also works (`COINGECKO_PLAN=demo`).

### How Solana is used

All data is Solana onchain DEX data: the network id is `solana`, tokens are
identified by their Solana mint address, and liquidity/pool age/holder
distribution describe real Solana DEX pools. No Solana RPC or transactions —
the agent is deliberately read-only.

## Live web version

`web/` is the same agent as a deployable Netlify site (static UI in
`web/public/`, serverless function in `web/netlify/functions/analyze.mjs`).
The scoring rules are ported 1:1 from `agent.py` and parity-tested against
the same mock data (`node web/test_web.mjs` — established 7, risky-new 85,
sparse unknown). The CoinGecko key is read only from the Netlify env var
`COINGECKO_API_KEY` server-side and never reaches the browser. Deploy:
import this repo in Netlify with base directory `web`, set
`COINGECKO_API_KEY` + `COINGECKO_PLAN=pro`, deploy. Mock example buttons
work without a key and are labelled as mock data.

## Run it

Requirements: Python 3.9+ only. **Zero dependencies** (standard library).

Offline demo (no key, no network — labelled mock data):

```bash
python agent.py --mock                 # three example tokens
python agent.py --mock --mock-token risky-new
python tests/test_agent.py             # offline tests
```

Live:

```bash
cp .env.example .env                   # then put your CoinGecko key in .env
python agent.py So11111111111111111111111111111111111111112   # wrapped SOL
python agent.py <any-solana-mint-address> --deep
python agent.py <mint> --json          # machine-readable output
```

## Scoring (summary)

Risk 0–100, higher = riskier. Liquidity depth (25), volume/liquidity (15),
FDV/liquidity (15), pool age (15), top-10 holder concentration (15),
holder count (5), mint authority (5), freeze authority (5), GT Score (10),
honeypot flag (+20). Missing data earns no points and reduces the reported
confidence instead — unknown is never scored as safe. One correction from
live testing: `top_pools` shows today's largest pools, not token age, so an
established token can look "new" when its biggest pool is recent (wrapped
SOL read as a 0.2-day pool on 9 Dec 2026). When liquidity is deep
(≥ $1M), pool-age points are therefore capped at 3 — depth is stronger
evidence of an established market than one pool's birthday. Full rules and
thresholds are in `score()` in `agent.py`; disagree with a threshold?
Change one line and re-run.

## Screenshots

Live run on wrapped SOL (9 Dec 2026) — $16.05B liquidity, 4.37M holders,
GT Score 90: risk **15/100**, data confidence 100%. The top-10 holder
concentration (59.2%, mostly exchange/pool wallets) is the main factor;
pool-age points are capped because deep liquidity proves an established
market even when the largest current pool is recent.

![Live memo for wrapped SOL](docs/screenshot-sol.png)

Live run on a minutes-old Solana token (mogmux, 9 Dec 2026) — thin
liquidity, volume 10.7x liquidity, GT Score 26: risk **72/100**, data
confidence 82% (holder distribution not yet available, reported as
unknown instead of guessed).

![Live memo for a new, thin-liquidity token](docs/screenshot-token-baru.png)

## Limitations

- Holder distribution / top-holders shapes are parsed defensively; verify
  against a live Analyst response (marked `TODO(verify-live)` in code).
- Scores are heuristics for triage, not a safety guarantee. Always verify
  contract, authorities, and liquidity lock manually before any decision.
- Mock mode uses fictional example tokens and is labelled as such in output.

Data by CoinGecko. Not financial advice.

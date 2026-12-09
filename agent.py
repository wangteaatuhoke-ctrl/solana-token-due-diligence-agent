#!/usr/bin/env python3
"""
Solana Token Due-Diligence Agent — Long Tail (Superteam x CoinGecko)

Input : a Solana token mint address (or --mock for offline demo data)
Output: a short, explainable risk memo. Every figure comes from a CoinGecko
        API response (live) or from data/mock_tokens.json (mock, labelled).
        The risk score is OUR computation, not a CoinGecko field.

Read-only by design: no wallet, no signing, no trading, no financial advice.

Live endpoints (CoinGecko Analyst plan, verified against docs.coingecko.com
and the Long Tail Builder Kit, 8 Dec 2026):
  GET /onchain/networks/solana/tokens/{address}?include=top_pools
  GET /onchain/networks/solana/tokens/{address}/info
  GET /onchain/networks/solana/tokens/{address}/top_holders   (--deep, Analyst+)
Base URL (paid/Analyst): https://pro-api.coingecko.com/api/v3
Auth header:             x-cg-pro-api-key: <key from .env, never committed>

TODO(verify-live): exact nested field names inside /info holders distribution
and /top_holders can only be confirmed with the real key on the office PC.
The parser below is defensive: unknown/missing fields become "unknown",
never a fabricated zero, and lower the report confidence instead.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MOCK_FILE = ROOT / "data" / "mock_tokens.json"
NETWORK = "solana"


# ---------------------------------------------------------------- env / http
def load_env(path=ROOT / ".env"):
    """Minimal .env loader (stdlib only). Real key lives only in .env."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cg_get(path):
    load_env()
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if not key or key == "isi-di-pc":
        raise SystemExit(
            "COINGECKO_API_KEY belum diisi. Salin .env.example menjadi .env "
            "lalu isi kunci Analyst dari email (di PC saja, jangan commit). "
            "Atau jalankan mode offline:  python agent.py --mock"
        )
    plan = os.environ.get("COINGECKO_PLAN", "pro").strip().lower()
    if plan == "demo":
        base, header = "https://api.coingecko.com/api/v3", "x-cg-demo-api-key"
    else:  # Analyst / Lite / Pro / Enterprise
        base, header = "https://pro-api.coingecko.com/api/v3", "x-cg-pro-api-key"
    base = os.environ.get("COINGECKO_BASE_URL", base).rstrip("/")
    req = urllib.request.Request(
        base + path,
        headers={header: key, "accept": "application/json",
                 "user-agent": "long-tail-dd-agent/0.1"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"CoinGecko HTTP {e.code} untuk {path}: {body}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Tidak bisa menghubungi CoinGecko ({path}): {e.reason}")


def fetch_live(address, deep=False):
    token = cg_get(f"/onchain/networks/{NETWORK}/tokens/{address}?include=top_pools")
    info = cg_get(f"/onchain/networks/{NETWORK}/tokens/{address}/info")
    holders = None
    if deep:  # Analyst+; failure must not kill the whole memo
        try:
            holders = cg_get(f"/onchain/networks/{NETWORK}/tokens/{address}/top_holders")
        except SystemExit as e:
            print(f"[peringatan] top_holders dilewati: {e}", file=sys.stderr)
    return {"token": token, "info": info, "top_holders": holders}


# ------------------------------------------------------------------- parsing
def _f(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _dig(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def normalize(raw, address):
    """Flatten CoinGecko (or mock, same shape) payloads into one dict."""
    t = _dig(raw, "token", "data", "attributes") or {}
    included = _dig(raw, "token", "included") or []
    pools = [p.get("attributes", {}) for p in included
             if isinstance(p, dict) and p.get("type") == "pool"]
    pool = max(pools, key=lambda p: _f(p.get("reserve_in_usd")) or 0) if pools else {}
    info = _dig(raw, "info", "data", "attributes") or {}
    holders = info.get("holders") if isinstance(info.get("holders"), dict) else {}
    dist = holders.get("distribution_percentage") or {}
    if not isinstance(dist, dict):
        dist = {}

    top10 = _f(dist.get("top_10"))
    th = _dig(raw, "top_holders", "data")
    if top10 is None and isinstance(th, list) and th:  # TODO(verify-live) shape
        pcts = [_f(_dig(h, "attributes", "percentage")) for h in th[:10]]
        pcts = [p for p in pcts if p is not None]
        top10 = sum(pcts) if pcts else None

    created = pool.get("pool_created_at")
    age_days = None
    if created:
        try:
            dt = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
            age_days = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400)
        except ValueError:
            pass

    tx = _dig(pool, "transactions", "h24") or {}
    return {
        "address": address,
        "name": t.get("name") or info.get("name"),
        "symbol": t.get("symbol") or info.get("symbol"),
        "price_usd": _f(t.get("price_usd")),
        "market_cap_usd": _f(t.get("market_cap_usd")),
        "fdv_usd": _f(t.get("fdv_usd")),
        "liquidity_usd": _f(t.get("total_reserve_in_usd")) or _f(pool.get("reserve_in_usd")),
        "volume_24h_usd": _f(_dig(t, "volume_usd", "h24")) or _f(_dig(pool, "volume_usd", "h24")),
        "price_change_24h_pct": _f(_dig(pool, "price_change_percentage", "h24")),
        "buys_24h": tx.get("buys"), "sells_24h": tx.get("sells"),
        "pool_count": len(pools), "pool_created_at": created, "age_days": age_days,
        "gt_score": _f(info.get("gt_score")),
        "holder_count": holders.get("count"),
        "top10_holder_pct": top10,
        # "no" = authority disabled; other non-null = present; null = unknown
        "mint_authority": info.get("mint_authority"),
        "freeze_authority": info.get("freeze_authority"),
        "is_honeypot": info.get("is_honeypot"),
    }


# ------------------------------------------------------------------- scoring
def score(d):
    """Transparent rule-based risk score 0 (lower risk) .. 100 (higher risk).

    Each factor returns (points, max_points, explanation). Missing data
    scores nothing and reduces confidence instead of pretending safety.
    """
    factors = []

    def add(name, pts, max_pts, why):
        factors.append({"factor": name, "points": round(pts, 1),
                        "max": max_pts, "why": why})

    liq = d["liquidity_usd"]
    if liq is None:
        add("Likuiditas", 0, 25, "tidak ada data likuiditas (unknown)")
    elif liq < 5_000:
        add("Likuiditas", 25, 25, f"likuiditas sangat tipis (${liq:,.0f}) — slippage/exit risk ekstrem")
    elif liq < 50_000:
        add("Likuiditas", 18, 25, f"likuiditas tipis (${liq:,.0f})")
    elif liq < 250_000:
        add("Likuiditas", 10, 25, f"likuiditas moderat (${liq:,.0f})")
    elif liq < 1_000_000:
        add("Likuiditas", 5, 25, f"likuiditas cukup (${liq:,.0f})")
    else:
        add("Likuiditas", 0, 25, f"likuiditas dalam (${liq:,.0f})")

    vol, fdv = d["volume_24h_usd"], d["fdv_usd"]
    if vol is None or not liq:
        add("Volume vs likuiditas", 0, 15, "volume/likuiditas tidak lengkap (unknown)")
    else:
        ratio = vol / liq
        if ratio > 5:
            add("Volume vs likuiditas", 15, 15, f"volume 24j {ratio:.1f}x likuiditas — churn/wash-trading patut dicurigai")
        elif ratio > 2:
            add("Volume vs likuiditas", 9, 15, f"volume 24j {ratio:.1f}x likuiditas — panas")
        elif ratio < 0.02:
            add("Volume vs likuiditas", 9, 15, f"volume 24j hanya {ratio:.3f}x likuiditas — sepi, susah keluar")
        else:
            add("Volume vs likuiditas", 3, 15, f"volume 24j {ratio:.2f}x likuiditas — wajar")

    if fdv and liq:
        r = fdv / liq
        pts = 15 if r > 50 else 10 if r > 20 else 5 if r > 8 else 0
        add("FDV vs likuiditas", pts, 15, f"FDV {r:.1f}x likuiditas" +
            (" — valuasi jauh di atas uang nyata di pool" if pts >= 10
             else " — agak tinggi" if pts else " — sehat"))
    else:
        add("FDV vs likuiditas", 0, 15, "FDV/likuiditas tidak lengkap (unknown)")

    age = d["age_days"]
    if age is None:
        add("Umur pool tertua", 0, 15, "tanggal pool tidak diketahui (unknown)")
    else:
        if age < 1:
            pts, why = 15, f"pool berumur {age:.1f} hari — belum teruji"
        elif age < 7:
            pts, why = 11, f"pool berumur {age:.0f} hari — masih sangat baru"
        elif age < 30:
            pts, why = 6, f"pool berumur {age:.0f} hari"
        elif age < 180:
            pts, why = 3, f"pool berumur {age:.0f} hari"
        else:
            pts, why = 0, f"pool berumur {age:.0f} hari — mapan"
        # top_pools hanya menampilkan pool terbesar saat ini, bukan umur
        # token: token mapan bisa tampak "baru" karena pool besarnya baru
        # (terbukti live 9 Des: wrapped SOL terbaca pool 0,2 hari).
        # Likuiditas dalam adalah bukti kemapanan yang lebih kuat.
        if liq is not None and liq >= 1_000_000 and pts > 3:
            pts = 3
            why += "; poin dibatasi — likuiditas dalam membuktikan pasar mapan"
        add("Umur pool tertua", pts, 15, why)

    top10, holders = d["top10_holder_pct"], d["holder_count"]
    if top10 is None:
        add("Konsentrasi holder", 0, 15, "distribusi top-10 tidak tersedia (unknown)")
    elif top10 > 60:
        add("Konsentrasi holder", 15, 15, f"top-10 holder pegang {top10:.1f}% — satu dump bisa habiskan pool")
    elif top10 > 40:
        add("Konsentrasi holder", 10, 15, f"top-10 holder pegang {top10:.1f}%")
    elif top10 > 25:
        add("Konsentrasi holder", 5, 15, f"top-10 holder pegang {top10:.1f}%")
    else:
        add("Konsentrasi holder", 0, 15, f"top-10 holder pegang {top10:.1f}% — tersebar")
    if holders is not None and isinstance(holders, (int, float)) and holders < 100:
        add("Jumlah holder", 5, 5, f"hanya {int(holders)} holder")
    elif holders is not None:
        add("Jumlah holder", 0, 5, f"{holders} holder")
    else:
        add("Jumlah holder", 0, 5, "jumlah holder tidak diketahui (unknown)")

    for label, val in (("Mint authority", d["mint_authority"]),
                       ("Freeze authority", d["freeze_authority"])):
        if val is None:
            add(label, 0, 5, "tidak diketahui (unknown) — verifikasi manual")
        elif str(val).lower() in ("no", "false", "none", "disabled"):
            add(label, 0, 5, "nonaktif — bagus")
        else:
            add(label, 5, 5, "MASIH AKTIF — supply bisa ditambah / wallet dibekukan")

    if d["is_honeypot"] is True:
        add("Honeypot", 20, 20, "terflag honeypot oleh sumber data")
    gt = d["gt_score"]
    if gt is not None:
        pts = 10 if gt < 40 else 5 if gt < 70 else 0
        add("GT Score (CoinGecko/GeckoTerminal)", pts, 10, f"GT Score {gt:.0f}/100")

    known = sum(f["max"] for f in factors if "unknown" not in f["why"])
    total_max = sum(f["max"] for f in factors)
    earned = sum(f["points"] for f in factors)
    risk = round(100 * earned / known) if known else None
    confidence = round(100 * known / total_max) if total_max else 0
    verdict = ("TIDAK CUKUP DATA" if risk is None else
               "RISIKO TINGGI — hindari / riset jauh lebih dalam" if risk >= 65 else
               "RISIKO SEDANG-TINGGI — hanya dengan ukuran sangat kecil" if risk >= 45 else
               "RISIKO SEDANG — tetap verifikasi manual" if risk >= 25 else
               "RISIKO RELATIF RENDAH — bukan berarti aman")
    return {"risk_score": risk, "confidence_pct": confidence,
            "verdict": verdict, "factors": factors}


# -------------------------------------------------------------------- report
def money(v):
    if v is None:
        return "unknown"
    if v < 0.01:
        return f"${v:.6g}"
    return f"${v:,.2f}" if v < 100 else f"${v:,.0f}"


def render(d, s, source):
    lines = [
        f"# Due-Diligence Memo — {d['name'] or '?'} ({d['symbol'] or '?'})",
        "",
        f"- Mint (Solana): `{d['address']}`",
        f"- Sumber data: {source}",
        f"- Harga: {money(d['price_usd'])} | Market cap: {money(d['market_cap_usd'])}"
        f" | FDV: {money(d['fdv_usd'])}",
        f"- Likuiditas total: {money(d['liquidity_usd'])} | Volume 24j: {money(d['volume_24h_usd'])}"
        f" | Perubahan harga 24j: "
        + ("unknown" if d["price_change_24h_pct"] is None else f"{d['price_change_24h_pct']:+.1f}%"),
        f"- Pool teratas terdeteksi: {d['pool_count']} | Pool tertua: {d['pool_created_at'] or 'unknown'}",
        f"- Holder: {d['holder_count'] if d['holder_count'] is not None else 'unknown'}"
        f" | Top-10: " + ("unknown" if d["top10_holder_pct"] is None else f"{d['top10_holder_pct']:.1f}%"),
        "",
        f"## Skor risiko: {s['risk_score'] if s['risk_score'] is not None else '?'}/100"
        f"  (keyakinan data {s['confidence_pct']}%)",
        f"**Verdict: {s['verdict']}**",
        "",
        "| Faktor | Poin | Alasan |",
        "|---|---|---|",
    ]
    lines += [f"| {f['factor']} | {f['points']}/{f['max']} | {f['why']} |"
              for f in s["factors"]]
    lines += [
        "",
        "> Skor ini perhitungan agen ini, BUKAN field CoinGecko. Data pasar:",
        "> CoinGecko API (atribusi wajib). Bukan nasihat keuangan; agen ini",
        "> read-only — tidak ada wallet, signing, atau trading.",
    ]
    return "\n".join(lines)


def analyze(raw, address, source):
    d = normalize(raw, address)
    s = score(d)
    return d, s, render(d, s, source)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Solana token due-diligence agent (CoinGecko)")
    ap.add_argument("address", nargs="?", help="Solana token mint address (mode live)")
    ap.add_argument("--mock", action="store_true",
                    help="mode offline: data contoh lokal, tanpa kunci & tanpa jaringan")
    ap.add_argument("--mock-token", default="all",
                    help="nama token contoh di data/mock_tokens.json (default: all)")
    ap.add_argument("--deep", action="store_true",
                    help="live: tambah /top_holders (Analyst+)")
    ap.add_argument("--json", action="store_true", help="keluaran JSON, bukan memo")
    args = ap.parse_args(argv)

    if args.mock:
        mocks = json.loads(MOCK_FILE.read_text(encoding="utf-8"))
        names = list(mocks) if args.mock_token == "all" else [args.mock_token]
        out = []
        for name in names:
            if name not in mocks:
                raise SystemExit(f"token mock '{name}' tidak ada; pilihan: {', '.join(mocks)}")
            raw = mocks[name]
            d, s, memo = analyze(raw, raw["address"],
                                 "MOCK lokal (data contoh, BUKAN data pasar nyata)")
            out.append({"token": d, "score": s} if args.json else memo)
        print(json.dumps(out, indent=2) if args.json else "\n\n---\n\n".join(out))
        return 0

    if not args.address:
        ap.error("isi alamat mint Solana, atau pakai --mock")
    raw = fetch_live(args.address, deep=args.deep)
    d, s, memo = analyze(raw, args.address,
                         "CoinGecko API live (onchain/solana) — data oleh CoinGecko")
    print(json.dumps({"token": d, "score": s}, indent=2) if args.json else memo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

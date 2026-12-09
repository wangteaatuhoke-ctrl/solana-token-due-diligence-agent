// Solana Token Due-Diligence Agent — web version (Long Tail, AI Agents track)
// Same normalize()+score() rules as ../../agent.py, ported 1:1 (parity-tested
// in ../../web/test_web.mjs against the same mock data).
// The CoinGecko key lives ONLY in the Netlify env var COINGECKO_API_KEY and
// is used server-side here; it is never sent to the browser.
// Read-only: no wallet, no signing, no trading, no financial advice.
import mocks from "./mock_tokens.json" with { type: "json" };

const NETWORK = "solana";
const f = (v) => (v === null || v === undefined || isNaN(Number(v)) ? null : Number(v));
const dig = (d, ...ks) => ks.reduce((a, k) => (a && typeof a === "object" ? a[k] : null), d) ?? null;

export function normalize(raw, address) {
  const t = dig(raw, "token", "data", "attributes") || {};
  const included = dig(raw, "token", "included") || [];
  const pools = included.filter((p) => p && p.type === "pool").map((p) => p.attributes || {});
  const pool = pools.length
    ? pools.reduce((a, b) => ((f(b.reserve_in_usd) || 0) > (f(a.reserve_in_usd) || 0) ? b : a))
    : {};
  const info = dig(raw, "info", "data", "attributes") || {};
  const holders = info.holders && typeof info.holders === "object" ? info.holders : {};
  const dist = holders.distribution_percentage && typeof holders.distribution_percentage === "object"
    ? holders.distribution_percentage : {};
  let top10 = f(dist.top_10);
  const th = dig(raw, "top_holders", "data");
  if (top10 === null && Array.isArray(th) && th.length) {
    const pcts = th.slice(0, 10).map((h) => f(dig(h, "attributes", "percentage"))).filter((p) => p !== null);
    top10 = pcts.length ? pcts.reduce((a, b) => a + b, 0) : null;
  }
  const created = pool.pool_created_at || null;
  let ageDays = null;
  if (created) {
    const dt = Date.parse(created);
    if (!isNaN(dt)) ageDays = Math.max(0, (Date.now() - dt) / 86400000);
  }
  const tx = dig(pool, "transactions", "h24") || {};
  return {
    address,
    name: t.name || info.name || null,
    symbol: t.symbol || info.symbol || null,
    price_usd: f(t.price_usd),
    market_cap_usd: f(t.market_cap_usd),
    fdv_usd: f(t.fdv_usd),
    liquidity_usd: f(t.total_reserve_in_usd) ?? f(pool.reserve_in_usd),
    volume_24h_usd: f(dig(t, "volume_usd", "h24")) ?? f(dig(pool, "volume_usd", "h24")),
    price_change_24h_pct: f(dig(pool, "price_change_percentage", "h24")),
    buys_24h: tx.buys ?? null, sells_24h: tx.sells ?? null,
    pool_count: pools.length, pool_created_at: created, age_days: ageDays,
    gt_score: f(info.gt_score),
    holder_count: holders.count ?? null,
    top10_holder_pct: top10,
    mint_authority: info.mint_authority ?? null,
    freeze_authority: info.freeze_authority ?? null,
    is_honeypot: info.is_honeypot ?? null,
  };
}

export function score(d) {
  const factors = [];
  const add = (factor, pts, max, why) =>
    factors.push({ factor, points: Math.round(pts * 10) / 10, max, why });
  const usd = (v) => "$" + Math.round(v).toLocaleString("en-US");

  const liq = d.liquidity_usd;
  if (liq === null) add("Likuiditas", 0, 25, "tidak ada data likuiditas (unknown)");
  else if (liq < 5000) add("Likuiditas", 25, 25, `likuiditas sangat tipis (${usd(liq)}) — slippage/exit risk ekstrem`);
  else if (liq < 50000) add("Likuiditas", 18, 25, `likuiditas tipis (${usd(liq)})`);
  else if (liq < 250000) add("Likuiditas", 10, 25, `likuiditas moderat (${usd(liq)})`);
  else if (liq < 1000000) add("Likuiditas", 5, 25, `likuiditas cukup (${usd(liq)})`);
  else add("Likuiditas", 0, 25, `likuiditas dalam (${usd(liq)})`);

  const vol = d.volume_24h_usd, fdv = d.fdv_usd;
  if (vol === null || !liq) add("Volume vs likuiditas", 0, 15, "volume/likuiditas tidak lengkap (unknown)");
  else {
    const r = vol / liq;
    if (r > 5) add("Volume vs likuiditas", 15, 15, `volume 24j ${r.toFixed(1)}x likuiditas — churn/wash-trading patut dicurigai`);
    else if (r > 2) add("Volume vs likuiditas", 9, 15, `volume 24j ${r.toFixed(1)}x likuiditas — panas`);
    else if (r < 0.02) add("Volume vs likuiditas", 9, 15, `volume 24j hanya ${r.toFixed(3)}x likuiditas — sepi, susah keluar`);
    else add("Volume vs likuiditas", 3, 15, `volume 24j ${r.toFixed(2)}x likuiditas — wajar`);
  }

  if (fdv && liq) {
    const r = fdv / liq;
    const pts = r > 50 ? 15 : r > 20 ? 10 : r > 8 ? 5 : 0;
    add("FDV vs likuiditas", pts, 15, `FDV ${r.toFixed(1)}x likuiditas` +
      (pts >= 10 ? " — valuasi jauh di atas uang nyata di pool" : pts ? " — agak tinggi" : " — sehat"));
  } else add("FDV vs likuiditas", 0, 15, "FDV/likuiditas tidak lengkap (unknown)");

  const age = d.age_days;
  if (age === null) add("Umur pool tertua", 0, 15, "tanggal pool tidak diketahui (unknown)");
  else {
    let pts, why;
    if (age < 1) { pts = 15; why = `pool berumur ${age.toFixed(1)} hari — belum teruji`; }
    else if (age < 7) { pts = 11; why = `pool berumur ${age.toFixed(0)} hari — masih sangat baru`; }
    else if (age < 30) { pts = 6; why = `pool berumur ${age.toFixed(0)} hari`; }
    else if (age < 180) { pts = 3; why = `pool berumur ${age.toFixed(0)} hari`; }
    else { pts = 0; why = `pool berumur ${age.toFixed(0)} hari — mapan`; }
    // top_pools shows today's largest pools, not token age: an established
    // token can look "new" when its biggest pool is recent (seen live
    // 9 Dec: wrapped SOL read as a 0.2-day pool). Deep liquidity is
    // stronger evidence of an established market.
    if (typeof d.liquidity_usd === "number" && d.liquidity_usd >= 1_000_000 && pts > 3) {
      pts = 3;
      why += "; poin dibatasi — likuiditas dalam membuktikan pasar mapan";
    }
    add("Umur pool tertua", pts, 15, why);
  }

  const top10 = d.top10_holder_pct, holders = d.holder_count;
  if (top10 === null) add("Konsentrasi holder", 0, 15, "distribusi top-10 tidak tersedia (unknown)");
  else if (top10 > 60) add("Konsentrasi holder", 15, 15, `top-10 holder pegang ${top10.toFixed(1)}% — satu dump bisa habiskan pool`);
  else if (top10 > 40) add("Konsentrasi holder", 10, 15, `top-10 holder pegang ${top10.toFixed(1)}%`);
  else if (top10 > 25) add("Konsentrasi holder", 5, 15, `top-10 holder pegang ${top10.toFixed(1)}%`);
  else add("Konsentrasi holder", 0, 15, `top-10 holder pegang ${top10.toFixed(1)}% — tersebar`);
  if (typeof holders === "number" && holders < 100) add("Jumlah holder", 5, 5, `hanya ${Math.trunc(holders)} holder`);
  else if (holders !== null) add("Jumlah holder", 0, 5, `${holders} holder`);
  else add("Jumlah holder", 0, 5, "jumlah holder tidak diketahui (unknown)");

  for (const [label, val] of [["Mint authority", d.mint_authority], ["Freeze authority", d.freeze_authority]]) {
    if (val === null) add(label, 0, 5, "tidak diketahui (unknown) — verifikasi manual");
    else if (["no", "false", "none", "disabled"].includes(String(val).toLowerCase()))
      add(label, 0, 5, "nonaktif — bagus");
    else add(label, 5, 5, "MASIH AKTIF — supply bisa ditambah / wallet dibekukan");
  }

  if (d.is_honeypot === true) add("Honeypot", 20, 20, "terflag honeypot oleh sumber data");
  const gt = d.gt_score;
  if (gt !== null) add("GT Score (CoinGecko/GeckoTerminal)", gt < 40 ? 10 : gt < 70 ? 5 : 0, 10, `GT Score ${gt.toFixed(0)}/100`);

  const known = factors.filter((x) => !x.why.includes("unknown")).reduce((a, x) => a + x.max, 0);
  const totalMax = factors.reduce((a, x) => a + x.max, 0);
  const earned = factors.reduce((a, x) => a + x.points, 0);
  const risk = known ? Math.round((100 * earned) / known) : null;
  const confidence = totalMax ? Math.round((100 * known) / totalMax) : 0;
  const verdict = risk === null ? "TIDAK CUKUP DATA"
    : risk >= 65 ? "RISIKO TINGGI — hindari / riset jauh lebih dalam"
    : risk >= 45 ? "RISIKO SEDANG-TINGGI — hanya dengan ukuran sangat kecil"
    : risk >= 25 ? "RISIKO SEDANG — tetap verifikasi manual"
    : "RISIKO RELATIF RENDAH — bukan berarti aman";
  return { risk_score: risk, confidence_pct: confidence, verdict, factors };
}

async function cgGet(path) {
  const key = (process.env.COINGECKO_API_KEY || "").trim();
  if (!key) throw new Error("COINGECKO_API_KEY belum di-set di environment Netlify.");
  const plan = (process.env.COINGECKO_PLAN || "pro").toLowerCase();
  const [base, header] = plan === "demo"
    ? ["https://api.coingecko.com/api/v3", "x-cg-demo-api-key"]
    : ["https://pro-api.coingecko.com/api/v3", "x-cg-pro-api-key"];
  const res = await fetch(base + path, { headers: { [header]: key, accept: "application/json" } });
  if (!res.ok) throw new Error(`CoinGecko HTTP ${res.status} untuk ${path}`);
  return res.json();
}

export default async (req) => {
  const url = new URL(req.url);
  const mockName = url.searchParams.get("mock");
  const address = (url.searchParams.get("address") || "").trim();
  const json = (body, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  try {
    if (mockName) {
      const raw = mocks[mockName];
      if (!raw) return json({ error: `token mock '${mockName}' tidak ada` }, 400);
      const d = normalize(raw, raw.address);
      return json({ token: d, score: score(d), source: "MOCK lokal (data contoh, BUKAN data pasar nyata)" });
    }
    if (!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(address))
      return json({ error: "Alamat mint Solana tidak valid (base58, 32–44 karakter)." }, 400);
    const [token, info] = await Promise.all([
      cgGet(`/onchain/networks/${NETWORK}/tokens/${address}?include=top_pools`),
      cgGet(`/onchain/networks/${NETWORK}/tokens/${address}/info`),
    ]);
    let top_holders = null;
    try { top_holders = await cgGet(`/onchain/networks/${NETWORK}/tokens/${address}/top_holders`); }
    catch { /* Analyst+ endpoint; memo still works without it */ }
    const d = normalize({ token, info, top_holders }, address);
    return json({ token: d, score: score(d), source: "CoinGecko API live (onchain/solana) — data oleh CoinGecko" });
  } catch (e) {
    return json({ error: String(e.message || e) }, 502);
  }
};

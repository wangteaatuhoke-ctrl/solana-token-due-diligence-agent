// Parity test: JS port must match agent.py on the same mock data.
// Expected values from `python3 agent.py --mock --json` (8 Dec 2026):
//   established/MSBLUE risk 7 conf 100 · risky-new/MMCAT risk 85 conf 100
//   sparse/MSPARSE risk null conf 0
import { normalize, score } from "./netlify/functions/analyze.mjs";
import mocks from "./netlify/functions/mock_tokens.json" with { type: "json" };

const expected = { established: [7, 100], "risky-new": [85, 100], sparse: [null, 0] };
let fail = 0;
for (const [name, [risk, conf]] of Object.entries(expected)) {
  const s = score(normalize(mocks[name], mocks[name].address));
  const ok = s.risk_score === risk && s.confidence_pct === conf;
  console.log(`${ok ? "PASS" : "FAIL"} ${name}: risk=${s.risk_score} (want ${risk}) conf=${s.confidence_pct} (want ${conf})`);
  if (!ok) fail++;
}
process.exit(fail ? 1 : 0);

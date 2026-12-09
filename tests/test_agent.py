"""Offline tests: python -m pytest tests/  (or plain: python tests/test_agent.py)"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import analyze, normalize, score  # noqa: E402

MOCKS = json.loads((Path(__file__).parent.parent / "data" / "mock_tokens.json")
                   .read_text(encoding="utf-8"))


def run(name):
    raw = MOCKS[name]
    return analyze(raw, raw["address"], "MOCK")


def test_risky_scores_high():
    _, s, memo = run("risky-new")
    assert s["risk_score"] >= 65, s
    assert "RISIKO TINGGI" in s["verdict"]
    assert "MOCK" in memo


def test_established_scores_low():
    _, s, _ = run("established")
    assert s["risk_score"] < 25, s


def test_sparse_is_unknown_not_safe():
    d, s, _ = run("sparse")
    assert d["liquidity_usd"] is None
    assert s["confidence_pct"] < 50  # missing data lowers confidence, not risk


def test_mint_authority_flagged():
    d = normalize(MOCKS["risky-new"], MOCKS["risky-new"]["address"])
    whys = " ".join(f["why"] for f in score(d)["factors"])
    assert "MASIH AKTIF" in whys


if __name__ == "__main__":
    for fn in [test_risky_scores_high, test_established_scores_low,
               test_sparse_is_unknown_not_safe, test_mint_authority_flagged]:
        fn()
        print("PASS", fn.__name__)

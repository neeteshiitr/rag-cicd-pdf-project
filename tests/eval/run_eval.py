"""RAG quality gate: fails the pipeline if hit@3 drops below threshold."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from app.rag import RAGEngine  # noqa: E402

THRESHOLD = float(os.getenv("EVAL_MIN_HIT_RATE", "0.85"))
base = os.path.dirname(__file__)
engine = RAGEngine(os.path.join(base, "..", "..", "data", "docs"))
engine.load()
golden = json.load(open(os.path.join(base, "golden.json")))
hits = sum(any(c.source == g["source"] for c, _ in engine.retrieve(g["q"], 3)) for g in golden)
rate = hits / len(golden)
print(f"hit@3 = {rate:.2f} ({hits}/{len(golden)}), threshold {THRESHOLD}")
json.dump({"hit_rate": rate}, open("eval_report.json", "w"))
sys.exit(0 if rate >= THRESHOLD else 1)

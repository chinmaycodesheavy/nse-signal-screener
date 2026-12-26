"""
Offline Evaluation Harness for Stage 1 Noise Classifier.
Targets from intent.md:
  - Signal Recall >= 90%
  - Noise Precision >= 85%
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.filing import RawAnnouncement
from app.services.noise_filter import classify_announcement


def main() -> None:
    dataset_path = ROOT / "evals" / "golden_filings.jsonl"
    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    tp = fp = tn = fn = 0
    cat_correct = 0
    cat_total = 0
    stage_counts: dict[str, int] = {}
    misses: list[dict] = []

    for row in rows:
        ann = RawAnnouncement(
            source_filing_id=row["source_filing_id"],
            symbol=row["symbol"],
            company_name=row["company_name"],
            announced_at=datetime.now(timezone.utc),
            raw_subject=row["raw_subject"],
            raw_category=row["raw_category"],
        )
        pred, stage = classify_announcement(ann)
        stage_counts[stage] = stage_counts.get(stage, 0) + 1

        exp_sig = bool(row["expected_is_signal"])
        pred_sig = bool(pred.is_signal)

        if exp_sig and pred_sig:
            tp += 1
            cat_total += 1
            if pred.event_category == row["expected_category"]:
                cat_correct += 1
        elif not exp_sig and pred_sig:
            fp += 1
            misses.append({"type": "FP", "symbol": row["symbol"], "subject": row["raw_subject"], "pred": pred.model_dump()})
        elif not exp_sig and not pred_sig:
            tn += 1
        else:
            fn += 1
            misses.append({"type": "FN", "symbol": row["symbol"], "subject": row["raw_subject"], "pred": pred.model_dump()})

    signal_recall = tp / (tp + fn) if (tp + fn) else 0.0
    signal_precision = tp / (tp + fp) if (tp + fp) else 0.0
    noise_precision = tn / (tn + fn) if (tn + fn) else 0.0
    f1 = (2 * signal_precision * signal_recall / (signal_precision + signal_recall)) if (signal_precision + signal_recall) else 0.0
    cat_acc = cat_correct / cat_total if cat_total else 0.0

    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "total_examples": len(rows),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {
            "signal_recall": round(signal_recall, 4),
            "signal_precision": round(signal_precision, 4),
            "noise_precision": round(noise_precision, 4),
            "signal_f1": round(f1, 4),
            "category_accuracy_on_tp": round(cat_acc, 4),
        },
        "stage_breakdown": stage_counts,
        "passes_intent_targets": signal_recall >= 0.90 and noise_precision >= 0.85,
        "misses": misses,
    }

    reports_dir = ROOT / "evals" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_file = reports_dir / "latest_eval.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 64)
    print(f"Stage 1 Eval Results ({len(rows)} filings)")
    print("=" * 64)
    print(f"TP={tp}  FP={fp}  TN={tn}  FN={fn}")
    print(f"Signal Recall   : {signal_recall * 100:.1f}%  (target >= 90.0%)")
    print(f"Noise Precision : {noise_precision * 100:.1f}%  (target >= 85.0%)")
    print(f"Signal F1       : {f1 * 100:.1f}%")
    print(f"Category Acc    : {cat_acc * 100:.1f}%")
    print(f"Stages          : {stage_counts}")
    print(f"PASS TARGETS    : {report['passes_intent_targets']}")
    print(f"Saved report -> {out_file}")


if __name__ == "__main__":
    main()

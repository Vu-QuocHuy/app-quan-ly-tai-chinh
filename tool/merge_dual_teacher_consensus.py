"""Merge & compare Dual-Teacher outputs (Qwen3-VL-8B vs Gemma-3-12B) with Arithmetic Consensus.

Usage:
  python3 tool/merge_dual_teacher_consensus.py \
      --qwen path/to/qwen3.jsonl \
      --gemma path/to/gemma3.jsonl \
      --out artifacts/distilled_receipt_lines/
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def load_by_id(path: Path) -> dict[str, dict]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        out[r["image_id"]] = r
    return out


def merge(qwen_path: Path, gemma_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    q_map = load_by_id(qwen_path)
    g_map = load_by_id(gemma_path)
    all_ids = sorted(set(q_map) | set(g_map))

    tier1_consensus = []  # Both teachers verified AND agree on total & line count
    tier2_gt_verified = []  # At least one teacher matches GT total via line sum
    disagreed = []

    q_verified = g_verified = both_present = 0

    for iid in all_ids:
        q = q_map.get(iid)
        g = g_map.get(iid)
        if q and g:
            both_present += 1
        qv = bool(q and q.get("verified"))
        gv = bool(g and g.get("verified"))
        if qv:
            q_verified += 1
        if gv:
            g_verified += 1

        if qv and gv:
            q_tot = q.get("sum_lines", 0)
            g_tot = g.get("sum_lines", 0)
            q_n = len(q.get("lines", []))
            g_n = len(g.get("lines", []))
            if abs(q_tot - g_tot) <= 500 and q_n == g_n:
                tier1_consensus.append({
                    **q,
                    "consensus_tier": "tier1_dual_agree",
                    "gemma_total": g.get("pred_total"),
                })
                continue

        # Fallback to GT-backed single teacher if GT total exists
        if qv and q.get("gt_lines_sum_matches"):
            tier2_gt_verified.append({**q, "consensus_tier": "tier2_qwen_gt_verified"})
        elif gv and g.get("gt_lines_sum_matches"):
            tier2_gt_verified.append({**g, "consensus_tier": "tier2_gemma_gt_verified"})
        else:
            disagreed.append({
                "image_id": iid,
                "qwen_verified": qv,
                "gemma_verified": gv,
                "qwen_sum": q.get("sum_lines") if q else None,
                "gemma_sum": g.get("sum_lines") if g else None,
                "gt_total": (q or g).get("gt_total"),
            })

    gold = tier1_consensus + tier2_gt_verified
    (out_dir / "gold_receipts.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in gold) + ("\n" if gold else ""),
        encoding="utf-8",
    )

    # Export flat line-items CSV for training lightweight category/line classifiers
    cat_counts = Counter()
    with (out_dir / "gold_line_items.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["dataset", "image_id", "consensus_tier", "seller", "name", "qty", "unit_price", "amount", "category"])
        for r in gold:
            for item in r.get("lines", []):
                cat_counts[item["category"]] += 1
                writer.writerow([
                    r.get("dataset", ""),
                    r["image_id"],
                    r["consensus_tier"],
                    r.get("seller") or "",
                    item["name"],
                    item["qty"],
                    item["unit_price"],
                    item["amount"],
                    item["category"],
                ])

    report = {
        "total_unique_images": len(all_ids),
        "both_teachers_present": both_present,
        "qwen3_verified": q_verified,
        "gemma3_verified": g_verified,
        "tier1_dual_agree_receipts": len(tier1_consensus),
        "tier2_gt_verified_receipts": len(tier2_gt_verified),
        "total_gold_receipts": len(gold),
        "total_gold_line_items": sum(cat_counts.values()),
        "category_distribution": dict(cat_counts),
        "disagreed_or_rejected": len(disagreed),
    }
    (out_dir / "consensus_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--qwen", type=Path, required=True)
    ap.add_argument("--gemma", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    merge(args.qwen, args.gemma, args.out)


if __name__ == "__main__":
    main()

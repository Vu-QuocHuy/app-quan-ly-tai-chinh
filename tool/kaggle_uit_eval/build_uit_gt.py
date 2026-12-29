"""Build the UIT-MLReceipts ground-truth file (schema of artifacts/ocr_step1/split.jsonl) from COCO train.json.

Usage: python -I build_uit_gt.py --train-json UIT-MLReceipts/train.json --out artifacts/ocr4/uit_gt.jsonl --meta artifacts/ocr4/uit_gt_meta.jsonl

Only images that carry human text (text not in {"", "a", "###"}) are emitted (about 250 of 1000).
The Kaggle copy of train.json has EMPTY "segmentation", so each line's segmentation is the axis-aligned
bbox rectangle [[x,y, x+w,y, x+w,y+h, x,y+h]] (same x,y,x,y... flat polygon layout as split.jsonl).
"""
import argparse
import datetime as dt
import json
import re
from collections import defaultdict

JUNK = {"", "a", "###"}


def parse_total(texts):
    """Return (value, status). Only annotated TOTAL_COST text that contains a number is used."""
    vals = []
    status = "none"
    for t in texts:
        m = re.search(r"\d[\d.,]*\d|\d", t)
        if not m:
            continue
        tok = m.group(0)
        if re.fullmatch(r"\d+", tok):
            v = int(tok)
        elif re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", tok):  # thousands groups: 8.500 / 24,164 / 4,305,000
            v = int(re.sub(r"[.,]", "", tok))
        elif re.fullmatch(r"\d{1,3}(?:[.,]\d{3})*[.,]\d{2}", tok):  # + decimals: 58,500.00 / 17.800,00
            v = int(re.sub(r"[.,]", "", tok[:-3]))
        else:
            status = "unparseable:" + tok  # e.g. 32.8000 -> not guessed
            continue
        vals.append(v)
    uniq = sorted(set(vals))
    if len(uniq) == 1:
        return uniq[0], "ok"
    if len(uniq) > 1:
        return None, "ambiguous:" + ",".join(map(str, uniq))
    return None, status


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def _mk(y, mo, d):
    if y < 100:
        y += 2000
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def parse_date(texts):
    """Return (YYYY-MM-DD, form). Per-annotation regexes (no concatenation across annotations)."""
    pats = [
        # (regex, handler, form)
        (r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", lambda g: _mk(int(g[0]), int(g[1]), int(g[2])), "yyyy-mm-dd"),
        (r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\d)", None, "dmy4"),
        (r"ng[aà]y\s*(\d{1,2})\s*th[aá]ng\s*(\d{1,2})\s*n[aă]m\s*(\d{4})", lambda g: _mk(int(g[2]), int(g[1]), int(g[0])), "ngay-thang-nam"),
        (r"(?<![\d.])(?<!\d:)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})(?![\d:])", None, "dmy2"),
        (r"(?<!\d)(\d{1,2})\s+([A-Za-z]{3})\s+(\d{2})(?!\d)", lambda g: _mk(int(g[2]), MONTHS[g[1].lower()], int(g[0])) if g[1].lower() in MONTHS else None, "d-mon-yy"),
    ]
    for rx, fn, form in pats:
        for t in texts:
            m = re.search(rx, t, re.I)
            if not m:
                continue
            g = m.groups()
            if fn is None:  # a/b/year: dd/mm by default, mm/dd only if forced by day > 12 in 2nd slot
                a, b, y = int(g[0]), int(g[1]), int(g[2])
                if a > 12 or b <= 12:
                    d = _mk(y, b, a)
                    f = form
                else:
                    d = _mk(y, a, b)
                    f = form + "-mdy"
            else:
                d, f = fn(g), form
            if d is not None and 2015 <= d.year <= 2026:
                return d.isoformat(), f
    return None, "none"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-json", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--meta", required=True)
    a = ap.parse_args()
    d = json.load(open(a.train_json, encoding="utf-8"))
    cn = {c["id"]: c["name"] for c in d["categories"]}
    files = {i["id"]: i for i in d["images"]}
    by = defaultdict(list)
    for ann in d["annotations"]:
        t = str(ann.get("text", "")).strip()
        if t in JUNK:
            continue
        by[ann["image_id"]].append(ann)
    n = 0
    with open(a.out, "w", encoding="utf-8") as fo, open(a.meta, "w", encoding="utf-8") as fm:
        for iid in sorted(by, key=lambda k: files[k]["file_name"]):
            anns = by[iid]
            lines = []
            for ann in anns:
                x, y, w, h = ann["bbox"]
                seg = ann["segmentation"] or [[x, y, x + w, y, x + w, y + h, x, y + h]]
                lines.append({"text": str(ann["text"]).strip(), "label": cn[ann["category_id"]], "segmentation": seg})
            def of(lbl):
                return sorted((l for l in lines if l["label"] == lbl), key=lambda l: (l["segmentation"][0][1], l["segmentation"][0][0]))
            sellers = [l["text"].lower() for l in of("SELLER")]
            seller = " ".join(sellers) if sellers else None
            total, tstat = parse_total([l["text"] for l in lines if l["label"] == "TOTAL_COST"])
            date, dform = parse_date([l["text"] for l in of("TIMESTAMP")])
            row = {"image_id": files[iid]["file_name"], "seller": seller, "total": total, "date": date, "lines": lines, "split": "uit"}
            fo.write(json.dumps(row, ensure_ascii=False) + "\n")
            fm.write(json.dumps({"image_id": row["image_id"], "width": files[iid]["width"], "height": files[iid]["height"],
                                 "seller_parts": sellers, "total_status": tstat, "date_form": dform}, ensure_ascii=False) + "\n")
            n += 1
    print("rows", n)


if __name__ == "__main__":
    main()

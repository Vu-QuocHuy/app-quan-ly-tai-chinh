"""Rescore saved Zipformer runs without touching training or Android."""
import csv, json, re, unicodedata
import sys
from collections import Counter, defaultdict
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / "artifacts/voice_asr/zipformer_v2_20/rescore"
out.mkdir(exist_ok=True)
if __package__:
    from .voice_score import align, spoken, tone, words
else:
    from voice_score import align, spoken, tone, words


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        rows = {(r["split"],r["file"]):r for r in csv.DictReader(f)}
    for (split, _), row in rows.items():
        if split == "finvoice_test":
            row["reference"] = re.sub(r"\d+", lambda m: " ".join(spoken(int(m[0]))), row["reference"])
    return rows


v1 = read(root/"build/finmi-v1-1912/predictions.csv")
v2 = read(out.parent/"zipformer_multiset/predictions.csv")
assert v1.keys()==v2.keys()
v3 = read(Path(sys.argv[1])) if len(sys.argv) == 2 else None
if v3 is not None:
    if v3.keys() != v2.keys():
        raise ValueError("Incomplete or different V3 holdouts; no full-suite score")
    out = Path(sys.argv[1]).resolve().parent / "rescore"
    out.mkdir(exist_ok=True)
stats = defaultdict(Counter)
pairs = Counter()
stages = ["raw","numbers","numbers_tones","plus_hong","numbers_tones_strip_final_unk"]
with (out/"lifemate_errors.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer = csv.writer(f)
    latest = "V3" if v3 else "V2"
    writer.writerow(["file","reference",latest,"errors","alignment"])
    for key,r in v2.items():
        group,file = key
        assert v1[key]["reference"]==r["reference"] and v1[key]["tuned_hypothesis"]==r["base_hypothesis"]
        runs = [("original",v1[key]["base_hypothesis"]),("V1",r["base_hypothesis"]),("V2",r["tuned_hypothesis"])]
        if v3:
            assert r["reference"] == v3[key]["reference"]
            assert r["tuned_hypothesis"].replace("<unk>", "").replace("<sos/eos>", "") == v3[key]["base_hypothesis"]
            runs.append(("V3", v3[key]["tuned_hypothesis"]))
        for i,stage in enumerate(stages):
            ref = words(r["reference"],i)
            for model,h in runs:
                if v3:
                    h = h.replace("<unk>", "").replace("<sos/eos>", "")
                edits = list(align(ref,words(h,i)))
                for g in ([group] if group=="lifemate_finance_holdout" else [group,"ALL"]):
                    c = stats[stage,g,model]
                    c.update(dict(clips=1,words=len(ref),errors=len(edits),exact=int(not edits)))
                    c.update(x[0] for x in edits)
                if i==2 and model==latest and group=="lifemate_holdout" and edits:
                    pairs.update(edits)
                    writer.writerow([file,r["reference"],h,len(edits),json.dumps(edits,ensure_ascii=False)])
with (out/"metrics.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w = csv.writer(f)
    w.writerow("stage split model clips words errors sub del ins exact WER_pct accuracy_pct exact_pct".split())
    for k,c in sorted(stats.items()):
        wer = 100*c["errors"]/c["words"]
        vals = [*k,*[c[t] for t in "clips words errors sub del ins exact".split()],round(wer,4),round(100-wer,4),round(100*c["exact"]/c["clips"],4)]
        w.writerow(vals)
        if k[0]==("numbers_tones" if v3 else stages[-1]) and (k[1]=="ALL" or k[2]==latest):
            print(*vals)
print(pairs.most_common(18))

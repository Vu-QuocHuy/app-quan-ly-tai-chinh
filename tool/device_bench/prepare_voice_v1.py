"""Prepare fixed V1 WAVs and verify Kaggle scoring. Run from repo root."""
import csv, io, shutil, subprocess, sys, wave, zipfile
from array import array
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kaggle_zipformer_multiset.voice_score import words, align

root = Path("build/voice_v1")
src = Path("artifacts/voice_asr/v1_fp32_v20")
quant = src.parent / "v1_int8_kaggle"


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def labels():
    rows = read(src / "predictions2500.csv")
    refs = read(quant / "onnx_predictions.csv")
    by_path = {r["path"]: r for r in refs}
    assert len(rows) == len(refs) == len(by_path) == len({r["path"] for r in rows}) == 2500
    assert sum(r["finance"] == "True" for r in rows) == 117
    result = {}
    for i, row in enumerate(rows, 1):
        r = by_path[row["path"]]
        assert all(row[k] == r[k] for k in ("reference", "split", "finance", "words"))
        result[f"v1_{i:04}.wav"] = r
    return result


def prepare():
    data = labels()
    folder = root / "input"
    folder.mkdir(parents=True, exist_ok=True)
    rates, smoke, totals = Counter(), {}, Counter()
    with zipfile.ZipFile(src / "audio2500.zip") as z, (root / "levels.txt").open("w") as levels:
        assert len(z.namelist()) == 2500 and set(z.namelist()) == {r["path"] for r in data.values()}
        for name, r in data.items():
            ref = words(r["reference"], 2)
            totals["words"] += len(ref)
            for k in ("fp32", "int8"):
                totals[k] += len(list(align(ref, words(r[k], 2))))
            wav = z.read(r["path"])
            with wave.open(io.BytesIO(wav)) as w:
                assert w.getnchannels() == 1 and w.getsampwidth() == 2
                rate = w.getframerate()
                rates[rate] += 1
                smoke.setdefault(rate, name)
                samples = array("h", w.readframes(w.getnframes()))
                if sys.byteorder != "little":
                    samples.byteswap()
                step = rate // 5
                bits = "".join("1" if max(map(abs, samples[i:i+step])) > 327.68 else "0"
                               for i in range(0, len(samples), step))
                print(name, bits, file=levels)
            (folder / name).write_bytes(wav)
    print(totals, rates)
    assert totals == dict(words=30775, fp32=1562, int8=1714)
    assert rates == {16000: 2108, 24000: 392}
    (folder / "smoke.txt").write_text("\n".join(smoke.values()) + "\n")
    subprocess.run(["dart", "tool/device_bench/voice_endpoint.dart"], check=True)
    for prec, dest, source in [("fp32", "bench_models/voice", root), ("int8", "voice", quant)]:
        target = root / "assets" / dest
        target.mkdir(parents=True, exist_ok=True)
        for part in ("encoder", "decoder", "joiner"):
            f = source / f"zipformer_{part}_{prec}.onnx"
            shutil.copyfile(f, target / f.name)


if __name__ == "__main__":
    prepare()

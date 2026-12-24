"""CPU comparison, one token per frame, same WAV and no VAD for both decoders."""
import csv
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
import kaldi_native_fbank as knf
import onnxruntime as ort

root = Path(__file__).resolve().parents[2]
out = root / "artifacts/voice_asr/zipformer_v2_20"
voice = root / "android/app/src/main/assets/voice"
tokens = {int(i): p for p,i in (s.rsplit(maxsplit=1) for s in (voice/"tokens.txt").read_text().splitlines())}
opts = ort.SessionOptions()
opts.intra_op_num_threads = 1
opts.inter_op_num_threads = 1


def sessions(folder, precision):
    return [ort.InferenceSession(str(folder/f"zipformer_{part}_{precision}.onnx"), opts,
                                 providers=["CPUExecutionProvider"]) for part in ("encoder","decoder","joiner")]


def features(path):
    pcm, rate = sf.read(path, dtype="float32")
    assert rate == 16000 and pcm.ndim == 1
    cfg = knf.FbankOptions()
    cfg.frame_opts.snip_edges = False
    cfg.frame_opts.dither = 0
    cfg.mel_opts.num_bins = 80
    cfg.mel_opts.high_freq = -400
    fb = knf.OnlineFbank(cfg)
    fb.accept_waveform(rate, np.pad(pcm,(0,4800)).tolist())
    fb.input_finished()
    x = np.stack([fb.get_frame(i) for i in range(fb.num_frames_ready)])[None]
    return {"x": x, "x_lens": np.array([x.shape[1]],np.int64)}


def decode(frames, dec, join, width):
    beam = {(0,0): 0.0}
    cache = {}
    for frame in frames:
        ctx = [h[-2:] for h in beam]
        missing = list(set(ctx)-cache.keys())
        if missing:
            cache.update(zip(missing, dec.run(None, {"y":np.array(missing,np.int64)})[0]))
        z = join.run(None, {"encoder_out":np.repeat(frame[None],len(ctx),axis=0),
                             "decoder_out":np.stack([cache[c] for c in ctx])})[0]
        z -= z.max(axis=1,keepdims=True)
        z -= np.log(np.exp(z).sum(axis=1,keepdims=True))
        scores = {}
        for (h,score),row in zip(beam.items(),z):
            ids = [row.argmax()] if width==1 else [0, *(np.argpartition(-row[1:],width)[:width]+1)]
            for i in ids:
                hyp = h+(int(i),) if i else h
                scores[hyp] = np.logaddexp(scores.get(hyp,-np.inf),score+float(row[i]))
        beam = dict(sorted(scores.items(),key=lambda x:-x[1])[:width])
    return "".join(tokens[i] for i in next(iter(beam))[2:] if i>2).replace("▁"," ").strip()


if __name__ == "__main__":
    original = "--original" in sys.argv
    enc,dec,join = sessions(voice if original else out,"int8")
    destination = out / ("original_cpu.csv" if original else "cpu.csv")
    data = root/"build/device_bench"
    paths = {"lifemate_holdout": data/"kaggle_lifemate_bench_20261219/audio",
             "g_group_holdout": data/"suites/g_group_finance/voice",
             "finvoice_test": data/"suites/finvoice_test/voice"}
    with (paths["finvoice_test"]/"transcripts.csv").open(encoding="utf-8-sig") as labels:
        finvoice = {r["file"]: r["text"] for r in csv.DictReader(labels)}
    with (out/"zipformer_multiset/predictions.csv").open(encoding="utf-8-sig") as f, destination.open("w") as dest:
        w = csv.writer(dest)
        w.writerow(["split","file","reference","greedy"] + ([] if original else ["beam3"]))
        for r in csv.DictReader(f):
            if r["split"] not in paths:
                continue
            if r["split"] == "finvoice_test":
                r["reference"] = finvoice[r["file"]]
            x = features(paths[r["split"]]/r["file"])
            y,n = enc.run(None,x)
            widths = (1,) if original else (1,3)
            w.writerow([r["split"],r["file"],r["reference"],*[decode(y[0,:n[0]],dec,join,k) for k in widths]])
            dest.flush()

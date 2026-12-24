"""Evaluate a separate joiner with reserved output ids suppressed."""
import onnx
from onnx.numpy_helper import to_array, from_array
from compare_cpu import out, sessions, features, decode, root, tokens
import csv
import onnxruntime as ort
from compare_cpu import opts

assert [tokens[i] for i in (1,2)] == ["<sos/eos>","<unk>"]
graph = onnx.load(out/"zipformer_joiner_int8.onnx")
bias, = [i for i in graph.graph.initializer if i.name=="output_linear.bias"]
b = to_array(bias).copy()
b[1:3] = -10000
bias.CopyFrom(from_array(b,bias.name))
masked = out/"joiner_reserved_mask.onnx"
onnx.save(graph,masked)
enc,dec,join = sessions(out,"int8")
alt = ort.InferenceSession(str(masked),opts,providers=["CPUExecutionProvider"])
with (out/"zipformer_multiset/predictions.csv").open(encoding="utf-8-sig") as f, (out/"masked.csv").open("w") as dest:
    w=csv.writer(dest)
    w.writerow(["split","file","reference","greedy","masked"])
    for r in csv.DictReader(f):
        if r["split"]!="lifemate_holdout" or not r["reference"].endswith("?"):
            continue
        x=features(root/"build/device_bench/kaggle_lifemate_bench_20261219/audio"/r["file"])
        y,n=enc.run(None,x)
        w.writerow([r["split"],r["file"],r["reference"],*[decode(y[0,:n[0]],dec,j,1) for j in (join,alt)]])

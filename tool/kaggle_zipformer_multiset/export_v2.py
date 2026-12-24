"""Export V2 through the Android FP32 graphs. Pass the original jit_script.pt."""
import sys
from pathlib import Path
import numpy as np
import torch
import onnx
from onnx.numpy_helper import to_array, from_array
from onnxruntime.quantization import quantize_dynamic, QuantType

root = Path(__file__).resolve().parents[2]
out = root / "artifacts/voice_asr/zipformer_v2_20"
assets = root / "android/app/src/main/assets/bench_models/voice"
torch.set_num_threads(2)
base = torch.jit.load(sys.argv[1], map_location="cpu").state_dict()
model = torch.jit.load(str(out / "zipformer_multiset/zipformer_jit_finetuned.pt"), map_location="cpu").eval()
tuned = model.state_dict()


def variants(t):
    yield t.numpy()
    if t.ndim == 2:
        yield t.numpy().T


mapping = {}
for name, tensor in base.items():
    if name.startswith("encoder_embed."):
        continue  # duplicate alias of encoder.encoder_embed
    for a, b in zip(variants(tensor), variants(tuned[name])):
        key = a.shape, a.tobytes()
        if key in mapping:
            assert np.array_equal(mapping[key], b)
        mapping[key] = b
down = [k for k in base if "downsample" in k and k.endswith(".bias")]
for part in ("encoder", "decoder", "joiner"):
    graph = onnx.load(assets / f"zipformer_{part}_fp32.onnx")
    for weight in graph.graph.initializer:
        a = to_array(weight)
        b = mapping.get((a.shape, a.tobytes()))
        if b is None:
            k, = [k for k in down if base[k].numel() == a.size and
                  np.allclose(base[k].softmax(0).numpy(), a.flatten(), atol=1e-7)]
            b = tuned[k].softmax(0).numpy().reshape(a.shape)
        assert np.isfinite(b).all() and b.shape == a.shape
        weight.CopyFrom(from_array(b, weight.name))
    fp = out / f"zipformer_{part}_fp32.onnx"
    onnx.save(graph, fp)
    quantize_dynamic(str(fp), str(out / f"zipformer_{part}_int8.onnx"),
                     weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul", "Gemm", "Gather"])

from pathlib import Path
import hashlib
import sys

base_path = Path(sys.argv[1])
tuned_path = Path(sys.argv[2])
assert hashlib.sha256(base_path.read_bytes()).hexdigest() == "61f67e220c550c9fc9a8879e01499574023c0025fa51315ad0d7ca82336afaee"
assert hashlib.sha256(tuned_path.read_bytes()).hexdigest() == "faec9a43103a50e5f1b56af03258e66247d5825fa793e3213f436c4ccc830c1b"
out=Path('build/voice_v1')
out.mkdir(parents=True, exist_ok=True)
assets=Path('android/app/src/main/assets/bench_models/voice')
import numpy as np
import torch
import onnx
from onnx.numpy_helper import to_array, from_array
from onnxruntime.quantization import quantize_dynamic, QuantType

torch.set_num_threads(2)
base = torch.jit.load(base_path, map_location="cpu").state_dict()
model = torch.jit.load(str(tuned_path), map_location="cpu").eval()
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


    def tensors(path):
        return {w.name.replace("_Transposed", ""): to_array(w)
                for w in onnx.load(path).graph.initializer}

    filename = f"zipformer_{part}_int8.onnx"
    actual = tensors(out / filename)
    expected = tensors(Path("artifacts/voice_asr/v1_int8_kaggle") / filename)
    assert actual.keys() == expected.keys()
    for key, value in actual.items():
        np.testing.assert_array_equal(value, expected[key])

"""Checks the two demo APKs: right models, one ABI, no mix-up. Prints SHA-256."""
import hashlib
import os
import sys
import zipfile

INT8 = {"viesvtr_int8_static.onnx", "layout_kie_int8.onnx"} | {f"zipformer_{p}_int8.onnx" for p in ("encoder", "decoder", "joiner")}
FP32 = {"viesvtr_fp32.onnx", "layout_kie_fp32.onnx"} | {f"zipformer_{p}_fp32.onnx" for p in ("encoder", "decoder", "joiner")}
# Weights of the 2.500-clip test (fine-tuned Zipformer). The base model has the
# same names and FP32 sizes, so only the hash tells them apart.
TRAINED = {
    "zipformer_encoder_fp32.onnx": "cd148d74c12b3ae8a3f20dd8f947af0c079fc7e7a0e40f58950c8e10273867e7",
    "zipformer_decoder_fp32.onnx": "256e6da4c4280991c2e8ad42496f494f1a436da1d1b6ec8da41000c6eb2f2a2c",
    "zipformer_joiner_fp32.onnx": "c6cbb891e7c4b3d902d7954681c6cc9ba76f8e53908eafbcf87f0e5251fec97a",
    "zipformer_encoder_int8.onnx": "db9bfbf26095047c11f17a045b65d48b9ea4b839ccebcdb2de656a4151bd49a0",
    "zipformer_decoder_int8.onnx": "b6587a6b675ea3dcd4766edc0a759568b7434f79885d7d88bf75d29185cf4717",
    "zipformer_joiner_int8.onnx": "3abfda46ff45debf116519ef51863a6e9dec861942e7bc3ec806b1e99d48b5f0",
}
SHARED = {"ppocrv6_tiny_det.onnx", "silero_vad.onnx"}


def check(path: str, expected: set[str]) -> list[str]:
    with zipfile.ZipFile(path) as apk:
        names = apk.namelist()
        problems = []
        models = {n.rsplit("/", 1)[-1] for n in names if n.endswith(".onnx")}
        if models != expected | SHARED:
            problems.append(f"models differ: {sorted(models ^ (expected | SHARED))}")
        for name in names:
            wanted = TRAINED.get(name.rsplit("/", 1)[-1])
            if wanted and hashlib.sha256(apk.read(name)).hexdigest() != wanted:
                problems.append(f"wrong weights: {name}")
        abis = {n.split("/")[1] for n in names if n.startswith("lib/") and n.endswith(".so")}
        if abis != {"arm64-v8a"}:
            problems.append(f"ABIs: {sorted(abis)}")
        unused = os.path.getsize(path) - sum(i.compress_size for i in apk.infolist())
        if unused > 5_000_000:  # zip headers and alignment take far less
            problems.append(f"{unused / 1e6:.0f} MB of empty space: package again from scratch")
        # Kotlin strings are in the dex files: this one marks the V5C engine.
        if not any(b"+v5c" in apk.read(n) for n in names if n.endswith(".dex")):
            problems.append("no V5C engine code")
    return problems


def main() -> int:
    before, after = sys.argv[1:3]
    failed = False
    for path, expected in ((before, FP32), (after, INT8)):
        problems = check(path, expected)
        with open(path, "rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        print(f"{'FAIL' if problems else 'OK'}  {digest}  {path}")
        for problem in problems:
            print("   ", problem)
        failed |= bool(problems)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

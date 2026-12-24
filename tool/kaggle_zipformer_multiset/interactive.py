"""Build the notebook for interactive Kaggle sessions without submitting a run."""
import base64, hashlib, json, re, unicodedata
from pathlib import Path

root = Path(__file__).resolve().parent
source = (root / "train_zipformer_multiset.py").read_text()
manifest = root.parents[1] / "artifacts/voice_asr/zipformer_v2_20/zipformer_v2_work/items.json"
old = json.loads(manifest.read_text())
fingerprints = set()
for name in ("vietspeech", "bud500", "vivoice"):
    for row in old["train_" + name]:
        text = " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", row["text"]).lower()))
        fingerprints.add(hashlib.sha256(text.encode()).digest()[:8])
assert len(fingerprints) == 45000
encoded = base64.b64encode(b"".join(sorted(fingerprints))).decode()
source = source.replace('V2_TRAIN_HASHES = ""', f'V2_TRAIN_HASHES = "{encoded}"')
compile(source, "train_zipformer_multiset.py", "exec")
inputs = json.loads((root / "kernel-metadata.json").read_text())["dataset_sources"]
setup = """import subprocess, sys, os
from pathlib import Path
from kaggle_secrets import UserSecretsClient

from getpass import getpass
def load_token():
    try:
        value = UserSecretsClient().get_secret("HF_TOKEN")
    except Exception as exc:
        if os.environ.get("KAGGLE_KERNEL_RUN_TYPE", "").lower() != "interactive":
            raise RuntimeError("HF_TOKEN required for V4") from exc
        value = getpass("HF_TOKEN (hidden): ")
    if not value or not value.strip():
        raise RuntimeError("HF_TOKEN is empty")
    os.environ["HF_TOKEN"] = value.strip()
load_token()
for pattern in ("manifest.csv", "aux_manifest.csv", "vivos/train/prompts.txt"):
    if not next(Path("/kaggle/input").rglob(pattern), None):
        raise RuntimeError("Missing input: " + pattern)
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = "180"
def install(*packages):
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *packages])
install("sentencepiece", "huggingface_hub>=0.30")
probe = "import torchaudio; assert hasattr(torchaudio.functional, 'rnnt_loss')"
if subprocess.call([sys.executable, "-c", probe]):
    install("torch==2.8.0", "torchaudio==2.8.0", "torchvision==0.23.0",
            "--index-url", "https://download.pytorch.org/whl/cu126")
    subprocess.check_call([sys.executable, "-c", probe])
"""
run = """import subprocess, sys
subprocess.run([sys.executable, "-u", "/kaggle/working/train_zipformer_multiset.py"], check=True)
"""
download = """import shutil
from IPython.display import FileLink, display
shutil.make_archive("zipformer_results", "zip", "/kaggle/working/zipformer_multiset")
display(FileLink("zipformer_results.zip"))
"""
intro = """# Zipformer 30M · Fine-tune tiếng Việt
Chọn GPU T4 ×2, Internet On và bật HF_TOKEN. Gắn 4 input sau rồi chọn Run All.

""" + "\n".join("- " + ref for ref in inputs) + """

Tối đa 3 epoch × 8.000 lượt. Mốc V2 là 1.574 lỗi / 23.541 từ. V4 chỉ được chọn khi validation cải thiện, tập chính giảm lỗi và LifeMate Finance không tăng lỗi. V4 cần HF_TOKEN để chạy đủ các bộ dữ liệu. Tải ZIP trước khi tắt phiên. Đọc summary.json → vi và fp32_default. Dùng default_fp32.pt làm đầu vào cho bước tối ưu sau.
"""
cells = []
for i, content in enumerate([intro, setup, "%%writefile /kaggle/working/train_zipformer_multiset.py\n" + source, run, download]):
    cell = dict(cell_type="code" if i else "markdown", metadata={}, source=content.splitlines(True), id=f"zipformer-{i}")
    if i:
        cell.update(outputs=[], execution_count=None)
        if i != 2:
            compile(content, f"cell{i}", "exec")
    cells.append(cell)
notebook = dict(nbformat=4, nbformat_minor=5, cells=cells,
                metadata={"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}})
(root / "Zipformer_Run_All.ipynb").write_text(json.dumps(notebook, ensure_ascii=False, indent=1))

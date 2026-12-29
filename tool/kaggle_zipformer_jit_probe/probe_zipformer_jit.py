"""Check whether the app's exact Zipformer TorchScript export can be fine-tuned."""

import json
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download


MODEL_ID = "hynt/Zipformer-30M-RNNT-6000h"


def main() -> None:
    if not torch.cuda.is_available() or torch.cuda.device_count() != 2:
        raise RuntimeError(f"Expected two Kaggle T4 GPUs; found {torch.cuda.device_count()}")
    print(f"[GPU] {torch.cuda.get_device_name(0)} + {torch.cuda.get_device_name(1)}", flush=True)

    checkpoint = hf_hub_download(MODEL_ID, "jit_script.pt")
    model = torch.jit.load(checkpoint, map_location="cpu").to("cuda:0")
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    if not params:
        raise RuntimeError("Zipformer TorchScript export exposes no trainable parameters")

    device = torch.device("cuda:0")
    features = torch.randn(1, 64, 80, device=device)
    lengths = torch.tensor([64], device=device)
    encoder_out, encoder_lens = model.encoder(features, lengths)
    decoder_in = torch.tensor([[-1, -1, 1, 2, 3]], dtype=torch.long, device=device)
    decoder_out = model.decoder(decoder_in, need_pad=True)
    logits = model.joiner(encoder_out.unsqueeze(2), decoder_out.unsqueeze(1))
    loss = logits.float().square().mean()
    loss.backward()

    grad_params = [p for p in params if p.grad is not None]
    if not grad_params or not any(torch.isfinite(p.grad).all() for p in grad_params):
        raise RuntimeError("Zipformer gradients are missing or non-finite")
    optimizer = torch.optim.AdamW(params, lr=1e-6)
    optimizer.step()
    result = {
        "model": MODEL_ID,
        "parameters": sum(p.numel() for p in params),
        "gradient_tensors": len(grad_params),
        "encoder_shape": list(encoder_out.shape),
        "encoder_frames": int(encoder_lens[0]),
        "logits_shape": list(logits.shape),
        "smoke_loss": float(loss.detach()),
        "optimizer_step": "passed",
    }
    Path("/kaggle/working/zipformer_jit_probe.json").write_text(json.dumps(result, indent=2) + "\n")
    print("[ZIPFORMER GRADIENT PROBE] " + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()

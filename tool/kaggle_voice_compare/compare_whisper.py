"""Transcribe the device benchmark WAVs with multilingual Whisper Base on Kaggle."""

import csv
import time
import wave
from pathlib import Path

import numpy as np
import torch
from transformers import AutoProcessor, WhisperForConditionalGeneration


VOICE = Path('/kaggle/input/datasets/tuananhnguyendinh/finmi-voice-compare-20261219/voice')
OUT = Path('/kaggle/working/whisper_base.csv')

processor = AutoProcessor.from_pretrained('openai/whisper-base')
model = WhisperForConditionalGeneration.from_pretrained('openai/whisper-base').to('cuda').eval()
rows = list(csv.DictReader((VOICE / 'transcripts.csv').open(encoding='utf-8-sig')))
assert len(rows) == 649 and all((VOICE / row['file']).is_file() for row in rows)

with OUT.open('w', encoding='utf-8', newline='') as handle:
    writer = csv.DictWriter(handle, fieldnames=['file', 'hypothesis', 'wall_ms'])
    writer.writeheader()
    for index, row in enumerate(rows, 1):
        with wave.open(str(VOICE / row['file']), 'rb') as wav:
            assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 16000)
            audio = np.frombuffer(wav.readframes(wav.getnframes()), dtype='<i2').astype(np.float32) / 32768
        features = processor(audio, sampling_rate=16000, return_tensors='pt').input_features.to('cuda')
        torch.cuda.synchronize()
        started = time.perf_counter()
        with torch.inference_mode():
            tokens = model.generate(features, language='vi', task='transcribe', max_new_tokens=128)
        torch.cuda.synchronize()
        writer.writerow({
            'file': row['file'],
            'hypothesis': processor.batch_decode(tokens, skip_special_tokens=True)[0].strip(),
            'wall_ms': round((time.perf_counter() - started) * 1000),
        })
        handle.flush()
        if index % 50 == 0:
            print(f'{index}/{len(rows)}', flush=True)

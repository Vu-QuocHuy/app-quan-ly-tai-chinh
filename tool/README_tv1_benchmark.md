# TV1 receipt OCR benchmark

The summary reports successful and failed requests separately. Latency percentiles use successful requests only, so fast HTTP 429 responses cannot make OCR look faster. Use `flutter test tool/replay_tv1_warnings_test.dart --no-pub` for the app's warning rule on the archived B1 data. The API evidence metrics in the Python runner describe the server response before the Flutter rule.

Run from the repository root. This benchmark calls the authenticated `ai-api` `extract` endpoint and consumes quota. Use a test account; credentials stay in environment variables or the hidden password prompt.

## Freeze one sample

```bash
python3 tool/benchmark_tv1_receipts.py prepare \
  --limit 30 --seed 20261004 --sample artifacts/tv1/sample.jsonl
```

The existing MC-OCR labels provide seller, date and total. Review the selected labels manually before treating them as ground truth. Keep `sample.jsonl` fixed for every variant.

## Export the bytes the app actually sends

The exporter calls `optimizeReceiptImageForOcr` directly. `FINMI_BENCH_IMAGE_1600` stands for the `ai.extract.image_1600` flag: leave it unset for the B0 images and set it to `true` for the B1 images.

```bash
FINMI_BENCH_SAMPLE=artifacts/tv1/sample.jsonl \
FINMI_BENCH_PAYLOAD_DIR=artifacts/tv1/payload_b0 \
flutter test tool/export_ocr_payloads_test.dart

FINMI_BENCH_SAMPLE=artifacts/tv1/sample.jsonl \
FINMI_BENCH_PAYLOAD_DIR=artifacts/tv1/payload_b1 \
FINMI_BENCH_IMAGE_1600=true \
flutter test tool/export_ocr_payloads_test.dart
```

A payload manifest records the MIME type even when the exported file has a `.payload` suffix.

## Run each server configuration

Set `SUPABASE_TEST_EMAIL` and `SUPABASE_TEST_PASSWORD`, or enter them at the prompts. The config file supplies `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`.

```bash
python3 tool/benchmark_tv1_receipts.py run \
  --sample artifacts/tv1/sample.jsonl \
  --payload-manifest artifacts/tv1/payload_b0/payload_manifest.jsonl \
  --variant B0 --output artifacts/tv1/b0.jsonl

python3 tool/benchmark_tv1_receipts.py run \
  --sample artifacts/tv1/sample.jsonl \
  --payload-manifest artifacts/tv1/payload_b1/payload_manifest.jsonl \
  --variant B1 --output artifacts/tv1/b1.jsonl \
  --compare-to artifacts/tv1/b0.jsonl
```

Set the corresponding server setting before each run. Low thinking is the server flag `ai.extract.thinking_low` in `app_feature_flags`: on for B1/T, off for B0/I (the server caches flags for 30 seconds). Do not set `AI_EXTRACT_THINKING_LOW`, `AI_EXTRACT_MAX_OUTPUT_TOKENS`, `AI_EXTRACT_MEDIA_RESOLUTION` or `GEMINI_MODEL` for a B0/B1 comparison: they apply to every request, including B0. Set `AI_EXTRACT_MAX_OUTPUT_TOKENS` only after checking long receipts, and leave it unset for the initial T run. For attribution, run `T` with the B0 image manifest and low thinking, then `I` with the B1 image manifest and baseline thinking. The script refuses to overwrite an output file, so each independent run has its own record. It writes one row after every request, including failures.

`image_tokens` is the `IMAGE` entry of `usageMetadata.promptTokensDetails`; use it to confirm that a media resolution setting took effect. `latency_ms` is script-to-API wall time, not app UI time. `tokens` uses Gemini `usageMetadata.totalTokenCount` returned by `ai-api`; `token_coverage` exposes missing metadata. Counts of correct total and date use the full sample as denominator. `total_warning_recall` and false-positive rate score the API's `totalMinor` evidence against labeled total errors among successful responses; a small or zero `wrong_total_count` cannot support a strong M5 claim. p95 from 30 images is descriptive only. The script does not exercise the app's duplicate guard; evaluate M10 with five already-saved images in the app and verify no `extract` request was made.

## T3.5 model and T3.6 resolution trials

`--model` records the model configured on the server; it does not change server configuration. Keep `ai.extract.thinking_low` on and use the same 30-image sample and B1 payload manifest for every run. The current 30-image sample is split into three matched 10-image shards under `artifacts/tv1/` (local files, not in git) so a free key can stay within the 20-request daily limit recorded in the TV1 review. Run at most two shards per quota day, with the server setting unchanged across all three. For T3.5, set server secret `GEMINI_MODEL=gemini-3.8-flash`, leave `AI_EXTRACT_MEDIA_RESOLUTION` unset, and run one shard at a time (set `part` to 1, 2, then 3):

```bash
part=1
python3 tool/benchmark_tv1_receipts.py run \
  --sample "artifacts/tv1/sample_t3_part${part}.jsonl" \
  --payload-manifest "artifacts/tv1/payload_b1/payload_manifest_t3_part${part}.jsonl" \
  --config config/supabase.groq.local.json \
  --variant T3.5-gemini-3.8-flash --model gemini-3.8-flash \
  --output "artifacts/tv1/model_38_part${part}.jsonl"
```

Compare the merged 30 rows with the existing Gemini 3.6 B1 results on the same IDs. Check `model_version` on every successful row to confirm the server used the requested model. For T3.6, keep the selected model fixed and repeat the same three shards after setting server secret `AI_EXTRACT_MEDIA_RESOLUTION=medium`:

```bash
part=1
model=gemini-3.6-flash # T3.6 was measured on 3.6; use the model selected after T3.5
python3 tool/benchmark_tv1_receipts.py run \
  --sample "artifacts/tv1/sample_t3_part${part}.jsonl" \
  --payload-manifest "artifacts/tv1/payload_b1/payload_manifest_t3_part${part}.jsonl" \
  --config config/supabase.groq.local.json \
  --variant T3.6-medium --model "$model" \
  --output "artifacts/tv1/media_medium_part${part}.jsonl"
```

Compare `image_tokens`, total/date accuracy, latency, and estimated cost; accept the setting only if the image token count drops without crossing the accuracy floor. For a Standard paid-tier cost estimate, use `(input_tokens × $0.75 + (total_tokens − input_tokens) × $3.75) / 1,000,000`; these current rates are the same for Gemini 3.6 and 3.8 through 2026-12-31 ([Gemini API pricing](https://aistudio.google.com/docs/pricing), checked 2026-12-01; from 2027-01-01 the listed rates are $1.50 and $7.50). Free-tier usage is not billed, but the same estimate supports the model comparison. Clear both temporary secrets after the trials unless the team decides to apply them globally. Never rotate keys or projects to get around the daily quota.

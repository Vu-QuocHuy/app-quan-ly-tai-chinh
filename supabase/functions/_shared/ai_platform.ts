// Shared 9Router usage and server-side feature flag helpers.
// Kept free of network I/O so it can be unit tested with `deno test`.

type JsonObject = Record<string, unknown>;

export type AiProvider = "9router";

export type AiUsage = {
  inputTokens: number;
  outputTokens: number;
  thinkingTokens: number;
  cachedTokens: number;
  totalTokens: number;
};

/** AI optimization flags stored in `public.app_feature_flags`. */
export const aiFlagKeys = [
  "ai.chat.local_router",
  "ai.chat.merge_calls",
  "ai.chat.prompt_v2",
  "ai.telemetry.upload",
] as const;

export type AiFlagKey = typeof aiFlagKeys[number];

const aiFlagKeySet: ReadonlySet<string> = new Set(aiFlagKeys);

export function isAiFlagKey(value: string): value is AiFlagKey {
  return aiFlagKeySet.has(value);
}

export function emptyUsage(): AiUsage {
  return {inputTokens: 0, outputTokens: 0, thinkingTokens: 0, cachedTokens: 0, totalTokens: 0};
}

export function addUsage(target: AiUsage, value: AiUsage): void {
  target.inputTokens += value.inputTokens;
  target.outputTokens += value.outputTokens;
  target.thinkingTokens += value.thinkingTokens;
  target.cachedTokens += value.cachedTokens;
  target.totalTokens += value.totalTokens;
}

function count(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** OpenAI-compatible `usage` returned by 9Router chat completions. */
export function ninerRouterUsage(payload: unknown): AiUsage | null {
  if (!isObject(payload) || !isObject(payload.usage)) return null;
  const usage = payload.usage;
  const inputTokens = count(usage.prompt_tokens ?? usage.input_tokens);
  const outputTokens = count(usage.completion_tokens ?? usage.output_tokens);
  const completionDetails = isObject(usage.completion_tokens_details)
    ? usage.completion_tokens_details
    : isObject(usage.output_tokens_details)
    ? usage.output_tokens_details
    : {};
  const promptDetails = isObject(usage.prompt_tokens_details)
    ? usage.prompt_tokens_details
    : isObject(usage.input_tokens_details)
    ? usage.input_tokens_details
    : {};
  const thinkingTokens = count(completionDetails.reasoning_tokens);
  const cachedTokens = count(promptDetails.cached_tokens);
  const reportedTotal = count(usage.total_tokens);
  return {
    inputTokens,
    outputTokens,
    thinkingTokens,
    cachedTokens,
    totalTokens: reportedTotal > 0 ? reportedTotal : inputTokens + outputTokens,
  };
}

/** OpenAI-compatible chat completions use `finish_reason = length`. */
export function isNinerRouterOutputTruncated(payload: unknown): boolean {
  if (!isObject(payload) || !Array.isArray(payload.choices)) return false;
  const choice = payload.choices[0];
  return isObject(choice) && choice.finish_reason === "length";
}

/** Debug-only `x-finmi-flags` overrides for known AI flags. */
export function parseFlagOverrides(header: string | null): Map<AiFlagKey, boolean> {
  const overrides = new Map<AiFlagKey, boolean>();
  if (!header) return overrides;
  for (const part of header.split(",").slice(0, aiFlagKeys.length * 2)) {
    const [rawKey, rawValue] = part.split("=", 2).map((item) => item?.trim() ?? "");
    if (!rawKey || !isAiFlagKey(rawKey)) continue;
    const value = (rawValue ?? "").toLowerCase();
    if (["1", "true", "on"].includes(value)) overrides.set(rawKey, true);
    if (["0", "false", "off"].includes(value)) overrides.set(rawKey, false);
  }
  return overrides;
}

export type FlagRow = {key: string; enabled: boolean; rollout_percentage?: number | null};

/** Same bucketing as the Flutter client (`RemoteConfigService._isInRollout`). */
export async function rolloutBucket(userId: string, key: string): Promise<number> {
  const digest = new Uint8Array(
    await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${userId.trim()}:${key}`)),
  );
  let bucket = 0;
  for (const byte of digest.subarray(0, 4)) bucket = bucket * 256 + byte;
  return bucket % 100;
}

export async function evaluateAiFlags(
  rows: readonly FlagRow[],
  userId: string | null,
  overrides: ReadonlyMap<AiFlagKey, boolean> = new Map(),
): Promise<Set<AiFlagKey>> {
  const enabled = new Set<AiFlagKey>();
  for (const row of rows) {
    if (!isAiFlagKey(row.key) || row.enabled !== true) continue;
    const rollout = typeof row.rollout_percentage === "number"
      ? Math.min(Math.max(Math.trunc(row.rollout_percentage), 0), 100)
      : 100;
    if (rollout <= 0 || !userId?.trim()) continue;
    if (rollout >= 100 || await rolloutBucket(userId, row.key) < rollout) enabled.add(row.key);
  }
  for (const [key, value] of overrides) {
    if (value) enabled.add(key);
    else enabled.delete(key);
  }
  return enabled;
}

/** Stable label stored in `ai_request_metrics.flag_set` (`none` = baseline B0). */
export function flagSetLabel(flags: ReadonlySet<string>): string {
  const keys = [...flags].filter(isAiFlagKey).sort();
  return keys.length === 0 ? "none" : keys.join(",");
}

/** Quota is refunded for provider-side failures (5xx and upstream 429). */
export function shouldRefundQuota(status: number, code: string): boolean {
  return status >= 500 || code === "MODEL_RATE_LIMITED";
}


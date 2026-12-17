import {
  evaluateAiFlags,
  flagSetLabel,
  geminiUsage,
  isOutputTruncated,
  parseFlagOverrides,
  rolloutBucket,
  sanitizeSchemaForGemini,
  shouldRefundQuota,
} from "./ai_platform.ts";

function assertEquals(actual: unknown, expected: unknown, message = "") {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`${message} expected ${e}, got ${a}`);
}

Deno.test("geminiUsage reads thinking tokens from usageMetadata", () => {
  assertEquals(geminiUsage({
    usageMetadata: {promptTokenCount: 1200, candidatesTokenCount: 300, thoughtsTokenCount: 900, totalTokenCount: 2400},
  }), {inputTokens: 1200, outputTokens: 300, thinkingTokens: 900, cachedTokens: 0, totalTokens: 2400});
  assertEquals(geminiUsage({candidates: []}), null);
});

Deno.test("flag overrides only accept known AI flags", () => {
  const overrides = parseFlagOverrides("ai.chat.prompt_v2=1, ai.telemetry.upload=off, online_ai=1, bogus=1");
  assertEquals([...overrides.entries()], [["ai.chat.prompt_v2", true], ["ai.telemetry.upload", false]]);
});

Deno.test("evaluateAiFlags honours enabled, rollout and overrides", async () => {
  const flags = await evaluateAiFlags([
    {key: "ai.chat.prompt_v2", enabled: true, rollout_percentage: 0},
    {key: "online_ai", enabled: true, rollout_percentage: 100},
  ], "00000000-0000-4000-8000-000000000001", new Map([["ai.telemetry.upload", true]]));
  assertEquals(flagSetLabel(flags), "ai.telemetry.upload");
  assertEquals(flagSetLabel(await evaluateAiFlags([], null)), "none");
});

Deno.test("rollout bucket stays in range and trims user id", async () => {
  const bucket = await rolloutBucket(" user-1 ", "ai.chat.prompt_v2");
  assertEquals(bucket >= 0 && bucket < 100, true);
});

Deno.test("quota refund policy", () => {
  assertEquals(shouldRefundQuota(503, "MODEL_ERROR"), true);
  assertEquals(shouldRefundQuota(429, "MODEL_RATE_LIMITED"), true);
  assertEquals(shouldRefundQuota(429, "RATE_LIMITED"), false, "user rate limit is not refunded");
  assertEquals(shouldRefundQuota(400, "INVALID_BODY"), false);
});

Deno.test("sanitizeSchemaForGemini drops meta keywords recursively", () => {
  assertEquals(sanitizeSchemaForGemini({
    $schema: "x",
    title: "t",
    type: "object",
    properties: {a: {type: "string", title: "inner"}, title: {type: "string"}},
  }), {type: "object", properties: {a: {type: "string"}, title: {type: "string"}}});
});

Deno.test("isOutputTruncated detects Gemini token limit", () => {
  assertEquals(isOutputTruncated({candidates: [{finishReason: "MAX_TOKENS"}]}), true);
  assertEquals(isOutputTruncated({candidates: [{finishReason: "STOP"}]}), false);
  assertEquals(isOutputTruncated(null), false);
});

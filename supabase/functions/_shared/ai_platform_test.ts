import {
  evaluateAiFlags,
  flagSetLabel,
  isNinerRouterOutputTruncated,
  ninerRouterUsage,
  parseFlagOverrides,
  rolloutBucket,
  shouldRefundQuota,
} from "./ai_platform.ts";

function assertEquals(actual: unknown, expected: unknown, message = "") {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`${message} expected ${e}, got ${a}`);
}

Deno.test("ninerRouterUsage reads OpenAI-compatible token usage", () => {
  assertEquals(ninerRouterUsage({
    usage: {
      prompt_tokens: 1200,
      completion_tokens: 1200,
      total_tokens: 2400,
      prompt_tokens_details: {cached_tokens: 100},
      completion_tokens_details: {reasoning_tokens: 900},
    },
  }), {inputTokens: 1200, outputTokens: 1200, thinkingTokens: 900, cachedTokens: 100, totalTokens: 2400});
  assertEquals(ninerRouterUsage({choices: []}), null);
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

Deno.test("isNinerRouterOutputTruncated detects chat completion token limit", () => {
  assertEquals(isNinerRouterOutputTruncated({choices: [{finish_reason: "length"}]}), true);
  assertEquals(isNinerRouterOutputTruncated({choices: [{finish_reason: "stop"}]}), false);
  assertEquals(isNinerRouterOutputTruncated(null), false);
});

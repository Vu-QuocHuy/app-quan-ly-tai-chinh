/// Debug-only headers for `ai-api` (honoured by the server only when
/// `AI_ALLOW_DEBUG_HEADERS=true`): per-request flag overrides. Always empty
/// for release builds ([debug] is `false`).
///
/// [flagsHeader] is `AiFlagOverrides.instance.headerValue` (all 4 flags as
/// `key=1|0`), or `null` when the server flags apply.
Map<String, String> aiDebugHeaders({
  required String? flagsHeader,
  required bool debug,
}) {
  if (!debug) return const {};
  return {
    'x-finmi-flags': ?flagsHeader,
  };
}

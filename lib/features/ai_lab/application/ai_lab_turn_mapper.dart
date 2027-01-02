import '../../../core/monitoring/ai_lab_store.dart';
import '../../../core/monitoring/ai_telemetry.dart';

/// Builds the badge data of one chat turn from its `chat_turn` telemetry event
/// and the route used by the client.
AiLabTurn aiLabTurnFrom({
  required String messageId,
  required AiTelemetryEvent event,
  int? tokens,
  bool confirmation = false,
}) {
  final AiLabRoute route;
  if (event.route == 'fallback') {
    route = AiLabRoute.fallback;
  } else if (event.route == 'local') {
    route = AiLabRoute.local;
  } else {
    route = AiLabRoute.cloud;
  }
  return AiLabTurn(
    messageId: messageId,
    route: route,
    llmCalls: event.llmCalls,
    durationMs: event.durationMs ?? 0,
    tokens: tokens,
    confirmation: confirmation,
  );
}

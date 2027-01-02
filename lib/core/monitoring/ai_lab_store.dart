import 'dart:async';

import 'package:flutter/foundation.dart';

import 'ai_lab_cost.dart';

/// One `ai-api` call as seen by the AI Lab overlay (debug builds only).
///
/// Built from the optional `_meta` object that the server returns when
/// `AI_EXPOSE_USAGE_META=true`. Every field can be missing: the overlay must
/// show "—" instead of failing.
@immutable
final class AiLabCall {
  const AiLabCall({
    required this.action,
    required this.durationMs,
    this.llmCalls = 0,
    this.inputTokens,
    this.outputTokens,
    this.thinkingTokens,
    this.cachedTokens,
    this.truncatedCalls = 0,
    this.provider,
    this.model,
    this.serverFlagSet,
  });

  /// Tolerant parser for `_meta`: wrong types are ignored, never thrown.
  factory AiLabCall.fromMeta(
    Object? meta, {
    required String action,
    required int durationMs,
  }) {
    final map = meta is Map ? meta : const <Object?, Object?>{};
    int? asInt(String key) {
      final value = map[key];
      return value is int ? value : (value is num ? value.toInt() : null);
    }

    String? asString(String key) {
      final value = map[key];
      return value is String && value.isNotEmpty ? value : null;
    }

    return AiLabCall(
      action: action,
      durationMs: durationMs,
      llmCalls: asInt('llmCalls') ?? 0,
      inputTokens: asInt('inputTokens'),
      outputTokens: asInt('outputTokens'),
      thinkingTokens: asInt('thinkingTokens'),
      cachedTokens: asInt('cachedTokens'),
      truncatedCalls: asInt('truncatedCalls') ?? 0,
      provider: asString('provider'),
      model: asString('model'),
      serverFlagSet: asString('flagSet'),
    );
  }

  final String action;
  final int durationMs;
  final int llmCalls;
  final int? inputTokens;
  final int? outputTokens;
  final int? thinkingTokens;

  /// Prompt tokens served from the provider prefix cache (part of input).
  final int? cachedTokens;

  /// Provider calls that stopped at the output token limit.
  final int truncatedCalls;
  final String? provider;
  final String? model;

  /// `flag_set` label evaluated by the server for this request.
  final String? serverFlagSet;

  /// Sum of the token parts that are present, or `null` when none is known.
  int? get totalTokens {
    final parts = [inputTokens, outputTokens, thinkingTokens];
    if (parts.every((part) => part == null)) return null;
    return parts.fold<int>(0, (sum, part) => sum + (part ?? 0));
  }
}

enum AiLabRoute { local, cloud, fallback }

/// Outcome of one chat turn, shown as a badge under the assistant bubble.
@immutable
final class AiLabTurn {
  const AiLabTurn({
    required this.messageId,
    required this.route,
    required this.llmCalls,
    required this.durationMs,
    this.tokens,
    this.confirmation = false,
  });

  final String messageId;
  final AiLabRoute route;
  final int llmCalls;
  final int durationMs;

  /// Tokens of the turn's chat calls; `null` when the server reported none.
  final int? tokens;

  /// The user tapped Save or Cancel instead of asking something.
  final bool confirmation;
}

@immutable
final class AiLabTotals {
  const AiLabTotals({
    this.llmCalls = 0,
    this.tokens = 0,
    this.savedLlmCalls = 0,
    this.costUsd = 0,
    this.savedUsd = 0,
  });

  final int llmCalls;
  final int tokens;

  /// LLM calls avoided versus the B0 chat flow (3 calls per lookup question).
  final int savedLlmCalls;

  /// Money spent so far (0 until a cost model with prices is set).
  final double costUsd;

  /// Money not spent versus B0 (chat calls avoided); never negative.
  final double savedUsd;

  AiLabTotals copyWith({
    int? llmCalls,
    int? tokens,
    int? savedLlmCalls,
    double? costUsd,
    double? savedUsd,
  }) => AiLabTotals(
    llmCalls: llmCalls ?? this.llmCalls,
    tokens: tokens ?? this.tokens,
    savedLlmCalls: savedLlmCalls ?? this.savedLlmCalls,
    costUsd: costUsd ?? this.costUsd,
    savedUsd: savedUsd ?? this.savedUsd,
  );
}

/// State behind the AI Lab overlay. Only fed in debug builds.
class AiLabStore extends ChangeNotifier {
  AiLabStore({this.capacity = 200});

  static final instance = AiLabStore();

  /// B0 makes 3 `ai-api` calls for a lookup question (spec §5.2, scene 1).
  static const baselineChatLlmCalls = 3;

  /// Sizes of the `turns` / `calls` lists of the realtime metrics event.
  static const recentTurnsLimit = 20;
  static const recentCallsLimit = 30;

  final int capacity;
  final StreamController<AiLabCall> _callStream =
      StreamController<AiLabCall>.broadcast(sync: true);
  final Map<String, AiLabTurn> _turns = {};
  final List<AiLabCall> _calls = [];
  AiLabTotals _totals = const AiLabTotals();
  String? _lastServerFlagSet;

  /// Actions sent while answering one chat turn.
  static const _chatActions = {
    'chat',
    'assistant_command',
    'draft_transaction',
  };
  int? _turnTokens;

  /// Tokens of the chat calls made since the last turn ended, and starts
  /// counting the next turn.
  int? takeTurnTokens() {
    final tokens = _turnTokens;
    _turnTokens = null;
    return tokens;
  }

  AiLabTotals get totals => _totals;

  /// Latest chat turns (at most [recentTurnsLimit]), oldest first.
  List<AiLabTurn> get recentTurns {
    final all = _turns.values;
    final skip = all.length > recentTurnsLimit
        ? all.length - recentTurnsLimit
        : 0;
    return List.unmodifiable(all.skip(skip));
  }

  /// Every recorded `ai-api` call as it happens (the benchmark driver sums
  /// the tokens of one question from it).
  Stream<AiLabCall> get calls => _callStream.stream;

  /// Latest `ai-api` calls (at most [recentCallsLimit]), oldest first.
  List<AiLabCall> get recentCalls => List.unmodifiable(_calls);

  /// Prices and B0 baselines; `null` until `assets/ai_lab/pricing.json` is
  /// loaded. Survives [reset].
  AiLabCostModel? costModel;

  /// Money line for the counters, or `null` without prices and a VND rate.
  AiLabCostSummary? get costSummary {
    final model = costModel;
    return model == null
        ? null
        : AiLabCostSummary.fromTotals(_totals, model.pricing);
  }

  /// Latest `flag_set` label reported by the server, or `null` if unknown.
  String? get lastServerFlagSet => _lastServerFlagSet;

  void recordCall(AiLabCall call) {
    _callStream.add(call);
    _calls.add(call);
    if (_calls.length > recentCallsLimit) {
      _calls.removeRange(0, _calls.length - recentCallsLimit);
    }
    final serverFlagSet = call.serverFlagSet;
    if (serverFlagSet != null) _lastServerFlagSet = serverFlagSet;
    final tokens = call.totalTokens;
    if (tokens != null && _chatActions.contains(call.action)) {
      _turnTokens = (_turnTokens ?? 0) + tokens;
    }
    final cost = costModel?.costUsd(call);
    _totals = _totals.copyWith(
      llmCalls: _totals.llmCalls + call.llmCalls,
      tokens: _totals.tokens + (call.totalTokens ?? 0),
      costUsd: _totals.costUsd + (cost ?? 0),
    );
    notifyListeners();
  }

  void recordTurn(AiLabTurn turn) {
    _turns.remove(turn.messageId);
    _turns[turn.messageId] = turn;
    while (_turns.length > capacity) {
      _turns.remove(_turns.keys.first);
    }
    final saved = baselineChatLlmCalls - turn.llmCalls;
    final savedCalls = saved > 0 ? saved : 0;
    _totals = _totals.copyWith(
      savedLlmCalls: _totals.savedLlmCalls + savedCalls,
      savedUsd: _totals.savedUsd + savedCalls * (costModel?.chatCallUsd ?? 0),
    );
    notifyListeners();
  }

  AiLabTurn? turnFor(String messageId) => _turns[messageId];

  void reset() {
    _turns.clear();
    _calls.clear();
    _totals = const AiLabTotals();
    _turnTokens = null;
    _lastServerFlagSet = null;
    notifyListeners();
  }
}

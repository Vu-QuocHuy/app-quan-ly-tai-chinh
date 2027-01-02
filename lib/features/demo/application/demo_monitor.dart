import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/ai_flag_profile.dart';
import '../../../core/monitoring/ai_lab_store.dart';
import '../../../core/providers/app_providers.dart';
import '../../ai_lab/bench/device_bench_channel.dart';
import '../../chat/data/local_onnx_speech_service.dart';
import '../../ingestion/data/local_onnx_ocr_service.dart';
import '../../ingestion/domain/local_receipt_rule_parser.dart';
import '../domain/demo_variant.dart';

typedef DemoSender = Future<bool> Function(Map<String, Object?> report);

/// Sends what the normal app does (receipts read, speech recognized, chat
/// turns) and its memory use to the page of `tool/demo/monitor/monitor.py` on
/// the laptop. The phone reaches it over the USB cable (`adb reverse`). Without
/// the cable the app works as usual and the results wait for the next contact.
class DemoMonitor {
  DemoMonitor({
    required this.variant,
    required this.flags,
    DeviceBenchBackend backend = const MethodChannelDeviceBench(),
    DemoSender? send,
    AiLabStore? store,
  }) : _backend = backend,
       _send = send ?? _post,
       _store = store ?? AiLabStore.instance;

  /// Only the two phone apps report; `null` everywhere else.
  static final DemoMonitor? instance = switch (DemoVariant.current) {
    final variant? when !kIsWeb => DemoMonitor(
      variant: variant,
      flags: AiFlagProfile.active.kind,
    ),
    _ => null,
  };

  static const _port = 8765;
  static const _maxWaiting = 50;

  final DemoVariant variant;
  final AiFlagProfileKind flags;
  final DeviceBenchBackend _backend;
  final DemoSender _send;
  final AiLabStore _store;

  /// Lets the page tell app runs apart and drop repeated events.
  final String _run = '${DateTime.now().microsecondsSinceEpoch}';
  final List<Map<String, Object?>> _waiting = [];
  final Set<String> _used = {};
  final Set<String> _turns = {};
  Map<Object?, Object?>? _models;
  Timer? _timer;
  bool _sending = false;
  int _next = 0;

  void start() {
    _store.addListener(_onStore);
    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      // In the background the other app is the one being shown.
      final state = WidgetsBinding.instance.lifecycleState;
      if (state == null ||
          state == AppLifecycleState.resumed ||
          state == AppLifecycleState.inactive) {
        unawaited(report());
      }
    });
  }

  void dispose() {
    _timer?.cancel();
    _store.removeListener(_onStore);
  }

  /// Runs [call] of the real app and records its time and peak memory.
  /// Measuring never changes the result or the error of [call].
  Future<T> measure<T>(
    String part,
    Future<T> Function() call,
    Map<String, Object?>? Function(T result) describe,
  ) async {
    final peakReset = await _quiet(_backend.resetPeak) ?? false;
    final clock = Stopwatch()..start();
    final result = await call();
    clock.stop();
    final memory = await _quiet(_backend.sample);
    try {
      final details = describe(result);
      if (details != null) {
        _add(part, {
          'wallMs': clock.elapsedMilliseconds,
          'peakRamKb': peakReset ? memory?.peakRssKb : null,
          ...details,
        });
      }
    } on Object {
      // A result the page cannot show must not break the app.
    }
    return result;
  }

  void _onStore() {
    for (final turn in _store.recentTurns) {
      if (!_turns.add(turn.messageId)) continue;
      // A tap on Save or Cancel never needs AI, so it is not a result.
      if (turn.confirmation) continue;
      _add('chat', {
        'wallMs': turn.durationMs,
        'calls': turn.llmCalls,
        'tokens': turn.tokens,
        'route': turn.route.name,
      });
    }
  }

  void _add(String part, Map<String, Object?> details) {
    _waiting.add({
      'id': '$_run-${_next++}',
      'part': part,
      // The first receipt or sentence also loads the models.
      'first': _used.add(part) && part != 'chat',
      // What ran earlier in this app run stays in memory.
      'usedBefore': [..._used.where((other) => other != part)],
      ...details,
    });
    if (_waiting.length > _maxWaiting) _waiting.removeAt(0);
    unawaited(report());
  }

  @visibleForTesting
  Future<void> report() async {
    if (_sending) return;
    _sending = true;
    try {
      _models ??= await _quiet(_backend.modelInfo);
      final memory = await _quiet(_backend.sample);
      final events = [..._waiting];
      final sent = await _send({
        'variant': variant.name,
        'run': _run,
        'problem': demoBuildProblem(
          variant,
          flags: flags,
          nativeVariant: _models?['variant'] as String?,
        ),
        'models': _models,
        'ramKb': memory?.rssKb,
        'batteryTempC': memory?.batteryTempC,
        'events': events,
      });
      if (sent) _waiting.removeWhere(events.contains);
    } on Object {
      // The laptop is optional.
    } finally {
      _sending = false;
    }
  }

  static Future<T?> _quiet<T>(Future<T> Function() call) async {
    try {
      return await call();
    } on Object {
      return null;
    }
  }

  static final _client = HttpClient()
    ..connectionTimeout = const Duration(seconds: 2);

  static Future<bool> _post(Map<String, Object?> report) async {
    Future<bool> send() async {
      final request = await _client.post('127.0.0.1', _port, '/report');
      request.headers.contentType = ContentType.json;
      final body = utf8.encode(jsonEncode(report));
      request.contentLength = body.length;
      request.add(body);
      final response = await request.close();
      await response.drain<void>();
      return response.statusCode == HttpStatus.ok;
    }

    return send().timeout(const Duration(seconds: 4));
  }
}

class MonitoredSpeechService extends LocalOnnxSpeechService {
  const MonitoredSpeechService(this.monitor, {super.channel});

  final DemoMonitor monitor;

  @override
  Future<LocalSpeechResponse?> transcribeWav(
    Uint8List wavBytes, {
    String locale = 'vi-VN',
  }) => monitor.measure(
    'voice',
    () => super.transcribeWav(wavBytes, locale: locale),
    (result) => result == null
        ? null
        : {'text': result.text.trim(), 'audioMs': result.audioMs},
  );
}

class MonitoredOcrService extends LocalOnnxOcrService {
  const MonitoredOcrService(this.monitor, {super.channel});

  final DemoMonitor monitor;

  @override
  Future<LocalOcrResponse?> recognizeReceipt(
    Uint8List imageBytes, {
    Future<void>? cancelSignal,
  }) => monitor.measure(
    'ocr',
    () => super.recognizeReceipt(imageBytes, cancelSignal: cancelSignal),
    (result) {
      if (result == null) return null;
      final fields = LocalReceiptRuleParser().extractFields(result);
      return {
        'total': fields.totalMinor,
        'seller': fields.sellerName,
        'lines': result.lines.length,
      };
    },
  );
}

/// The real app with the two on-device services measured.
List<Override> demoMonitorOverrides(DemoMonitor monitor) => [
  localOnnxSpeechServiceProvider.overrideWithValue(
    MonitoredSpeechService(monitor),
  ),
  localOnnxOcrServiceProvider.overrideWithValue(MonitoredOcrService(monitor)),
];

import 'dart:io';

import 'package:flutter/foundation.dart';

import '../../chat/domain/chat_routing_rules.dart';
import '../../demo/domain/demo_variant.dart';
import '../../ingestion/domain/local_receipt_rule_parser.dart';
import 'bench_files.dart';
import 'device_bench_channel.dart';

/// Progress of a running suite (`done` of `total` measured runs).
@immutable
class BenchProgress {
  const BenchProgress(this.suite, this.done, this.total, this.label);

  final String suite;
  final int done;
  final int total;
  final String label;
}

/// One OCR configuration: ONNX Runtime threads, recognizer file
/// (`null` = the recognizer bundled in the APK: INT8, or FP32 in the "Finmi
/// Trước" demo app) and how many text lines are recognized at once (`null` =
/// the app's setting: one line per thread, or `1` in "Trước tối ưu"; `1` = one
/// line after another on [threads] threads).
@immutable
class OcrBenchConfig {
  const OcrBenchConfig({
    required this.threads,
    this.recognizer,
    this.recWorkers,
  });

  final int threads;
  final File? recognizer;
  final int? recWorkers;

  /// Same rule as `ModelSet.kt`: the CSV must name what really ran.
  @visibleForTesting
  static bool beforeBuild = DemoVariant.current == DemoVariant.before;

  int get lineWorkers => recWorkers ?? (beforeBuild ? 1 : threads);

  String get recognizerName => recognizer == null
      ? '${beforeBuild ? 'viesvtr_fp32' : 'viesvtr_int8_static'} (APK)'
      : benchFileName(recognizer!);

  String get label =>
      '$recognizerName, $threads luồng, '
      '${lineWorkers > 1 ? '$lineWorkers dòng song song' : 'từng dòng'}';
}

const ocrBenchColumns = [
  'config',
  'threads',
  'recognizer',
  'rec_workers',
  'file',
  'pass',
  'cold_start',
  'wall_ms',
  'det_ms',
  'rec_ms',
  'kie_ms',
  'total_ms',
  'lines',
  'rotation',
  'image_w',
  'image_h',
  'has_kie',
  'total_minor',
  'total_confidence',
  'date',
  'seller',
  'address',
  'rss_kb',
  'peak_rss_kb',
  'native_heap_kb',
  'battery_temp_c',
  'thermal_status',
  'error',
];

const voiceBenchColumns = [
  'model',
  'threads',
  'file',
  'pass',
  'cold_start',
  'audio_ms',
  'vad_ms',
  'encode_ms',
  'decode_ms',
  'total_ms',
  'wall_ms',
  'rtf',
  'hypothesis',
  'reference',
  'route_hypothesis',
  'route_reference',
  'expected_route',
  'rss_kb',
  'peak_rss_kb',
  'battery_temp_c',
  'thermal_status',
  'error',
];

const thermalBenchColumns = [
  'pass',
  'elapsed_s',
  'wall_ms',
  'total_ms',
  'battery_temp_c',
  'thermal_status',
  'rss_kb',
  'error',
];

/// Route a chat question would take in the optimised app (B1): `local`,
/// `cloud` (read-only, straight to chat) or `command` (assistant_command).
String benchChatRoute(String text) {
  if (text.trim().isEmpty) return '';
  if (ChatRoutingRules.localIntent(text) != null) return 'local';
  return ChatRoutingRules.isReadOnlyQuestion(text) ? 'cloud' : 'command';
}

/// Runs the production OCR / speech engines over the benchmark files and
/// writes one CSV row per run into a [BenchSession].
class DeviceBenchRunner {
  DeviceBenchRunner({
    required this.backend,
    required this.session,
    required this.dataset,
    LocalReceiptRuleParser? parser,
    this.warmupRuns = 3,
    this.cooldown = const Duration(seconds: 2),
  }) : _parser = parser ?? LocalReceiptRuleParser();

  final DeviceBenchBackend backend;
  final BenchSession session;
  final BenchDataset dataset;
  final LocalReceiptRuleParser _parser;

  /// Untimed runs before each configuration (JIT, caches, CPU governor).
  final int warmupRuns;

  /// Pause between configurations so the device cools a little.
  final Duration cooldown;

  bool _cancelled = false;

  void cancel() => _cancelled = true;

  /// Every image once per configuration (after [warmupRuns] untimed runs).
  /// Also writes `ocr_dumps.jsonl` for `tool/eval_fields_test.dart`.
  Stream<BenchProgress> runOcr(List<OcrBenchConfig> configs) async* {
    final images = dataset.ocrImages;
    if (images.isEmpty || configs.isEmpty) return;
    for (final labels in dataset.ocrLabelFiles) {
      await session.copyIn(labels);
    }
    final total = images.length * configs.length;
    var done = 0;
    for (final config in configs) {
      if (_cancelled) return;
      await backend.release();
      await Future<void>.delayed(cooldown);
      await backend.resetPeak();
      final recognizer = config.recognizer?.path;
      for (var i = 0; i < warmupRuns && !_cancelled; i++) {
        yield BenchProgress('ocr', done, total, 'Khởi động: ${config.label}');
        await _tryOcr(images[i % images.length].path, config, recognizer);
      }
      for (final image in images) {
        if (_cancelled) return;
        yield BenchProgress(
          'ocr',
          done,
          total,
          '${config.label}: ${benchFileName(image)}',
        );
        await _measureOcr(
          image,
          config,
          recognizer,
          pass: 1,
          dump: configs.first == config,
        );
        done++;
      }
    }
    await backend.release();
    yield BenchProgress('ocr', done, total, 'Xong');
  }

  Future<OcrBenchRun?> _tryOcr(
    String path,
    OcrBenchConfig config,
    String? recognizer,
  ) async {
    try {
      return await backend.ocr(
        path,
        threads: config.threads,
        recModel: recognizer,
        recWorkers: config.recWorkers,
      );
    } on Object {
      return null;
    }
  }

  Future<void> _measureOcr(
    File image,
    OcrBenchConfig config,
    String? recognizer, {
    required int pass,
    required bool dump,
  }) async {
    final name = benchFileName(image);
    OcrBenchRun? run;
    Object? error;
    try {
      run = await backend.ocr(
        image.path,
        threads: config.threads,
        recModel: recognizer,
        recWorkers: config.recWorkers,
      );
    } on Object catch (caught) {
      error = caught;
    }
    final sample = await backend.sample();
    final ocr = run?.response;
    final fields = ocr == null ? null : _parser.extractFields(ocr);
    await session.appendRow('ocr.csv', ocrBenchColumns, [
      config.label,
      config.threads,
      config.recognizerName,
      config.lineWorkers,
      name,
      pass,
      run?.coldStart ?? '',
      run?.wallMs ?? '',
      ocr?.detMs ?? '',
      ocr?.recMs ?? '',
      ocr?.kieMs ?? '',
      ocr?.totalMs ?? '',
      ocr?.lines.length ?? '',
      ocr?.rotation ?? '',
      ocr?.imageWidth ?? '',
      ocr?.imageHeight ?? '',
      ocr?.hasKieProbs ?? '',
      fields?.totalMinor ?? '',
      fields?.totalConfidence.name ?? '',
      _isoDate(fields?.issuedAt),
      fields?.sellerName ?? '',
      fields?.sellerAddress ?? '',
      sample.rssKb,
      sample.peakRssKb,
      sample.nativeHeapKb,
      sample.batteryTempC,
      sample.thermalStatus,
      error == null ? '' : _errorText(error),
    ]);
    if (dump && ocr != null) {
      await session.appendJsonLine('ocr_dumps.jsonl', {
        'image_id': name,
        'config': config.label,
        'ocr': {
          'imageWidth': ocr.imageWidth,
          'imageHeight': ocr.imageHeight,
          'rotation': ocr.rotation,
          'detMs': ocr.detMs,
          'recMs': ocr.recMs,
          'kieMs': ocr.kieMs,
          'totalMs': ocr.totalMs,
          'modelName': ocr.modelName,
          'lines': [
            for (final line in ocr.lines)
              {
                'text': line.text,
                'confidence': line.confidence,
                'x1': line.x1,
                'y1': line.y1,
                'x2': line.x2,
                'y2': line.y2,
                'kieProbs': ?line.kieProbs,
              },
          ],
        },
      });
    }
  }

  /// [passes] back-to-back runs on one image (no pause) to see throttling.
  Stream<BenchProgress> runThermal(
    File image, {
    int passes = 20,
    int threads = 4,
  }) async* {
    await backend.release();
    final started = DateTime.now();
    for (var pass = 1; pass <= passes; pass++) {
      if (_cancelled) return;
      yield BenchProgress('thermal', pass - 1, passes, 'Lượt $pass/$passes');
      OcrBenchRun? run;
      Object? error;
      try {
        run = await backend.ocr(image.path, threads: threads);
      } on Object catch (caught) {
        error = caught;
      }
      final sample = await backend.sample();
      await session.appendRow('thermal.csv', thermalBenchColumns, [
        pass,
        (DateTime.now().difference(started).inMilliseconds / 1000)
            .toStringAsFixed(1),
        run?.wallMs ?? '',
        run?.response.totalMs ?? '',
        sample.batteryTempC,
        sample.thermalStatus,
        sample.rssKb,
        error == null ? '' : _errorText(error),
      ]);
    }
    await backend.release();
    yield BenchProgress('thermal', passes, passes, 'Xong');
  }

  /// Every clip once per thread count. With `voice/transcripts.csv` the
  /// reference text and the router decision on both texts are recorded too.
  Stream<BenchProgress> runVoice(List<int> threadCounts) async* {
    final clips = dataset.voiceClips;
    if (clips.isEmpty || threadCounts.isEmpty) return;
    final transcripts = await dataset.readTranscripts();
    if (dataset.voiceTranscripts != null) {
      await session.copyIn(dataset.voiceTranscripts!);
    }
    final total = clips.length * threadCounts.length;
    var done = 0;
    for (final threads in threadCounts) {
      if (_cancelled) return;
      await backend.release();
      await Future<void>.delayed(cooldown);
      await backend.resetPeak();
      for (var i = 0; i < warmupRuns && !_cancelled; i++) {
        yield BenchProgress(
          'voice',
          done,
          total,
          'Khởi động FP32: $threads luồng',
        );
        try {
          await backend.stt(clips[i % clips.length].path, threads: threads);
        } on Object {
          // A failing warm-up shows up again in the measured run.
        }
      }
      for (final clip in clips) {
        if (_cancelled) return;
        final name = benchFileName(clip);
        yield BenchProgress(
          'voice',
          done,
          total,
          'FP32, $threads luồng: $name',
        );
        SttBenchRun? run;
        Object? error;
        try {
          run = await backend.stt(clip.path, threads: threads);
        } on Object catch (caught) {
          error = caught;
        }
        final sample = await backend.sample();
        final response = run?.response;
        final reference = transcripts[name]?['text'] ?? '';
        final audioMs = response?.audioMs ?? 0;
        await session.appendRow('voice.csv', voiceBenchColumns, [
          response?.modelName ?? '',
          threads,
          name,
          1,
          run?.coldStart ?? '',
          response?.audioMs ?? '',
          response?.vadMs ?? '',
          response?.encodeMs ?? '',
          response?.decodeMs ?? '',
          response?.totalMs ?? '',
          run?.wallMs ?? '',
          response == null || audioMs <= 0
              ? ''
              : (response.totalMs / audioMs).toStringAsFixed(4),
          response?.text ?? '',
          reference,
          response == null ? '' : benchChatRoute(response.text),
          benchChatRoute(reference),
          transcripts[name]?['expected_route'] ?? '',
          sample.rssKb,
          sample.peakRssKb,
          sample.batteryTempC,
          sample.thermalStatus,
          error == null ? '' : _errorText(error),
        ]);
        done++;
      }
    }
    await backend.release();
    yield BenchProgress('voice', done, total, 'Xong');
  }

  static String _isoDate(DateTime? date) {
    if (date == null) return '';
    String two(int value) => value.toString().padLeft(2, '0');
    return '${date.year.toString().padLeft(4, '0')}-${two(date.month)}-${two(date.day)}';
  }

  static String _errorText(Object error) {
    final text = '$error';
    return text.length <= 200 ? text : text.substring(0, 200);
  }
}

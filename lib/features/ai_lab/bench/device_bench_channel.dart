import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../../chat/data/local_onnx_speech_service.dart';
import '../../ingestion/data/local_onnx_ocr_service.dart';

/// Memory and temperature of the device at one moment.
@immutable
class DeviceSample {
  const DeviceSample({
    this.rssKb,
    this.peakRssKb,
    this.nativeHeapKb,
    this.batteryTempC,
    this.batteryPct,
    this.thermalStatus,
  });

  factory DeviceSample.fromMap(Map<Object?, Object?> map) => DeviceSample(
    rssKb: _int(map['rssKb']),
    peakRssKb: _int(map['peakRssKb']),
    nativeHeapKb: _int(map['nativeHeapKb']),
    batteryTempC: (map['batteryTempC'] as num?)?.toDouble(),
    batteryPct: _int(map['batteryPct']),
    thermalStatus: _int(map['thermalStatus']),
  );

  /// Resident memory of the app process (VmRSS).
  final int? rssKb;

  /// Peak resident memory since the last reset (VmHWM).
  final int? peakRssKb;
  final int? nativeHeapKb;
  final double? batteryTempC;
  final int? batteryPct;

  /// `PowerManager.currentThermalStatus` (0 none … 6 shutdown), API 29+.
  final int? thermalStatus;
}

/// One OCR run of the device benchmark.
@immutable
class OcrBenchRun {
  const OcrBenchRun({
    required this.response,
    required this.wallMs,
    required this.coldStart,
  });

  final LocalOcrResponse response;

  /// Time of the whole native call (decode + det + rec + KIE).
  final int wallMs;

  /// The engine was created for this call (includes loading the models).
  final bool coldStart;
}

/// One speech-to-text run of the device benchmark.
@immutable
class SttBenchRun {
  const SttBenchRun({
    required this.response,
    required this.wallMs,
    required this.coldStart,
  });

  final LocalSpeechResponse response;
  final int wallMs;
  final bool coldStart;
}

/// The native side of the device benchmark (debug/profile AI Lab builds).
abstract interface class DeviceBenchBackend {
  /// Absolute path of `<external files>/bench`, or `null` without storage.
  Future<String?> benchDir();

  Future<Map<String, Object?>> deviceInfo();

  /// Demo variant and recognizer files (names, sizes) of this APK.
  Future<Map<Object?, Object?>> modelInfo();

  Future<DeviceSample> sample();

  /// Resets the peak-RSS counter; `false` when the kernel refused.
  Future<bool> resetPeak();

  Future<OcrBenchRun> ocr(
    String path, {
    required int threads,
    String? recModel,
    int? recWorkers,
  });

  Future<SttBenchRun> stt(String path, {required int threads});

  /// Closes the cached engines (frees their memory).
  Future<void> release();
}

class MethodChannelDeviceBench implements DeviceBenchBackend {
  const MethodChannelDeviceBench({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('hoadoninsight/device_bench');

  final MethodChannel _channel;

  @override
  Future<String?> benchDir() => _channel.invokeMethod<String>('benchDir');

  @override
  Future<Map<String, Object?>> deviceInfo() async {
    final raw = await _channel.invokeMethod<Map<Object?, Object?>>(
      'deviceInfo',
    );
    return {
      for (final entry in (raw ?? const {}).entries)
        '${entry.key}': entry.value,
    };
  }

  @override
  Future<Map<Object?, Object?>> modelInfo() async =>
      await _channel.invokeMethod<Map<Object?, Object?>>('modelInfo') ??
      const {};

  @override
  Future<DeviceSample> sample() async {
    final raw = await _channel.invokeMethod<Map<Object?, Object?>>('sample');
    return DeviceSample.fromMap(raw ?? const {});
  }

  @override
  Future<bool> resetPeak() async =>
      await _channel.invokeMethod<bool>('resetPeak') ?? false;

  @override
  Future<OcrBenchRun> ocr(
    String path, {
    required int threads,
    String? recModel,
    int? recWorkers,
  }) async {
    final raw = await _channel.invokeMethod<Map<Object?, Object?>>('ocr', {
      'path': path,
      'threads': threads,
      'recModel': ?recModel,
      'recWorkers': ?recWorkers,
    });
    final map = raw ?? const <Object?, Object?>{};
    return OcrBenchRun(
      response: LocalOcrResponse.fromMap(map),
      wallMs: _int(map['wallMs']) ?? 0,
      coldStart: map['coldStart'] == true,
    );
  }

  @override
  Future<SttBenchRun> stt(String path, {required int threads}) async {
    final raw = await _channel.invokeMethod<Map<Object?, Object?>>('stt', {
      'path': path,
      'threads': threads,
    });
    final map = raw ?? const <Object?, Object?>{};
    return SttBenchRun(
      response: LocalSpeechResponse.fromMap(map),
      wallMs: _int(map['wallMs']) ?? 0,
      coldStart: map['coldStart'] == true,
    );
  }

  @override
  Future<void> release() => _channel.invokeMethod<void>('release');
}

int? _int(Object? value) => value is num ? value.toInt() : null;

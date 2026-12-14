import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../../../core/errors/app_exception.dart';

@immutable
class LocalOcrBoxLine {
  const LocalOcrBoxLine({
    required this.text,
    required this.confidence,
    required this.x1,
    required this.y1,
    required this.x2,
    required this.y2,
    this.kieProbs,
  });

  final String text;
  final double confidence;
  final double x1;
  final double y1;
  final double x2;
  final double y2;

  /// Optional 6-class softmax probabilities from on-device Layout-mMiniLM KIE:
  /// `[OTHER, SELLER, ADDRESS, TIMESTAMP, TOTAL_KEY, TOTAL_VAL]`.
  final List<double>? kieProbs;

  double get xc => (x1 + x2) / 2.0;
  double get yc => (y1 + y2) / 2.0;
  double get width => (x2 - x1).abs();
  double get height => (y2 - y1).abs();

  factory LocalOcrBoxLine.fromMap(Map<Object?, Object?> map) {
    final rawProbs = map['kieProbs'] as List<Object?>?;
    final parsedProbs = rawProbs != null && rawProbs.length == 6
        ? rawProbs
              .map((e) => (e as num?)?.toDouble() ?? 0.0)
              .toList(growable: false)
        : null;
    return LocalOcrBoxLine(
      text: (map['text'] as String? ?? '').trim(),
      confidence: (map['confidence'] as num?)?.toDouble() ?? 0.0,
      x1: (map['x1'] as num?)?.toDouble() ?? 0.0,
      y1: (map['y1'] as num?)?.toDouble() ?? 0.0,
      x2: (map['x2'] as num?)?.toDouble() ?? 0.0,
      y2: (map['y2'] as num?)?.toDouble() ?? 0.0,
      kieProbs: parsedProbs,
    );
  }
}

@immutable
class LocalOcrResponse {
  const LocalOcrResponse({
    required this.imageWidth,
    required this.imageHeight,
    this.rotation = 0,
    required this.detMs,
    required this.recMs,
    this.kieMs = 0,
    required this.totalMs,
    required this.modelName,
    required this.lines,
  });

  final int imageWidth;
  final int imageHeight;
  final int rotation;
  final int detMs;
  final int recMs;
  final int kieMs;
  final int totalMs;
  final String modelName;
  final List<LocalOcrBoxLine> lines;

  bool get hasKieProbs =>
      lines.any((l) => l.kieProbs != null && l.kieProbs!.length == 6);

  factory LocalOcrResponse.fromMap(Map<Object?, Object?> map) {
    final rawLines = map['lines'] as List<Object?>? ?? const [];
    return LocalOcrResponse(
      imageWidth: (map['imageWidth'] as num?)?.toInt() ?? 0,
      imageHeight: (map['imageHeight'] as num?)?.toInt() ?? 0,
      rotation: (map['rotation'] as num?)?.toInt() ?? 0,
      detMs: (map['detMs'] as num?)?.toInt() ?? 0,
      recMs: (map['recMs'] as num?)?.toInt() ?? 0,
      kieMs: (map['kieMs'] as num?)?.toInt() ?? 0,
      totalMs: (map['totalMs'] as num?)?.toInt() ?? 0,
      modelName:
          map['modelName'] as String? ?? 'ppocrv6_tiny_det+viesvtr_int8_static',
      lines: rawLines
          .whereType<Map<Object?, Object?>>()
          .map(LocalOcrBoxLine.fromMap)
          .where((l) => l.text.isNotEmpty)
          .toList(growable: false),
    );
  }
}

/// Bridge to the Android native ONNX Runtime receipt OCR + KIE engine
/// (`PP-OCRv6_tiny_det.onnx` + `viesvtr_int8_static.onnx` + `layout_kie_int8.onnx`).
class LocalOnnxOcrService {
  const LocalOnnxOcrService({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('hoadoninsight/local_ocr');

  final MethodChannel _channel;

  bool get isSupported =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  /// Runs the native OCR. When [cancelSignal] completes first, the native
  /// engine is told to stop and [RequestCancelledException] is thrown at once,
  /// without waiting for the in-flight inference.
  Future<LocalOcrResponse?> recognizeReceipt(
    Uint8List imageBytes, {
    Future<void>? cancelSignal,
  }) async {
    if (!isSupported || imageBytes.isEmpty) return null;
    try {
      final call = _channel.invokeMethod<Object?>(
        'recognizeReceipt',
        <String, Object?>{'bytes': imageBytes},
      );
      Object? raw;
      if (cancelSignal == null) {
        raw = await call;
      } else {
        final cancelled = Object();
        raw = await Future.any<Object?>([
          call,
          cancelSignal.then((_) => cancelled),
        ]);
        if (identical(raw, cancelled)) {
          // The late native result or error is irrelevant now.
          call.ignore();
          unawaited(_cancelNative());
          throw const RequestCancelledException();
        }
      }
      if (raw is! Map<Object?, Object?>) return null;
      return LocalOcrResponse.fromMap(raw);
    } on MissingPluginException {
      return null;
    } on PlatformException catch (error) {
      if (error.code == 'cancelled') throw const RequestCancelledException();
      return null;
    }
  }

  Future<void> _cancelNative() async {
    try {
      await _channel.invokeMethod<void>('cancelRecognize');
    } on Object {
      // Best effort: the Dart side already stopped waiting.
    }
  }
}

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

@immutable
class LocalOcrBoxLine {
  const LocalOcrBoxLine({
    required this.text,
    required this.confidence,
    required this.x1,
    required this.y1,
    required this.x2,
    required this.y2,
  });

  final String text;
  final double confidence;
  final double x1;
  final double y1;
  final double x2;
  final double y2;

  double get xc => (x1 + x2) / 2.0;
  double get yc => (y1 + y2) / 2.0;
  double get width => (x2 - x1).abs();
  double get height => (y2 - y1).abs();

  factory LocalOcrBoxLine.fromMap(Map<Object?, Object?> map) {
    return LocalOcrBoxLine(
      text: (map['text'] as String? ?? '').trim(),
      confidence: (map['confidence'] as num?)?.toDouble() ?? 0.0,
      x1: (map['x1'] as num?)?.toDouble() ?? 0.0,
      y1: (map['y1'] as num?)?.toDouble() ?? 0.0,
      x2: (map['x2'] as num?)?.toDouble() ?? 0.0,
      y2: (map['y2'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

@immutable
class LocalOcrResponse {
  const LocalOcrResponse({
    required this.imageWidth,
    required this.imageHeight,
    required this.detMs,
    required this.recMs,
    required this.totalMs,
    required this.modelName,
    required this.lines,
  });

  final int imageWidth;
  final int imageHeight;
  final int detMs;
  final int recMs;
  final int totalMs;
  final String modelName;
  final List<LocalOcrBoxLine> lines;

  factory LocalOcrResponse.fromMap(Map<Object?, Object?> map) {
    final rawLines = map['lines'] as List<Object?>? ?? const [];
    return LocalOcrResponse(
      imageWidth: (map['imageWidth'] as num?)?.toInt() ?? 0,
      imageHeight: (map['imageHeight'] as num?)?.toInt() ?? 0,
      detMs: (map['detMs'] as num?)?.toInt() ?? 0,
      recMs: (map['recMs'] as num?)?.toInt() ?? 0,
      totalMs: (map['totalMs'] as num?)?.toInt() ?? 0,
      modelName: map['modelName'] as String? ?? 'ppocrv6_tiny_det+viesvtr_int8_static',
      lines: rawLines
          .whereType<Map<Object?, Object?>>()
          .map(LocalOcrBoxLine.fromMap)
          .where((l) => l.text.isNotEmpty)
          .toList(growable: false),
    );
  }
}

/// Bridge to the Android native ONNX Runtime receipt OCR engine
/// (`PP-OCRv6_tiny_det.onnx` + `viesvtr_int8_static.onnx`).
class LocalOnnxOcrService {
  const LocalOnnxOcrService({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('hoadoninsight/local_ocr');

  final MethodChannel _channel;

  bool get isSupported =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  Future<LocalOcrResponse?> recognizeReceipt(Uint8List imageBytes) async {
    if (!isSupported || imageBytes.isEmpty) return null;
    try {
      final raw = await _channel.invokeMethod<Object?>(
        'recognizeReceipt',
        <String, Object?>{'bytes': imageBytes},
      );
      if (raw is! Map<Object?, Object?>) return null;
      return LocalOcrResponse.fromMap(raw);
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }
}

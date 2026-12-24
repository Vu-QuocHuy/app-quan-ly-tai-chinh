import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

@immutable
class LocalSpeechResponse {
  const LocalSpeechResponse({
    required this.text,
    required this.audioMs,
    required this.vadMs,
    required this.encodeMs,
    required this.decodeMs,
    required this.totalMs,
    required this.modelName,
  });

  final String text;
  final int audioMs;
  final int vadMs;
  final int encodeMs;
  final int decodeMs;
  final int totalMs;
  final String modelName;

  factory LocalSpeechResponse.fromMap(Map<Object?, Object?> map) {
    return LocalSpeechResponse(
      text: (map['text'] as String? ?? '').trim(),
      audioMs: (map['audioMs'] as num?)?.toInt() ?? 0,
      vadMs: (map['vadMs'] as num?)?.toInt() ?? 0,
      encodeMs: (map['encodeMs'] as num?)?.toInt() ?? 0,
      decodeMs: (map['decodeMs'] as num?)?.toInt() ?? 0,
      totalMs: (map['totalMs'] as num?)?.toInt() ?? 0,
      modelName:
          map['modelName'] as String? ?? 'silero_vad+zipformer_30m_vi_int8',
    );
  }
}

/// Bridge to the Android native ONNX Runtime offline speech engine
/// (`silero_vad.onnx` + `zipformer_30m_vi_int8` encoder/decoder/joiner).
class LocalOnnxSpeechService {
  const LocalOnnxSpeechService({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('hoadoninsight/local_stt');

  final MethodChannel _channel;

  bool get isSupported =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  Future<void> beginPcm() => _channel.invokeMethod<void>('beginPcm');
  Future<void> appendPcm(Uint8List data) =>
      _channel.invokeMethod<void>('appendPcm', {'bytes': data});
  Future<void> cancelPcm() => _channel.invokeMethod<void>('cancelPcm');
  Future<LocalSpeechResponse> endPcm() async {
    final result = await _channel.invokeMapMethod<Object?, Object?>('endPcm');
    return LocalSpeechResponse.fromMap(result!);
  }

  /// Returns `null` when native offline STT is unsupported, unregistered, or
  /// returns an unusable response. Callers should report that local STT is
  /// unavailable; voice audio is never sent to a cloud transcription service.
  Future<LocalSpeechResponse?> transcribeWav(
    Uint8List wavBytes, {
    String locale = 'vi-VN',
  }) async {
    if (!isSupported || wavBytes.isEmpty) return null;
    try {
      final raw = await _channel.invokeMethod<Object?>(
        'transcribeWav',
        <String, Object?>{'bytes': wavBytes, 'locale': locale},
      );
      if (raw is! Map<Object?, Object?>) return null;
      return LocalSpeechResponse.fromMap(raw);
    } on MissingPluginException {
      return null;
    } on PlatformException catch (error) {
      throw StateError(
        error.message ?? 'Không thể nhận diện giọng nói offline.',
      );
    }
  }
}

final localOnnxSpeechServiceProvider = Provider<LocalOnnxSpeechService>(
  (ref) => const LocalOnnxSpeechService(),
);

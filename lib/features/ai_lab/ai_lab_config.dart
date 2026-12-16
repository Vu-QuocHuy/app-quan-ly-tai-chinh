import 'package:flutter/foundation.dart';

/// Công tắc AI Lab. Chỉ bật khi build debug hoặc profile *và* có
/// `--dart-define=AI_LAB=true`; bản release luôn tắt.
///
/// Bản profile dùng để đo trên điện thoại thật: thời gian chạy gần bản release
/// hơn nhiều so với bản debug (JIT).
abstract final class AiLabConfig {
  static final bool enabled =
      !kReleaseMode && const bool.fromEnvironment('AI_LAB');

  /// Công cụ debug của `ai-api` (header `x-finmi-flags`, `x-finmi-fault`, đọc
  /// `_meta`): mọi bản debug, và bản profile có bật AI Lab. Release luôn tắt.
  static final bool tooling = kDebugMode || enabled;

  /// Giá trị `--dart-define=AI_FLAG_PROFILE` (`b0`, `b1`, `only:...`, `server`).
  static const String flagProfile = String.fromEnvironment(
    'AI_FLAG_PROFILE',
    defaultValue: 'server',
  );
}

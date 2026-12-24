import '../../../core/config/ai_flag_profile.dart';
import '../../ai_lab/ai_lab_config.dart';

/// Which of the two demo apps this build is
/// (`--dart-define=DEMO_VARIANT=before|after`, needs `AI_LAB=true`).
enum DemoVariant {
  before('Trước tối ưu'),
  after('Sau tối ưu');

  const DemoVariant(this.title);

  final String title;

  static const _raw = String.fromEnvironment('DEMO_VARIANT');

  /// `null` in every build that is not one of the demo apps.
  static final DemoVariant? current = AiLabConfig.enabled ? parse(_raw) : null;

  /// `--dart-define=DEMO_TOOLS=true` brings the AI Lab panel back, for the
  /// batch measurements of the report.
  static const tools = bool.fromEnvironment('DEMO_TOOLS');

  static DemoVariant? parse(String raw) => switch (raw) {
    'before' => before,
    'after' => after,
    _ => null,
  };

  /// The chat flags this variant must be built with.
  AiFlagProfileKind get flagProfile => switch (this) {
    before => AiFlagProfileKind.b0,
    after => AiFlagProfileKind.b1,
  };
}

/// Why the measured numbers could not be trusted, or `null` when the Dart
/// flags, the Android flavor and the variant agree. [nativeVariant] is `null`
/// where there is no native engine (web).
String? demoBuildProblem(
  DemoVariant variant, {
  required AiFlagProfileKind flags,
  String? nativeVariant,
}) {
  if (nativeVariant != null && nativeVariant != variant.name) {
    return 'Bản build bị lẫn: giao diện là "${variant.name}" nhưng mô hình là '
        '"${nativeVariant.isEmpty ? 'app thường' : nativeVariant}". '
        'Hãy build lại bằng tool/demo/build_two_apps.ps1.';
  }
  if (flags != variant.flagProfile) {
    return 'Cờ chat không khớp với phiên bản này. '
        'Hãy build lại bằng tool/demo/build_two_apps.ps1.';
  }
  return null;
}

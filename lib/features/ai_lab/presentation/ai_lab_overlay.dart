import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../app/theme/app_tokens.dart';
import '../../../core/config/ai_flag_overrides.dart';
import '../../../core/monitoring/ai_lab_store.dart';
import '../../demo/domain/demo_variant.dart';
import '../../demo/presentation/demo_shell.dart';
import '../ai_lab_config.dart';
import 'ai_lab_banner.dart';
import 'ai_lab_control_panel.dart';
import 'ai_lab_counters.dart';
import 'ai_lab_ocr_demo_screen.dart';

/// Lớp phủ AI Lab (chỉ debug). Khi tắt trả nguyên [child]. Khi bật là một
/// [Stack] phủ lên [child]: banner (không nhận tap) và một panel thu gọn ở góc
/// dưới; chỉ nút/panel mới bắt tap, phần còn lại của app thao tác bình thường.
class AiLabOverlay extends StatelessWidget {
  const AiLabOverlay({
    super.key,
    required this.child,
    this.enabled,
    this.clientFlagSet = 'none',
    this.overrides,
  });

  final Widget child;

  /// Mặc định theo [AiLabConfig.enabled]; test có thể ép giá trị.
  final bool? enabled;

  /// Tập cờ hiệu lực khi chưa ghi đè (`a,b` hoặc `none`) để đối chiếu với
  /// server; khi có ghi đè, banner tính từ [overrides].
  final String clientFlagSet;

  /// Mặc định [AiFlagOverrides.instance]; test có thể thay.
  final AiFlagOverrides? overrides;

  @override
  Widget build(BuildContext context) {
    if (!(enabled ?? AiLabConfig.enabled)) return child;
    final demo = DemoVariant.current;
    if (demo != null && !DemoVariant.tools) {
      // Demo apps look like the normal app; their numbers go to the laptop.
      return kIsWeb ? DemoShell(variant: demo, child: child) : child;
    }
    return Stack(
      fit: StackFit.expand,
      children: [
        child,
        Positioned(
          top: 0,
          left: 0,
          right: 0,
          child: IgnorePointer(
            child: Material(
              type: MaterialType.transparency,
              child: AiLabBanner(
                overrides: overrides,
                clientFlagSet: clientFlagSet,
              ),
            ),
          ),
        ),
        const Positioned(
          right: AppSpacing.sm,
          bottom: AppSpacing.sm,
          child: Material(
            type: MaterialType.transparency,
            child: _AiLabPanel(),
          ),
        ),
        const _OcrDemoLayer(),
      ],
    );
  }
}

class _OcrDemoLayer extends StatelessWidget {
  const _OcrDemoLayer();

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<bool>(
    valueListenable: AiLabOcrDemo.visible,
    builder: (context, visible, _) => visible
        ? AiLabOcrDemoScreen(onClose: () => AiLabOcrDemo.visible.value = false)
        : const SizedBox.shrink(),
  );
}

class _AiLabPanel extends StatefulWidget {
  const _AiLabPanel();

  @override
  State<_AiLabPanel> createState() => _AiLabPanelState();
}

class _AiLabPanelState extends State<_AiLabPanel> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        // Kept mounted while collapsed so a running batch keeps going and the
        // chat behind it stays visible.
        Visibility(
          visible: _expanded,
          maintainState: true,
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: 320,
              maxHeight: MediaQuery.sizeOf(context).height * 0.7,
            ),
            child: Card(
              key: const ValueKey('ai-lab-panel-body'),
              margin: const EdgeInsets.only(bottom: AppSpacing.xs),
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(AppSpacing.md),
                child: ListenableBuilder(
                  listenable: AiLabStore.instance,
                  builder: (context, _) => Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const AiLabCounters(),
                      const Divider(height: AppSpacing.xl),
                      const AiLabControlPanel(),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
        FilledButton.tonal(
          key: const ValueKey('ai-lab-panel-toggle'),
          style: FilledButton.styleFrom(
            backgroundColor: scheme.secondaryContainer,
            foregroundColor: scheme.onSecondaryContainer,
            visualDensity: VisualDensity.compact,
          ),
          onPressed: () => setState(() => _expanded = !_expanded),
          child: Text(_expanded ? 'AI Lab ▾' : 'AI Lab ▴'),
        ),
      ],
    );
  }
}

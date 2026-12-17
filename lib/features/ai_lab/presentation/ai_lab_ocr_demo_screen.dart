import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import '../../../app/theme/app_tokens.dart';
import '../bench/bench_files.dart';
import '../bench/device_bench_service.dart';
import '../bench/ocr_demo.dart';

/// Full-screen "before / after" demo of on-device receipt reading, shown on
/// top of the app by the AI Lab overlay (there is no route: the overlay sits
/// above the app's navigator).
class AiLabOcrDemo {
  AiLabOcrDemo._();

  static final ValueNotifier<bool> visible = ValueNotifier(false);
}

class AiLabOcrDemoScreen extends ConsumerStatefulWidget {
  const AiLabOcrDemoScreen({super.key, this.onClose});

  final VoidCallback? onClose;

  @override
  ConsumerState<AiLabOcrDemoScreen> createState() => _AiLabOcrDemoScreenState();
}

class _AiLabOcrDemoScreenState extends ConsumerState<AiLabOcrDemoScreen> {
  BenchDataset? _dataset;
  Map<String, OcrDemoLabel> _labels = const {};
  File? _image;
  int _repeats = 1;
  String? _message;

  OcrDemoMode? _running;
  bool _warming = false;
  bool _warm = false;
  final Stopwatch _stopwatch = Stopwatch();
  Timer? _ticker;
  final Map<OcrDemoMode, OcrDemoResult> _results = {};
  final List<_HistoryRow> _history = [];

  bool get _busy => _running != null || _warming;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final dataset = await ref.read(deviceBenchServiceProvider).scan();
      final labels = <String, OcrDemoLabel>{};
      for (final file in dataset?.ocrLabelFiles ?? const <File>[]) {
        if (file.path.endsWith('.csv')) {
          labels.addAll(OcrDemoLabel.parseCsv(await file.readAsString()));
        }
      }
      if (!mounted) return;
      setState(() {
        _dataset = dataset;
        _labels = labels;
        if (dataset != null && dataset.ocrImages.isNotEmpty) {
          _image = dataset.ocrImages.first;
        }
        if (dataset == null) _message = 'Không có bộ nhớ ngoài.';
      });
      unawaited(_warmUp());
    } on Object catch (error) {
      if (mounted) {
        setState(() => _message = 'Không đọc được thư mục đo: $error');
      }
    }
  }

  /// Loads both engines once, off camera, so timings start warm.
  Future<void> _warmUp() async {
    final image = _image;
    if (image == null || _warm || _busy) return;
    setState(() => _warming = true);
    try {
      await OcrDemoRunner(
        ref.read(deviceBenchServiceProvider).backend,
      ).warmUp(image.path);
      _warm = true;
    } on Object catch (error) {
      if (mounted) setState(() => _message = 'Không nạp được mô hình: $error');
    } finally {
      if (mounted) setState(() => _warming = false);
    }
  }

  Future<void> _pick(ImageSource source) async {
    final root = _dataset?.root;
    if (root == null || _busy) return;
    try {
      final picked = await ImagePicker().pickImage(source: source);
      if (picked == null) return;
      final copy = await copyIntoBench(File(picked.path), root);
      if (!mounted) return;
      setState(() {
        _image = copy;
        _results.clear();
        _message = null;
      });
    } on Object catch (error) {
      if (mounted) setState(() => _message = 'Không lấy được ảnh: $error');
    }
  }

  void _select(File image) {
    if (_busy) return;
    setState(() {
      _image = image;
      _results.clear();
      _message = null;
    });
  }

  Future<void> _compare() async {
    final image = _image;
    if (image == null || _busy) return;
    final runner = OcrDemoRunner(ref.read(deviceBenchServiceProvider).backend);
    setState(() {
      _results.clear();
      _message = null;
    });
    try {
      for (final mode in OcrDemoMode.values) {
        setState(() => _running = mode);
        _stopwatch
          ..reset()
          ..start();
        _ticker = Timer.periodic(
          const Duration(milliseconds: 100),
          (_) => mounted ? setState(() {}) : null,
        );
        final result = await runner.run(
          image.path,
          mode,
          repeats: _repeats,
          onLoaded: () => _stopwatch
            ..reset()
            ..start(),
        );
        _ticker?.cancel();
        _stopwatch.stop();
        if (!mounted) return;
        setState(() => _results[mode] = result);
      }
      final label = _labels[benchFileName(image)];
      _history.insert(
        0,
        _HistoryRow(
          name: benchFileName(image),
          beforeMs: _results[OcrDemoMode.sequential]!.wallMs,
          afterMs: _results[OcrDemoMode.parallel]!.wallMs,
          same:
              _results[OcrDemoMode.sequential]!.fields ==
              _results[OcrDemoMode.parallel]!.fields,
          totalOk: _results[OcrDemoMode.parallel]!.fields.totalCorrect(label),
        ),
      );
    } on Object catch (error) {
      if (mounted) setState(() => _message = 'Lỗi khi đọc: $error');
    } finally {
      _ticker?.cancel();
      _stopwatch.stop();
      if (mounted) setState(() => _running = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final image = _image;
    final label = image == null ? null : _labels[benchFileName(image)];
    return Material(
      color: scheme.surface,
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Header(onClose: _busy ? null : widget.onClose),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.lg,
                  0,
                  AppSpacing.lg,
                  AppSpacing.xl,
                ),
                children: [
                  _ImageStrip(
                    images: _dataset?.ocrImages ?? const [],
                    selected: image,
                    enabled: !_busy,
                    onSelect: _select,
                    onGallery: () => _pick(ImageSource.gallery),
                    onCamera: () => _pick(ImageSource.camera),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  if (image != null)
                    _Preview(image: image, label: label)
                  else
                    Text(
                      'Chưa có ảnh. Chọn ảnh từ thư viện, chụp hóa đơn, '
                      'hoặc chép ảnh vào thư mục bench/ocr.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  const SizedBox(height: AppSpacing.md),
                  Row(
                    children: [
                      SegmentedButton<int>(
                        key: const ValueKey('ocr-demo-repeats'),
                        showSelectedIcon: false,
                        segments: const [
                          ButtonSegment(value: 1, label: Text('1 lần')),
                          ButtonSegment(value: 3, label: Text('3 lần')),
                        ],
                        selected: {_repeats},
                        onSelectionChanged: _busy
                            ? null
                            : (s) => setState(() => _repeats = s.first),
                      ),
                      const SizedBox(width: AppSpacing.md),
                      Expanded(
                        child: FilledButton.icon(
                          key: const ValueKey('ocr-demo-run'),
                          onPressed: image == null || _busy ? null : _compare,
                          icon: const Icon(Icons.play_arrow),
                          label: Text(
                            _warming
                                ? 'Đang nạp mô hình…'
                                : _busy
                                ? 'Đang đọc…'
                                : 'Chạy so sánh',
                          ),
                        ),
                      ),
                    ],
                  ),
                  if (_message != null) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Text(_message!, style: TextStyle(color: scheme.error)),
                  ],
                  const SizedBox(height: AppSpacing.lg),
                  _SpeedPanel(
                    results: _results,
                    running: _running,
                    liveMs: _stopwatch.elapsedMilliseconds,
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  _FieldsPanel(results: _results, label: label),
                  if (_history.length > 1) ...[
                    const SizedBox(height: AppSpacing.lg),
                    _HistoryPanel(rows: _history),
                  ],
                  const SizedBox(height: AppSpacing.lg),
                  Text(
                    'Cả hai cách chạy hoàn toàn trên máy (có thể bật chế độ '
                    'máy bay), cùng mô hình, chỉ khác cách xếp lịch nhận dạng '
                    'các dòng chữ. Lần nạp mô hình đầu tiên không tính vào '
                    'thời gian. Số Gemini là số đã đo trên 30 hóa đơn trước '
                    'khi bỏ luồng gọi Gemini, không chạy lại được.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.onClose});

  final VoidCallback? onClose;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.lg,
        AppSpacing.sm,
        AppSpacing.xs,
        AppSpacing.sm,
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              'Đọc hóa đơn: trước và sau tối ưu',
              style: Theme.of(context).textTheme.titleLarge,
            ),
          ),
          IconButton(
            key: const ValueKey('ocr-demo-close'),
            onPressed: onClose,
            icon: const Icon(Icons.close),
          ),
        ],
      ),
    );
  }
}

class _ImageStrip extends StatelessWidget {
  const _ImageStrip({
    required this.images,
    required this.selected,
    required this.enabled,
    required this.onSelect,
    required this.onGallery,
    required this.onCamera,
  });

  final List<File> images;
  final File? selected;
  final bool enabled;
  final ValueChanged<File> onSelect;
  final VoidCallback onGallery;
  final VoidCallback onCamera;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SizedBox(
      height: 76,
      child: ListView(
        scrollDirection: Axis.horizontal,
        children: [
          _SquareButton(
            icon: Icons.photo_camera_outlined,
            text: 'Chụp',
            onTap: enabled ? onCamera : null,
          ),
          _SquareButton(
            icon: Icons.photo_library_outlined,
            text: 'Thư viện',
            onTap: enabled ? onGallery : null,
          ),
          for (final image in images)
            Padding(
              padding: const EdgeInsets.only(right: AppSpacing.xs),
              child: InkWell(
                onTap: enabled ? () => onSelect(image) : null,
                child: Container(
                  width: 56,
                  decoration: BoxDecoration(
                    border: Border.all(
                      width: 3,
                      color: image.path == selected?.path
                          ? scheme.primary
                          : Colors.transparent,
                    ),
                    borderRadius: AppShapes.controlRadius,
                  ),
                  child: ClipRRect(
                    borderRadius: AppShapes.controlRadius,
                    child: Image.file(
                      image,
                      fit: BoxFit.cover,
                      cacheWidth: 112,
                      errorBuilder: (_, _, _) =>
                          const _NoPreview(width: 56, height: 76),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _SquareButton extends StatelessWidget {
  const _SquareButton({required this.icon, required this.text, this.onTap});

  final IconData icon;
  final String text;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(right: AppSpacing.xs),
      child: Material(
        color: scheme.secondaryContainer,
        shape: AppShapes.control,
        child: InkWell(
          customBorder: AppShapes.control,
          onTap: onTap,
          child: SizedBox(
            width: 64,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, color: scheme.onSecondaryContainer),
                Text(
                  text,
                  style: Theme.of(context).textTheme.labelSmall?.copyWith(
                    color: scheme.onSecondaryContainer,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NoPreview extends StatelessWidget {
  const _NoPreview({required this.width, required this.height});

  final double width;
  final double height;

  @override
  Widget build(BuildContext context) => Container(
    width: width,
    height: height,
    color: Theme.of(context).colorScheme.surfaceContainerHighest,
    child: const Icon(Icons.receipt_long_outlined),
  );
}

class _Preview extends StatelessWidget {
  const _Preview({required this.image, required this.label});

  final File image;
  final OcrDemoLabel? label;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final label = this.label;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ClipRRect(
          borderRadius: AppShapes.controlRadius,
          child: Image.file(
            image,
            height: 150,
            width: 110,
            fit: BoxFit.cover,
            cacheWidth: 330,
            errorBuilder: (_, _, _) =>
                const _NoPreview(width: 110, height: 150),
          ),
        ),
        const SizedBox(width: AppSpacing.md),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(benchFileName(image), style: text.labelMedium),
              const SizedBox(height: AppSpacing.xs),
              if (label == null)
                Text(
                  'Ảnh không có nhãn: chỉ so tốc độ và so hai cách với nhau.',
                  style: text.bodySmall,
                )
              else ...[
                Text('Đáp án (nhãn bộ dữ liệu)', style: text.labelLarge),
                Text('Tổng tiền: ${formatVnd(label.totalMinor)}'),
                Text('Ngày: ${formatDate(label.date)}'),
                Text('Cửa hàng: ${label.seller.isEmpty ? '–' : label.seller}'),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _SpeedPanel extends StatelessWidget {
  const _SpeedPanel({
    required this.results,
    required this.running,
    required this.liveMs,
  });

  final Map<OcrDemoMode, OcrDemoResult> results;
  final OcrDemoMode? running;
  final int liveMs;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final before = results[OcrDemoMode.sequential];
    final after = results[OcrDemoMode.parallel];
    int? msOf(OcrDemoMode mode) =>
        results[mode]?.wallMs ?? (running == mode ? liveMs : null);
    final scaleMs = [
      GeminiBaseline.p50Ms,
      for (final mode in OcrDemoMode.values) msOf(mode) ?? 0,
    ].reduce((a, b) => a > b ? a : b);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Thời gian đọc một hóa đơn', style: text.titleMedium),
        const SizedBox(height: AppSpacing.sm),
        _Bar(
          title: 'Bản gốc: gửi ảnh lên Gemini',
          subtitle:
              'số đã đo, trung vị 30 hóa đơn · ${formatThousands(GeminiBaseline.tokens)} token · '
              'cần mạng',
          ms: GeminiBaseline.p50Ms,
          scaleMs: scaleMs,
          color: scheme.outline,
        ),
        for (final mode in OcrDemoMode.values)
          _Bar(
            key: ValueKey('ocr-demo-bar-${mode.name}'),
            title: 'Trên máy, ${mode.title.toLowerCase()}',
            subtitle: _subtitle(results[mode], mode),
            ms: msOf(mode),
            scaleMs: scaleMs,
            live: running == mode,
            color: mode == OcrDemoMode.parallel
                ? scheme.primary
                : scheme.tertiary,
          ),
        if (before != null && after != null) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(
            '${_compare('Sau tối ưu', after.wallMs, 'trước', before.wallMs)}; '
            '${_compare('', after.wallMs, 'trung vị của Gemini', GeminiBaseline.p50Ms)}.',
            key: const ValueKey('ocr-demo-speedup'),
            style: text.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
          ),
        ],
      ],
    );
  }

  static String _subtitle(OcrDemoResult? r, OcrDemoMode mode) {
    final base = '${mode.detail} · 0 token · không cần mạng';
    if (r == null) return base;
    final runs = r.runsMs.length > 1
        ? ' · trung vị ${r.runsMs.length} lần (${r.runsMs.map(_seconds).join(', ')})'
        : '';
    return '$base · nhận dạng ${_seconds(r.recMs)}$runs';
  }
}

class _Bar extends StatelessWidget {
  const _Bar({
    super.key,
    required this.title,
    required this.subtitle,
    required this.ms,
    required this.scaleMs,
    required this.color,
    this.live = false,
  });

  final String title;
  final String subtitle;
  final int? ms;
  final int scaleMs;
  final Color color;
  final bool live;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final ms = this.ms;
    final fraction = ms == null ? 0.0 : (ms / scaleMs).clamp(0.0, 1.0);
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(title, style: text.labelLarge)),
              Text(
                ms == null ? '–' : '${_seconds(ms)}${live ? '…' : ''}',
                style: text.titleMedium?.copyWith(
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          ClipRRect(
            borderRadius: AppShapes.controlRadius,
            child: Stack(
              children: [
                Container(height: 14, color: scheme.surfaceContainerHighest),
                FractionallySizedBox(
                  widthFactor: fraction,
                  child: Container(
                    height: 14,
                    color: live ? color.withValues(alpha: 0.6) : color,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 2),
          Text(subtitle, style: text.bodySmall),
        ],
      ),
    );
  }
}

class _FieldsPanel extends StatelessWidget {
  const _FieldsPanel({required this.results, required this.label});

  final Map<OcrDemoMode, OcrDemoResult> results;
  final OcrDemoLabel? label;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final before = results[OcrDemoMode.sequential]?.fields;
    final after = results[OcrDemoMode.parallel]?.fields;
    if (before == null && after == null) return const SizedBox.shrink();
    TableRow row(
      String name,
      String Function(OcrDemoFields f) show,
      bool? Function(OcrDemoFields f) correct,
    ) {
      Widget cell(OcrDemoFields? f) => Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
        child: f == null
            ? const Text('…')
            : Row(
                children: [
                  _Mark(correct(f)),
                  const SizedBox(width: 4),
                  Expanded(child: Text(show(f))),
                ],
              ),
      );
      return TableRow(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
            child: Text(name, style: text.labelLarge),
          ),
          cell(before),
          cell(after),
        ],
      );
    }

    final same = before != null && after != null && before == after;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Kết quả đọc được', style: text.titleMedium),
        const SizedBox(height: AppSpacing.xs),
        Table(
          columnWidths: const {
            0: FixedColumnWidth(78),
            1: FlexColumnWidth(),
            2: FlexColumnWidth(),
          },
          children: [
            TableRow(
              children: [
                const SizedBox.shrink(),
                Text('Trước tối ưu', style: text.labelMedium),
                Text('Sau tối ưu', style: text.labelMedium),
              ],
            ),
            row(
              'Tổng tiền',
              (f) => formatVnd(f.totalMinor),
              (f) => f.totalCorrect(label),
            ),
            row('Ngày', (f) => formatDate(f.date), (f) => f.dateCorrect(label)),
            row(
              'Cửa hàng',
              (f) => f.seller.isEmpty ? '–' : f.seller,
              (f) => f.sellerCorrect(label),
            ),
            row('Số dòng', (f) => '${f.lineCount}', (_) => null),
          ],
        ),
        if (before != null && after != null)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xs),
            child: Text(
              same
                  ? 'Hai cách cho kết quả giống hệt nhau.'
                  : 'Hai cách cho kết quả khác nhau, cần xem lại.',
              key: const ValueKey('ocr-demo-same'),
              style: text.bodyMedium?.copyWith(fontWeight: FontWeight.w600),
            ),
          ),
      ],
    );
  }
}

class _Mark extends StatelessWidget {
  const _Mark(this.correct);

  final bool? correct;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return switch (correct) {
      true => Icon(Icons.check_circle, size: 16, color: Colors.green.shade700),
      false => Icon(Icons.cancel, size: 16, color: scheme.error),
      null => const SizedBox(width: 16),
    };
  }
}

class _HistoryRow {
  const _HistoryRow({
    required this.name,
    required this.beforeMs,
    required this.afterMs,
    required this.same,
    required this.totalOk,
  });

  final String name;
  final int beforeMs;
  final int afterMs;
  final bool same;
  final bool? totalOk;
}

class _HistoryPanel extends StatelessWidget {
  const _HistoryPanel({required this.rows});

  final List<_HistoryRow> rows;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final before = [for (final r in rows) r.beforeMs]..sort();
    final after = [for (final r in rows) r.afterMs]..sort();
    final scored = rows.where((r) => r.totalOk != null).toList();
    final ok = scored.where((r) => r.totalOk!).length;
    final same = rows.where((r) => r.same).length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Các ảnh đã chạy trong buổi demo', style: text.titleMedium),
        Text(
          '${rows.length} ảnh · trung vị trước ${_seconds(before[(before.length - 1) ~/ 2])}, '
          'sau ${_seconds(after[(after.length - 1) ~/ 2])} · '
          'giống nhau $same/${rows.length}'
          '${scored.isEmpty ? '' : ' · tổng tiền đúng $ok/${scored.length}'}',
          key: const ValueKey('ocr-demo-history'),
        ),
        for (final r in rows.take(8))
          Text(
            '${r.name}: ${_seconds(r.beforeMs)} → ${_seconds(r.afterMs)}'
            '${r.same ? '' : ' (khác)'}',
            style: text.bodySmall,
          ),
      ],
    );
  }
}

String _seconds(int ms) =>
    '${(ms / 1000).toStringAsFixed(2).replaceAll('.', ',')} s';

/// `Sau tối ưu nhanh hơn 1,4 lần so với trước` (or `chậm hơn` when [ms]
/// is the larger one).
String _compare(String subject, int ms, String other, int otherMs) {
  final faster = ms <= otherMs;
  final ratio = faster ? _ratio(otherMs, ms) : _ratio(ms, otherMs);
  final head = subject.isEmpty ? '' : '$subject ';
  return '$head${faster ? 'nhanh' : 'chậm'} hơn $ratio lần so với $other';
}

String _ratio(int slow, int fast) =>
    fast <= 0 ? '–' : (slow / fast).toStringAsFixed(1).replaceAll('.', ',');

/// `123456` → `123.456 đ`.
String formatVnd(int? value) =>
    value == null || value <= 0 ? '–' : '${formatThousands(value)} đ';

/// `123456` → `123.456`.
String formatThousands(int value) {
  final digits = value.toString();
  final out = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) out.write('.');
    out.write(digits[i]);
  }
  return out.toString();
}

/// `2020-08-14` → `14/08/2020`.
String formatDate(String? iso) {
  if (iso == null || iso.length != 10) return iso ?? '–';
  return '${iso.substring(8)}/${iso.substring(5, 7)}/${iso.substring(0, 4)}';
}

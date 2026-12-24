import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/theme/app_tokens.dart';
import '../bench/bench_files.dart';
import '../bench/device_bench_runner.dart';
import '../bench/device_bench_service.dart';

/// "Đo trên máy" section of the AI Lab panel: runs the OCR / thermal / voice
/// suites on the files pushed to `<external files>/bench` and packs every
/// result of the sitting into one zip (see tool/device_bench/README.md).
class AiLabDeviceBenchSection extends ConsumerStatefulWidget {
  const AiLabDeviceBenchSection({super.key});

  @override
  ConsumerState<AiLabDeviceBenchSection> createState() =>
      _AiLabDeviceBenchSectionState();
}

class _AiLabDeviceBenchSectionState
    extends ConsumerState<AiLabDeviceBenchSection> {
  BenchDataset? _dataset;
  String? _rootPath;
  DeviceBenchRunner? _runner;
  StreamSubscription<BenchProgress>? _subscription;
  BenchProgress? _progress;
  String? _message;
  File? _zip;

  bool get _running => _runner != null;

  @override
  void initState() {
    super.initState();
    unawaited(_scan());
  }

  @override
  void dispose() {
    _runner?.cancel();
    unawaited(_subscription?.cancel());
    super.dispose();
  }

  Future<void> _scan() async {
    try {
      final service = ref.read(deviceBenchServiceProvider);
      final dataset = await service.scan();
      if (!mounted) return;
      setState(() {
        _dataset = dataset;
        _rootPath = dataset?.root.path;
        _message = dataset == null ? 'Không có bộ nhớ ngoài.' : null;
      });
    } on Object catch (error) {
      if (!mounted) return;
      final denied =
          error is FileSystemException && error.osError?.errorCode == 13;
      setState(
        () => _message = denied
            ? 'App không mở được thư mục bench (do adb tạo). Chạy '
                  '"adb shell rm -rf ${error.path?.split('/bench').first}/bench", '
                  'bấm Quét lại rồi push lại dữ liệu.'
            : 'Không đọc được thư mục: $error',
      );
    }
  }

  Future<void> _start(
    String suite,
    Stream<BenchProgress> Function(DeviceBenchRunner runner) body,
  ) async {
    final service = ref.read(deviceBenchServiceProvider);
    final dataset = _dataset;
    if (dataset == null) return;
    try {
      final session = await service.session();
      await service.noteSuite(suite);
      final runner = DeviceBenchRunner(
        backend: service.backend,
        session: session,
        dataset: dataset,
      );
      setState(() {
        _runner = runner;
        _zip = null;
        _message = null;
      });
      _subscription = body(runner).listen(
        (progress) {
          if (mounted) setState(() => _progress = progress);
        },
        onError: (Object error) => _done('Lỗi: $error'),
        onDone: () => _done('Đã ghi vào ${session.id}'),
      );
    } on Object catch (error) {
      _done('Lỗi: $error');
    }
  }

  void _done(String message) {
    if (!mounted) return;
    setState(() {
      _runner = null;
      _subscription = null;
      _message = message;
    });
  }

  void _cancel() {
    _runner?.cancel();
    unawaited(_subscription?.cancel());
    _done('Đã dừng');
  }

  List<OcrBenchConfig> _ocrConfigs({required bool full}) {
    if (!full) return const [OcrBenchConfig(threads: 4)];
    final recognizers = <File?>[null, ...?_dataset?.recognizerModels];
    return [
      for (final recognizer in recognizers)
        for (final threads in const [1, 2, 4])
          OcrBenchConfig(threads: threads, recognizer: recognizer),
    ];
  }

  Future<void> _pack() async {
    final zip = await ref.read(deviceBenchServiceProvider).finish();
    if (!mounted) return;
    setState(() {
      _zip = zip;
      _message = zip == null ? 'Chưa có kết quả để đóng gói.' : 'Đã đóng gói';
    });
  }

  Future<void> _saveCopy() async {
    final zip = _zip;
    if (zip == null) return;
    try {
      final saved = await FilePicker.saveFile(
        fileName: benchFileName(zip),
        bytes: await zip.readAsBytes(),
        mimeType: 'application/zip',
      );
      if (mounted && saved != null) setState(() => _message = 'Đã lưu bản sao');
    } on Object catch (error) {
      if (mounted) setState(() => _message = 'Không lưu được: $error');
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final dataset = _dataset;
    final images = dataset?.ocrImages ?? const <File>[];
    final clips = dataset?.voiceClips ?? const <File>[];
    final models = dataset?.recognizerModels.length ?? 0;
    final progress = _progress;
    final session = ref.read(deviceBenchServiceProvider).current;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Đo trên máy', style: theme.textTheme.labelLarge),
        const SizedBox(height: AppSpacing.xs),
        Text(
          '${images.length} ảnh · ${clips.length} đoạn ghi âm · '
          '$models recognizer thêm',
          style: theme.textTheme.bodySmall,
        ),
        if (_rootPath != null)
          SelectableText(_rootPath!, style: theme.textTheme.bodySmall),
        const SizedBox(height: AppSpacing.sm),
        Wrap(
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xs,
          children: [
            OutlinedButton(
              onPressed: _running ? null : _scan,
              child: const Text('Quét lại'),
            ),
            FilledButton(
              key: const ValueKey('bench-ocr-quick'),
              onPressed: _running || images.isEmpty
                  ? null
                  : () => _start(
                      'ocr quick',
                      (runner) => runner.runOcr(_ocrConfigs(full: false)),
                    ),
              child: const Text('OCR nhanh'),
            ),
            FilledButton(
              key: const ValueKey('bench-ocr-full'),
              onPressed: _running || images.isEmpty
                  ? null
                  : () => _start(
                      'ocr full',
                      (runner) => runner.runOcr(_ocrConfigs(full: true)),
                    ),
              child: const Text('OCR 1/2/4 luồng'),
            ),
            FilledButton(
              key: const ValueKey('bench-ocr-compare'),
              onPressed: _running || images.isEmpty
                  ? null
                  : () => _start(
                      'ocr lines',
                      // Old path first: if the phone warms up, the new path
                      // pays for it, so its gain is not overstated.
                      (runner) => runner.runOcr(const [
                        OcrBenchConfig(threads: 4, recWorkers: 1),
                        OcrBenchConfig(threads: 4, recWorkers: 4),
                      ]),
                    ),
              child: const Text('OCR từng dòng/song song'),
            ),
            FilledButton(
              key: const ValueKey('bench-thermal'),
              onPressed: _running || images.isEmpty
                  ? null
                  : () => _start(
                      'thermal 20',
                      (runner) => runner.runThermal(images.first),
                    ),
              child: const Text('Nhiệt 20 lượt'),
            ),
            FilledButton(
              key: const ValueKey('bench-voice'),
              onPressed: _running || clips.isEmpty
                  ? null
                  : () => _start(
                      'voice 2/4',
                      (runner) => runner.runVoice(const [4, 2]),
                    ),
              child: const Text('Giọng nói'),
            ),
          ],
        ),
        if (_running && progress != null) ...[
          const SizedBox(height: AppSpacing.xs),
          LinearProgressIndicator(
            value: progress.total == 0 ? null : progress.done / progress.total,
          ),
          Text(
            '${progress.done}/${progress.total} · ${progress.label}',
            style: theme.textTheme.bodySmall,
          ),
          TextButton(onPressed: _cancel, child: const Text('Dừng')),
        ],
        const SizedBox(height: AppSpacing.xs),
        Wrap(
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xs,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            OutlinedButton(
              key: const ValueKey('bench-pack'),
              onPressed: _running || session == null ? null : _pack,
              child: const Text('Đóng gói kết quả'),
            ),
            OutlinedButton(
              onPressed: _zip == null ? null : _saveCopy,
              child: const Text('Lưu bản sao…'),
            ),
          ],
        ),
        if (session != null)
          Text('Phiên: ${session.id}', style: theme.textTheme.bodySmall),
        if (_zip != null)
          SelectableText(_zip!.path, style: theme.textTheme.bodySmall),
        if (_message != null) Text(_message!, style: theme.textTheme.bodySmall),
      ],
    );
  }
}

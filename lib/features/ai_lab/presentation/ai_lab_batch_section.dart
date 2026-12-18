import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/theme/app_tokens.dart';
import '../application/ai_lab_batch_providers.dart';
import '../application/ai_lab_batch_runner.dart';
import '../application/ai_lab_question.dart';
import '../bench/device_bench_service.dart';
import '../../../core/providers/app_providers.dart';

/// "Chạy 40 câu" section of the AI Lab control panel: runs the benchmark
/// questions through the mounted chat screen and copies the CSV.
class AiLabBatchSection extends ConsumerStatefulWidget {
  const AiLabBatchSection({super.key});

  @override
  ConsumerState<AiLabBatchSection> createState() => _AiLabBatchSectionState();
}

/// Flag setting the batch runs under.
enum AiLabBatchProfiles {
  /// Whatever flags are active now (one pass).
  current,

  /// All flags OFF, then all ON: one CSV with both `b0` and `b1` rows.
  /// Write questions of the B0 pass change the data the B1 pass reads; use
  /// [b0Only] and [b1Only] on two freshly reset accounts for accuracy.
  b0ThenB1,

  /// All flags OFF (one `b0` pass).
  b0Only,

  /// All flags ON (one `b1` pass).
  b1Only,
}

class _AiLabBatchSectionState extends ConsumerState<AiLabBatchSection> {
  final List<AiLabBatchRow> _rows = [];
  StreamSubscription<AiLabBatchRow>? _subscription;
  bool _running = false;
  bool _cancelled = false;
  int _repeats = 1;
  bool _hundred = false;
  AiLabBatchProfiles _profiles = AiLabBatchProfiles.current;
  int _total = 0;
  Object? _error;
  String? _saved;

  @override
  void dispose() {
    _cancelled = true;
    unawaited(_subscription?.cancel());
    super.dispose();
  }

  FutureProvider<List<AiLabQuestion>> get _questionsProvider =>
      _hundred ? aiLabQuestions100Provider : aiLabQuestionsProvider;

  Future<void> _start() async {
    setState(() {
      _running = true;
      _cancelled = false;
      _error = null;
      _saved = null;
      _total = 0;
      _rows.clear();
    });
    try {
      final questions = await ref.read(_questionsProvider.future);
      final seeds = await ref.read(aiLabSeedExpectationsProvider.future);
      if (!mounted) return;
      final overrides = ref.read(aiFlagOverridesProvider);
      final passes = switch (_profiles) {
        AiLabBatchProfiles.current => [
          (ref.read(aiLabFlagProfileProvider), null),
        ],
        AiLabBatchProfiles.b0ThenB1 => [('b0', false), ('b1', true)],
        AiLabBatchProfiles.b0Only => [('b0', false)],
        AiLabBatchProfiles.b1Only => [('b1', true)],
      };
      if (_profiles != AiLabBatchProfiles.current && !overrides.canChange) {
        throw StateError('Bản build này không cho đổi cờ (cần AI_LAB=true).');
      }
      setState(() => _total = questions.length * _repeats * passes.length);
      for (final (label, flagsOn) in passes) {
        if (_cancelled || !mounted) return;
        if (flagsOn != null) {
          overrides.setAll(flagsOn);
          await Future<void>.delayed(ref.read(aiLabProfileSwitchDelayProvider));
        }
        final runner = AiLabBatchRunner(
          driver: ref.read(aiLabChatDriverProvider),
          seedExpectations: seeds,
          flagProfile: label,
          pause: ref.read(aiLabBatchPauseProvider),
        );
        final done = Completer<void>();
        _subscription = runner
            .run(questions: questions, repeats: _repeats)
            .listen(
              (row) {
                if (mounted) setState(() => _rows.add(row));
              },
              onError: (Object error) {
                if (!done.isCompleted) done.completeError(error);
              },
              onDone: () {
                if (!done.isCompleted) done.complete();
              },
            );
        await done.future;
      }
      if (mounted) setState(() => _running = false);
    } on Object catch (error) {
      if (mounted) {
        setState(() {
          _error = error;
          _running = false;
        });
      }
    }
  }

  /// Writes `chat.csv` into the current device-bench session (same zip as
  /// the OCR / voice results).
  Future<void> _saveToSession() async {
    try {
      final service = ref.read(deviceBenchServiceProvider);
      final session = await service.session();
      final name = _hundred ? 'chat_100.csv' : 'chat_40.csv';
      await session.file(name).writeAsString(aiLabBatchCsv(_rows), flush: true);
      await service.noteSuite(
        'chat ${_hundred ? 100 : 40} câu × $_repeats, ${_profiles.name}',
      );
      if (mounted) setState(() => _saved = '${session.id}/$name');
    } on Object catch (error) {
      if (mounted) setState(() => _saved = 'Không lưu được: $error');
    }
  }

  Future<void> _copy() async {
    await Clipboard.setData(ClipboardData(text: aiLabBatchCsv(_rows)));
    if (!mounted) return;
    ScaffoldMessenger.maybeOf(
      context,
    )?.showSnackBar(const SnackBar(content: Text('Đã sao chép CSV')));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final questionCount =
        ref.watch(_questionsProvider).valueOrNull?.length ??
        (_hundred ? 100 : 40);
    final passCount = _profiles == AiLabBatchProfiles.b0ThenB1 ? 2 : 1;
    final total = _total > 0 ? _total : questionCount * _repeats * passCount;
    final finished = !_running && _rows.isNotEmpty;
    final summary = aiLabBatchSummary(_rows);
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          _hundred ? 'Chạy 100 câu' : 'Chạy 40 câu',
          style: theme.textTheme.labelLarge,
        ),
        const SizedBox(height: AppSpacing.xs),
        Text('Mở màn Chat trước khi chạy', style: theme.textTheme.bodySmall),
        const SizedBox(height: AppSpacing.sm),
        SegmentedButton<int>(
          showSelectedIcon: false,
          segments: const [
            ButtonSegment(value: 1, label: Text('1 lần')),
            ButtonSegment(value: 3, label: Text('3 lần')),
          ],
          selected: {_repeats},
          onSelectionChanged: _running
              ? null
              : (value) => setState(() {
                  _repeats = value.first;
                  _total = 0;
                }),
        ),
        const SizedBox(height: AppSpacing.xs),
        SegmentedButton<bool>(
          showSelectedIcon: false,
          segments: const [
            ButtonSegment(value: false, label: Text('40 câu')),
            ButtonSegment(value: true, label: Text('100 câu')),
          ],
          selected: {_hundred},
          onSelectionChanged: _running
              ? null
              : (value) => setState(() {
                  _hundred = value.first;
                  _total = 0;
                }),
        ),
        const SizedBox(height: AppSpacing.xs),
        SegmentedButton<AiLabBatchProfiles>(
          showSelectedIcon: false,
          emptySelectionAllowed: true,
          segments: const [
            ButtonSegment(
              value: AiLabBatchProfiles.current,
              label: Text('Cờ hiện tại'),
            ),
            ButtonSegment(
              value: AiLabBatchProfiles.b0ThenB1,
              label: Text('B0 rồi B1'),
            ),
          ],
          selected: {_profiles}.intersection({
            AiLabBatchProfiles.current,
            AiLabBatchProfiles.b0ThenB1,
          }),
          onSelectionChanged: _running
              ? null
              : (value) {
                  if (value.isEmpty) return;
                  setState(() {
                    _profiles = value.first;
                    _total = 0;
                  });
                },
        ),
        const SizedBox(height: AppSpacing.xs),
        SegmentedButton<AiLabBatchProfiles>(
          showSelectedIcon: false,
          emptySelectionAllowed: true,
          segments: const [
            ButtonSegment(
              value: AiLabBatchProfiles.b0Only,
              label: Text('Chỉ B0'),
            ),
            ButtonSegment(
              value: AiLabBatchProfiles.b1Only,
              label: Text('Chỉ B1'),
            ),
          ],
          selected: {_profiles}.intersection({
            AiLabBatchProfiles.b0Only,
            AiLabBatchProfiles.b1Only,
          }),
          onSelectionChanged: _running
              ? null
              : (value) {
                  if (value.isEmpty) return;
                  setState(() {
                    _profiles = value.first;
                    _total = 0;
                  });
                },
        ),
        const SizedBox(height: AppSpacing.sm),
        Wrap(
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xs,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            FilledButton(
              onPressed: _running ? null : _start,
              child: const Text('Chạy'),
            ),
            OutlinedButton(
              onPressed: _rows.isEmpty ? null : _copy,
              child: const Text('Sao chép CSV'),
            ),
            TextButton(
              key: const ValueKey('ai-lab-batch-save'),
              onPressed: _running || _rows.isEmpty ? null : _saveToSession,
              child: const Text('Lưu vào phiên đo'),
            ),
            Text('${_rows.length}/$total', style: theme.textTheme.labelLarge),
          ],
        ),
        if (_error != null) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(
            _error is StateError
                ? 'Lỗi: ${(_error! as StateError).message}'
                : 'Lỗi: không chạy được bộ câu hỏi.',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.error,
            ),
          ),
        ],
        if (finished) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(
            '${summary.turns} lượt · TB '
            '${_decimal(summary.averageLlmCalls, 2)} lượt gọi LLM · '
            '${_decimal(summary.localShare * 100, 1)}% cục bộ',
            style: theme.textTheme.bodySmall,
          ),
        ],
        if (_saved != null) Text(_saved!, style: theme.textTheme.bodySmall),
      ],
    );
  }

  static String _decimal(double value, int digits) =>
      value.toStringAsFixed(digits).replaceAll('.', ',');
}

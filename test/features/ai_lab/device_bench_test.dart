import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ai_lab/bench/bench_files.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_channel.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_runner.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_service.dart';
import 'package:hoadon_insight/features/chat/data/local_onnx_speech_service.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';

class _FakeBackend implements DeviceBenchBackend {
  _FakeBackend(this.dir);

  final Directory dir;
  final ocrCalls = <(String, int, String?)>[];
  final recWorkerCalls = <int?>[];
  final sttCalls = <(String, int)>[];
  int releases = 0;
  int resets = 0;
  Set<String> failing = {};

  @override
  Future<String?> benchDir() async => dir.path;

  @override
  Future<Map<String, Object?>> deviceInfo() async => {
    'manufacturer': 'Acme',
    'model': 'Phone X1',
    'cpuCores': 8,
  };

  @override
  Future<Map<Object?, Object?>> modelInfo() async => const {};

  @override
  Future<DeviceSample> sample() async => const DeviceSample(
    rssKb: 300000,
    peakRssKb: 350000,
    nativeHeapKb: 90000,
    batteryTempC: 31.5,
    thermalStatus: 0,
  );

  @override
  Future<bool> resetPeak() async {
    resets++;
    return true;
  }

  @override
  Future<OcrBenchRun> ocr(
    String path, {
    required int threads,
    String? recModel,
    int? recWorkers,
  }) async {
    recWorkerCalls.add(recWorkers);
    ocrCalls.add((
      path.split(Platform.pathSeparator).last.split('/').last,
      threads,
      recModel,
    ));
    if (failing.any(path.endsWith)) throw StateError('hỏng ảnh');
    return OcrBenchRun(
      response: LocalOcrResponse.fromMap({
        'imageWidth': 800,
        'imageHeight': 1200,
        'rotation': 0,
        'detMs': 100,
        'recMs': 200,
        'kieMs': 50,
        'totalMs': 350,
        'modelName': 'm',
        'lines': [
          {
            'text': 'TỔNG CỘNG: 125.000',
            'confidence': 0.9,
            'x1': 10,
            'y1': 900,
            'x2': 600,
            'y2': 940,
          },
        ],
      }),
      wallMs: 380,
      coldStart: ocrCalls.length == 1,
    );
  }

  @override
  Future<SttBenchRun> stt(String path, {required int threads}) async {
    sttCalls.add((path, threads));
    return SttBenchRun(
      response: LocalSpeechResponse.fromMap({
        'text': 'tháng này tôi chi bao nhiêu',
        'audioMs': 2000,
        'vadMs': 10,
        'encodeMs': 300,
        'decodeMs': 100,
        'totalMs': 410,
        'modelName': 'z',
      }),
      wallMs: 420,
      coldStart: false,
    );
  }

  @override
  Future<void> release() async => releases++;
}

Future<Directory> _benchDir() async {
  final root = await Directory.systemTemp.createTemp('finmi_bench_');
  addTearDown(() => root.delete(recursive: true));
  await Directory('${root.path}/ocr').create();
  await Directory('${root.path}/voice').create();
  await Directory('${root.path}/models').create();
  for (final name in ['b.jpg', 'a.png', 'notes.txt']) {
    await File('${root.path}/ocr/$name').writeAsBytes([1, 2, 3]);
  }
  await File(
    '${root.path}/ocr/labels.csv',
  ).writeAsString('file,total\na.png,125000\n');
  await File('${root.path}/models/viesvtr_fp32.onnx').writeAsBytes([0]);
  await File('${root.path}/voice/c1.wav').writeAsBytes([0]);
  await File('${root.path}/voice/transcripts.csv').writeAsString(
    'file,text,expected_route\nc1.wav,"Tháng này tôi chi bao nhiêu?",local\n',
  );
  return root;
}

List<Map<String, String>> _csv(File file) =>
    parseBenchCsv(file.readAsStringSync());

void main() {
  group('CSV', () {
    test('ô có dấu phẩy, ngoặc kép, xuống dòng được bọc và đọc lại đúng', () {
      final line = benchCsvLine(['a,b', 'say "hi"', 'x\ny', null, 3]);
      expect(line, '"a,b","say ""hi""","x\ny",,3');
      final rows = parseBenchCsv('c1,c2,c3,c4,c5\r\n$line\r\n');
      expect(rows.single, {
        'c1': 'a,b',
        'c2': 'say "hi"',
        'c3': 'x\ny',
        'c4': '',
        'c5': '3',
      });
    });

    test('bỏ BOM ở tiêu đề và dòng trống', () {
      final rows = parseBenchCsv('﻿file,text\n\nx.wav,xin chào\n');
      expect(rows, [
        {'file': 'x.wav', 'text': 'xin chào'},
      ]);
    });
  });

  test(
    'BenchDataset.scan tìm ảnh, nhãn, recognizer, ghi âm theo tên',
    () async {
      final root = await _benchDir();
      final dataset = await BenchDataset.scan(root);
      expect(dataset.ocrImages.map(benchFileName), ['a.png', 'b.jpg']);
      expect(dataset.ocrLabelFiles.map(benchFileName), ['labels.csv']);
      expect(dataset.recognizerModels.map(benchFileName), [
        'viesvtr_fp32.onnx',
      ]);
      expect(dataset.voiceClips.map(benchFileName), ['c1.wav']);
      final transcripts = await dataset.readTranscripts();
      expect(transcripts['c1.wav']!['text'], 'Tháng này tôi chi bao nhiêu?');
    },
  );

  test('BenchSession ghi tiêu đề một lần, nối dòng và đóng gói zip', () async {
    final root = await _benchDir();
    final session = await BenchSession.start(
      Directory('${root.path}/results'),
      now: DateTime(2026, 12, 16, 9, 5, 7),
      deviceTag: 'Phone X1',
    );
    expect(session.id, 'finmi_bench_Phone-X1_20261216_090507');
    await session.appendRow('t.csv', const ['a', 'b'], const [1, 'x']);
    await session.appendRow('t.csv', const ['a', 'b'], const [2, 'y,z']);
    expect(session.file('t.csv').readAsStringSync(), 'a,b\n1,x\n2,"y,z"\n');

    final zip = await session.pack();
    final archive = ZipDecoder().decodeBytes(zip.readAsBytesSync());
    expect(archive.files.map((f) => f.name), ['${session.id}/t.csv']);
  });

  group('DeviceBenchRunner', () {
    late Directory root;
    late _FakeBackend backend;
    late BenchSession session;
    late BenchDataset dataset;

    setUp(() async {
      root = await _benchDir();
      backend = _FakeBackend(root);
      dataset = await BenchDataset.scan(root);
      session = await BenchSession.start(dataset.resultsDir, deviceTag: 't');
    });

    DeviceBenchRunner runner() => DeviceBenchRunner(
      backend: backend,
      session: session,
      dataset: dataset,
      warmupRuns: 2,
      cooldown: Duration.zero,
    );

    test(
      'OCR từng dòng/song song: truyền recWorkers, nhãn tách hai cấu hình',
      () async {
        await runner().runOcr(const [
          OcrBenchConfig(threads: 4, recWorkers: 1),
          OcrBenchConfig(threads: 4),
        ]).drain<void>();
        // null = the app's own setting (one line per thread).
        expect(backend.recWorkerCalls.toSet(), {1, null});
        final rows = _csv(session.file('ocr.csv'));
        expect(rows.map((r) => r['config']).toSet(), {
          'viesvtr_int8_static (APK), 4 luồng, từng dòng',
          'viesvtr_int8_static (APK), 4 luồng, 4 dòng song song',
        });
        expect(rows.map((r) => r['rec_workers']).toSet(), {'1', '4'});
      },
    );

    test('App "Trước tối ưu": CSV ghi đúng FP32, từng dòng', () async {
      OcrBenchConfig.beforeBuild = true;
      addTearDown(() => OcrBenchConfig.beforeBuild = false);
      await runner().runOcr(const [OcrBenchConfig(threads: 4)]).drain<void>();
      final row = _csv(session.file('ocr.csv')).first;
      expect(row['config'], 'viesvtr_fp32 (APK), 4 luồng, từng dòng');
      expect(row['recognizer'], 'viesvtr_fp32 (APK)');
      expect(row['rec_workers'], '1');
    });

    test('OCR: khởi động không ghi, mỗi cấu hình một dòng mỗi ảnh', () async {
      final configs = [
        const OcrBenchConfig(threads: 1),
        OcrBenchConfig(threads: 4, recognizer: dataset.recognizerModels.first),
      ];
      final progress = await runner().runOcr(configs).toList();

      // 2 warm-up + 2 measured runs per configuration.
      expect(backend.ocrCalls, hasLength(8));
      expect(backend.ocrCalls.last.$2, 4);
      expect(backend.ocrCalls.last.$3, endsWith('viesvtr_fp32.onnx'));
      expect(backend.resets, 2);
      expect(progress.last.done, 4);

      final rows = _csv(session.file('ocr.csv'));
      expect(rows, hasLength(4));
      expect(rows.first.keys, ocrBenchColumns);
      expect(rows.first['file'], 'a.png');
      expect(rows.first['threads'], '1');
      expect(rows.first['recognizer'], 'viesvtr_int8_static (APK)');
      expect(rows.first['det_ms'], '100');
      expect(rows.first['wall_ms'], '380');
      expect(rows.first['total_minor'], '125000');
      expect(rows.first['peak_rss_kb'], '350000');
      expect(rows.last['recognizer'], 'viesvtr_fp32.onnx');
      expect(rows.first['rec_workers'], '1');
      expect(rows.last['rec_workers'], '4');

      // Dumps only for the first configuration; labels copied in.
      final dumps = session.file('ocr_dumps.jsonl').readAsLinesSync();
      expect(dumps, hasLength(2));
      expect((jsonDecode(dumps.first) as Map)['image_id'], 'a.png');
      expect(session.file('labels.csv').existsSync(), isTrue);
    });

    test('OCR: ảnh lỗi vẫn có dòng, cột error ghi lý do', () async {
      backend.failing = {'b.jpg'};
      await runner().runOcr(const [OcrBenchConfig(threads: 4)]).drain<void>();
      final rows = _csv(session.file('ocr.csv'));
      expect(rows[1]['file'], 'b.jpg');
      expect(rows[1]['det_ms'], '');
      expect(rows[1]['error'], contains('hỏng ảnh'));
    });

    test('Nhiệt: đủ số lượt liên tiếp', () async {
      await runner()
          .runThermal(dataset.ocrImages.first, passes: 5)
          .drain<void>();
      final rows = _csv(session.file('thermal.csv'));
      expect(rows.map((r) => r['pass']), ['1', '2', '3', '4', '5']);
      expect(rows.first['battery_temp_c'], '31.5');
    });

    test('Giọng nói: RTF, bản chép lời gốc và tuyến router', () async {
      await runner().runVoice(const [4, 2]).drain<void>();
      final rows = _csv(session.file('voice.csv'));
      expect(rows, hasLength(2));
      expect(rows.first['threads'], '4');
      expect(rows.first.keys, voiceBenchColumns);
      expect(rows.first['model'], isNotEmpty);
      expect(rows.first['rtf'], '0.2050');
      expect(rows.first['reference'], 'Tháng này tôi chi bao nhiêu?');
      expect(rows.first['route_hypothesis'], 'local');
      expect(rows.first['route_reference'], 'local');
      expect(rows.first['expected_route'], 'local');
      expect(session.file('transcripts.csv').existsSync(), isTrue);
    });

    test('Dừng giữa chừng thì không chạy tiếp', () async {
      final bench = runner();
      final stream = bench.runOcr(const [OcrBenchConfig(threads: 4)]);
      await for (final _ in stream) {
        bench.cancel();
      }
      expect(backend.ocrCalls.length, lessThan(4));
    });
  });

  test('benchChatRoute: local / cloud / command', () {
    expect(benchChatRoute('Tháng này tôi chi bao nhiêu?'), 'local');
    expect(benchChatRoute('Hôm nay ăn trưa hết 35k'), 'command');
    expect(benchChatRoute(''), '');
  });

  test(
    'DeviceBenchService: một phiên, manifest có thiết bị, đóng gói',
    () async {
      final root = await _benchDir();
      final service = DeviceBenchService(backend: _FakeBackend(root));
      final first = await service.session();
      expect(await service.session(), same(first));
      await service.noteSuite('ocr quick');

      final manifest =
          jsonDecode(first.file('manifest.json').readAsStringSync()) as Map;
      expect((manifest['device'] as Map)['model'], 'Phone X1');
      expect(manifest['suites'], hasLength(1));
      expect(first.id, startsWith('finmi_bench_Phone-X1_'));

      final zip = await service.finish();
      expect(zip!.path, endsWith('${first.id}.zip'));
      expect(service.current, isNull);
    },
  );

  test('DeviceBenchService.scan tự tạo ocr, voice, models, results', () async {
    final root = await Directory.systemTemp.createTemp('finmi_bench_empty_');
    addTearDown(() => root.delete(recursive: true));
    final service = DeviceBenchService(backend: _FakeBackend(root));
    final dataset = await service.scan();
    for (final name in DeviceBenchService.benchFolders) {
      expect(
        Directory('${root.path}/$name').existsSync(),
        isTrue,
        reason: name,
      );
    }
    expect(dataset!.ocrImages, isEmpty);
  });
}

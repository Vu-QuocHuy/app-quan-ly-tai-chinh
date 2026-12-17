import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_channel.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_service.dart';
import 'package:hoadon_insight/features/ai_lab/bench/ocr_demo.dart';
import 'package:hoadon_insight/features/ai_lab/presentation/ai_lab_ocr_demo_screen.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';

class _Backend implements DeviceBenchBackend {
  final calls = <int?>[];
  final List<int> wallMs;
  int _next = 0;
  final Set<int?> coldFor = {};

  _Backend(this.wallMs);

  @override
  Future<OcrBenchRun> ocr(
    String path, {
    required int threads,
    String? recModel,
    int? recWorkers,
  }) async {
    final cold = !coldFor.contains(recWorkers);
    coldFor.add(recWorkers);
    calls.add(recWorkers);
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
      wallMs: wallMs[_next++ % wallMs.length],
      coldStart: cold,
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  group('OcrDemoRunner', () {
    test('drops the model-loading run and reports the median', () async {
      final backend = _Backend([9000, 500, 300, 400]);
      final result = await OcrDemoRunner(
        backend,
      ).run('/x.jpg', OcrDemoMode.parallel, repeats: 3);
      expect(backend.calls, [4, 4, 4, 4]);
      expect(result.warmedUp, isTrue);
      expect(result.runsMs, [500, 300, 400]);
      expect(result.wallMs, 400);
      expect(result.fields.totalMinor, 125000);
      expect(result.fields.lineCount, 1);
    });

    test('onLoaded fires only after a loading run', () async {
      var loaded = 0;
      final backend = _Backend([9000, 500]);
      final runner = OcrDemoRunner(backend);
      await runner.run(
        '/x.jpg',
        OcrDemoMode.parallel,
        onLoaded: () => loaded++,
      );
      await runner.run(
        '/x.jpg',
        OcrDemoMode.parallel,
        onLoaded: () => loaded++,
      );
      expect(loaded, 1);
    });

    test('warmUp loads every mode once', () async {
      final backend = _Backend([100]);
      await OcrDemoRunner(backend).warmUp('/x.jpg');
      expect(backend.calls, [1, 4]);
    });

    test('a warm engine is measured from the first call', () async {
      final backend = _Backend([700])..coldFor.add(1);
      final result = await OcrDemoRunner(
        backend,
      ).run('/x.jpg', OcrDemoMode.sequential);
      expect(backend.calls, [1]);
      expect(result.warmedUp, isFalse);
      expect(result.wallMs, 700);
    });
  });

  group('OcrDemoLabel.parseCsv', () {
    test('reads file,total,date,seller with quotes', () {
      final labels = OcrDemoLabel.parseCsv(
        'file,total,date,seller\r\n'
        'a.jpg,543704,2020-08-14,VinCommerce\n'
        'b.jpg,,2020-08-13,"NHÀ SÁCH, GD"\n',
      );
      expect(labels['a.jpg']!.totalMinor, 543704);
      expect(labels['a.jpg']!.date, '2020-08-14');
      expect(labels['b.jpg']!.totalMinor, isNull);
      expect(labels['b.jpg']!.seller, 'NHÀ SÁCH, GD');
    });

    test('no file column gives no labels', () {
      expect(OcrDemoLabel.parseCsv('x,total\n1,2'), isEmpty);
    });
  });

  test('fields are scored against the label', () {
    const fields = OcrDemoFields(
      totalMinor: 543704,
      date: '2020-08-14',
      seller: 'VINCOMMERCE',
      lineCount: 40,
    );
    const label = OcrDemoLabel(
      totalMinor: 543704,
      date: '2020-08-15',
      seller: 'VinCommerce',
    );
    expect(fields.totalCorrect(label), isTrue);
    expect(fields.dateCorrect(label), isFalse);
    expect(fields.sellerCorrect(label), isTrue);
    expect(fields.totalCorrect(null), isNull);
  });

  test('seller rule matches the Python scorer', () {
    expect(
      sellerMatches('Nhà sách GD-TC Cẩm Phả', 'NHÀ SÁCH GD-TC CẨM PHẢ'),
      isTrue,
    );
    expect(sellerMatches('MINIMART ANAN 2', 'MINIMART ANAN'), isTrue);
    expect(sellerMatches('', 'VinCommerce'), isFalse);
    expect(sellerMatches('Co.opmart', 'VinCommerce'), isFalse);
  });

  test('copyIntoBench puts the image under bench/demo', () async {
    final tmp = await Directory.systemTemp.createTemp('ocr_demo');
    addTearDown(() => tmp.delete(recursive: true));
    final src = await File('${tmp.path}/pick.PNG').writeAsBytes([1, 2, 3]);
    final copy = await copyIntoBench(src, Directory('${tmp.path}/bench'));
    expect(copy.parent.path, endsWith('demo'));
    expect(copy.path, endsWith('.png'));
    expect(await copy.readAsBytes(), [1, 2, 3]);
  });

  test('formatting helpers', () {
    expect(formatVnd(543704), '543.704 đ');
    expect(formatVnd(0), '–');
    expect(formatThousands(3305), '3.305');
    expect(formatDate('2020-08-14'), '14/08/2020');
  });

  testWidgets('screen runs both modes and shows speed-up and match', (
    tester,
  ) async {
    final tmp = Directory.systemTemp.createTempSync('ocr_demo_ui');
    addTearDown(() => tmp.deleteSync(recursive: true));
    Directory('${tmp.path}/ocr').createSync(recursive: true);
    File('${tmp.path}/ocr/a.jpg').writeAsBytesSync(const []);
    File(
      '${tmp.path}/ocr/labels.csv',
    ).writeAsStringSync('file,total,date,seller\na.jpg,125000,,\n');
    final backend = _Backend([9000, 5000, 9000, 2500]);
    tester.view.physicalSize = const Size(1080, 3000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    var closed = false;
    Future<void> settle() async {
      for (var i = 0; i < 20; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 200)),
        );
        await tester.pump();
      }
    }

    await tester.runAsync(
      () => tester.pumpWidget(
        ProviderScope(
          overrides: [
            deviceBenchServiceProvider.overrideWithValue(
              DeviceBenchService(backend: backend, rootOverride: tmp),
            ),
          ],
          child: MaterialApp(
            home: AiLabOcrDemoScreen(onClose: () => closed = true),
          ),
        ),
      ),
    );
    await settle();
    expect(find.text('Đáp án (nhãn bộ dữ liệu)'), findsOneWidget);

    await tester.runAsync(
      () => tester.tap(find.byKey(const ValueKey('ocr-demo-run'))),
    );
    await settle();

    expect(backend.calls, [1, 4, 1, 4]);
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('ocr-demo-speedup'))).data,
      contains(
        'Sau tối ưu nhanh hơn 3,6 lần so với trước; nhanh hơn 4,5 lần so với trung vị của Gemini',
      ),
    );
    expect(find.text('Hai cách cho kết quả giống hệt nhau.'), findsOneWidget);
    expect(find.byIcon(Icons.check_circle), findsNWidgets(2));

    await tester.tap(find.byKey(const ValueKey('ocr-demo-close')));
    expect(closed, isTrue);
  });
}

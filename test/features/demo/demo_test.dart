import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/config/ai_flag_profile.dart';
import 'package:hoadon_insight/core/monitoring/ai_lab_store.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/ai_lab/bench/device_bench_channel.dart';
import 'package:hoadon_insight/features/chat/data/local_onnx_speech_service.dart';
import 'package:hoadon_insight/features/demo/application/demo_monitor.dart';
import 'package:hoadon_insight/features/demo/domain/demo_variant.dart';

class _Backend implements DeviceBenchBackend {
  _Backend({this.canReset = true, this.broken = false});

  final bool canReset;
  final bool broken;

  @override
  Future<Map<Object?, Object?>> modelInfo() async => {'variant': 'before'};

  @override
  Future<DeviceSample> sample() async => broken
      ? throw PlatformException(code: 'x')
      : const DeviceSample(rssKb: 204800, peakRssKb: 512000);

  @override
  Future<bool> resetPeak() async =>
      broken ? throw PlatformException(code: 'x') : canReset;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late List<Map<String, Object?>> sent;
  late bool online;
  late AiLabStore store;

  DemoMonitor monitor({DeviceBenchBackend? backend}) => DemoMonitor(
    variant: DemoVariant.before,
    flags: AiFlagProfileKind.b0,
    backend: backend ?? _Backend(),
    store: store,
    send: (report) async {
      if (online) sent.add(report);
      return online;
    },
  );

  List<Map<String, Object?>> events() => [
    for (final report in sent)
      ...(report['events']! as List).cast<Map<String, Object?>>(),
  ];

  setUp(() {
    sent = [];
    online = true;
    store = AiLabStore();
  });

  Future<int> five() async => 5;

  test('variant is read from the build and names the mix-ups', () {
    expect(DemoVariant.parse('before'), DemoVariant.before);
    expect(DemoVariant.parse('after'), DemoVariant.after);
    expect(DemoVariant.parse(''), isNull);
    expect(DemoVariant.current, isNull);
    expect(DemoMonitor.instance, isNull);
    String? problem(String native, AiFlagProfileKind flags) => demoBuildProblem(
      DemoVariant.before,
      flags: flags,
      nativeVariant: native,
    );
    expect(problem('before', AiFlagProfileKind.b0), isNull);
    expect(problem('after', AiFlagProfileKind.b0), contains('bị lẫn'));
    expect(problem('before', AiFlagProfileKind.b1), contains('Cờ chat'));
  });

  test('a call is passed through and reported with its peak memory', () async {
    final m = monitor();
    expect(await m.measure('voice', five, (n) => {'text': '$n'}), 5);
    await m.measure('voice', five, (n) => {'text': '$n'});
    await m.measure('ocr', five, (n) => {'total': n});
    await pumpEventQueue();
    await m.report();
    final all = events();
    expect(all.map((e) => e['part']), ['voice', 'voice', 'ocr']);
    expect(all.map((e) => e['first']), [true, false, true]);
    expect(all.last['usedBefore'], ['voice']);
    expect(all.first['peakRamKb'], 512000);
    expect(all.map((e) => e['id']).toSet(), hasLength(3));
    expect(sent.last['ramKb'], 204800);
    expect(sent.last['problem'], isNull);
  });

  test('results wait while the laptop is away', () async {
    online = false;
    final m = monitor();
    await m.measure('ocr', five, (n) => {'total': n});
    await pumpEventQueue();
    expect(sent, isEmpty);
    online = true;
    await m.report();
    await m.report();
    expect(events(), hasLength(1));
  });

  test('measuring problems never reach the app, its own errors do', () async {
    final m = monitor(backend: _Backend(broken: true));
    expect(await m.measure('ocr', five, (_) => throw StateError('x')), 5);
    expect(await m.measure('ocr', five, (n) => {'total': n}), 5);
    await expectLater(
      m.measure<int>('ocr', () async => throw StateError('app'), (_) => {}),
      throwsStateError,
    );
    await pumpEventQueue();
    expect(events().single['peakRamKb'], isNull);
  });

  test('a peak that was not reset is not reported', () async {
    final m = monitor(backend: _Backend(canReset: false));
    await m.measure('ocr', five, (n) => {'total': n});
    await pumpEventQueue();
    expect(events().single['peakRamKb'], isNull);
  });

  test('each chat turn is reported once', () async {
    final m = monitor()..start();
    addTearDown(m.dispose);
    store.recordTurn(
      const AiLabTurn(
        messageId: 'a',
        route: AiLabRoute.cloud,
        llmCalls: 3,
        durationMs: 15194,
        tokens: 4090,
      ),
    );
    store.recordCall(const AiLabCall(action: 'chat', durationMs: 1));
    await pumpEventQueue();
    final turn = events().single;
    expect(turn['part'], 'chat');
    expect(turn['calls'], 3);
    expect(turn['tokens'], 4090);
    expect(turn['first'], isFalse);
  });

  test('a tap on Save or Cancel is not reported as an answer', () async {
    final m = monitor()..start();
    addTearDown(m.dispose);
    AiLabTurn turn(String id, {bool confirmation = false}) => AiLabTurn(
      messageId: id,
      route: AiLabRoute.local,
      llmCalls: 0,
      durationMs: 2,
      confirmation: confirmation,
    );
    store
      ..recordTurn(turn('command'))
      ..recordTurn(turn('tap', confirmation: true));
    await pumpEventQueue();
    expect(events(), hasLength(1));
  });

  test('the overrides measure the real voice and receipt services', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    addTearDown(() => debugDefaultTargetPlatformOverride = null);
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    const voice = MethodChannel('hoadoninsight/local_stt');
    const ocr = MethodChannel('hoadoninsight/local_ocr');
    messenger
      ..setMockMethodCallHandler(
        voice,
        (_) async => {'text': ' ăn trưa 35 nghìn ', 'audioMs': 2100},
      )
      ..setMockMethodCallHandler(
        ocr,
        (_) async => {
          'imageWidth': 800,
          'imageHeight': 1200,
          'lines': [
            {
              'text': 'TỔNG CỘNG: 125.000',
              'confidence': 0.99,
              'x1': 10.0,
              'y1': 900.0,
              'x2': 600.0,
              'y2': 940.0,
            },
          ],
        },
      );
    addTearDown(() {
      messenger
        ..setMockMethodCallHandler(voice, null)
        ..setMockMethodCallHandler(ocr, null);
    });
    final container = ProviderContainer(
      overrides: demoMonitorOverrides(monitor()),
    );
    addTearDown(container.dispose);
    final bytes = Uint8List(4);
    final heard = await container
        .read(localOnnxSpeechServiceProvider)
        .transcribeWav(bytes);
    expect(heard!.text, contains('ăn trưa'));
    final read = await container
        .read(localOnnxOcrServiceProvider)
        .recognizeReceipt(bytes);
    expect(read!.lines, hasLength(1));
    await pumpEventQueue();
    final all = events();
    expect(all.first['text'], 'ăn trưa 35 nghìn');
    expect(all.last['total'], 125000);
  });
}

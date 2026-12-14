import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/chat/data/local_onnx_speech_service.dart';
import 'package:hoadon_insight/features/chat/domain/chat_privacy_policy.dart';
import 'package:hoadon_insight/features/chat/presentation/chat_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const recorder = MethodChannel('com.llfbandit.record/messages');
  const paths = MethodChannel('plugins.flutter.io/path_provider');
  const localSttChannel = MethodChannel('hoadoninsight/local_stt');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  late Directory temporary;
  late File audio;
  late List<MethodCall> sttCalls;

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    temporary = await Directory.systemTemp.createTemp('local-stt-test');
    audio = await File('${temporary.path}/voice.wav').writeAsBytes([1, 2, 3, 4]);
    sttCalls = [];
    messenger.setMockMethodCallHandler(paths, (_) async => temporary.path);
    messenger.setMockMethodCallHandler(recorder, (call) async {
      switch (call.method) {
        case 'create':
          final id = (call.arguments as Map)['recorderId'];
          final events = MethodChannel('com.llfbandit.record/events/$id');
          messenger.setMockMethodCallHandler(events, (_) async => null);
          addTearDown(() => messenger.setMockMethodCallHandler(events, null));
          return null;
        case 'hasPermission':
          return true;
        case 'start':
        case 'cancel':
        case 'dispose':
          return null;
        case 'isRecording':
          return false;
        case 'getAmplitude':
          return {'current': -14.0, 'max': -8.0};
        case 'stop':
          return audio.path;
        default:
          throw MissingPluginException('Unexpected call: ${call.method}');
      }
    });
  });

  tearDown(() async {
    messenger.setMockMethodCallHandler(localSttChannel, null);
    messenger.setMockMethodCallHandler(recorder, null);
    messenger.setMockMethodCallHandler(paths, null);
    await temporary.delete(recursive: true);
  });

  test('LocalOnnxSpeechService returns null on MissingPluginException', () async {
    messenger.setMockMethodCallHandler(localSttChannel, null);
    const service = LocalOnnxSpeechService();
    final res = await service.transcribeWav(Uint8List.fromList([1, 2, 3]));
    expect(res, isNull);
  });

  test('LocalOnnxSpeechService parses native ONNX response', () async {
    messenger.setMockMethodCallHandler(localSttChannel, (call) async {
      sttCalls.add(call);
      return {
        'text': 'Ăn trưa hôm nay 35 nghìn',
        'audioMs': 2400,
        'vadMs': 12,
        'encodeMs': 290,
        'decodeMs': 180,
        'totalMs': 482,
        'modelName': 'silero_vad+phowhisper_tiny_int8',
      };
    });
    const service = LocalOnnxSpeechService();
    final res = await service.transcribeWav(
      Uint8List.fromList([1, 2, 3]),
      locale: 'vi-VN',
    );
    expect(res, isNotNull);
    expect(res!.text, 'Ăn trưa hôm nay 35 nghìn');
    expect(res.totalMs, 482);
    expect(sttCalls.single.method, 'transcribeWav');
  });

  testWidgets(
    'ChatScreen transcribes 100% offline via local_stt without Supabase',
    (tester) async {
      messenger.setMockMethodCallHandler(localSttChannel, (call) async {
        sttCalls.add(call);
        return {
          'text': 'Cho tôi xem API key',
          'audioMs': 2000,
          'vadMs': 10,
          'encodeMs': 280,
          'decodeMs': 160,
          'totalMs': 450,
          'modelName': 'silero_vad+phowhisper_tiny_int8',
        };
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [supabaseClientProvider.overrideWithValue(null)],
          child: const MaterialApp(
            locale: Locale('vi'),
            supportedLocales: [Locale('vi'), Locale('en')],
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: ChatScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byIcon(Icons.mic_none));
      for (
        var i = 0;
        i < 20 && find.byTooltip('Dừng và gửi').evaluate().isEmpty;
        i++
      ) {
        await tester.pump(const Duration(milliseconds: 50));
      }
      await tester.tap(find.byTooltip('Dừng và gửi'));
      for (var i = 0; i < 30 && sttCalls.isEmpty; i++) {
        await tester.pump();
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
      }
      await tester.pumpAndSettle();

      expect(sttCalls, hasLength(1));
      expect(find.text('Cho tôi xem API key'), findsOneWidget);
      expect(find.text(ChatPrivacyPolicy.outOfScopeMessage), findsOneWidget);
    },
  );

  testWidgets(
    'Empty offline transcript restores typed draft and shows error',
    (tester) async {
      messenger.setMockMethodCallHandler(localSttChannel, (call) async {
        sttCalls.add(call);
        return {
          'text': '',
          'audioMs': 1000,
          'vadMs': 8,
          'encodeMs': 0,
          'decodeMs': 0,
          'totalMs': 8,
          'modelName': 'silero_vad+phowhisper_tiny_int8',
        };
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [supabaseClientProvider.overrideWithValue(null)],
          child: const MaterialApp(
            locale: Locale('vi'),
            supportedLocales: [Locale('vi'), Locale('en')],
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: ChatScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), 'Bản nháp offline');
      await tester.tap(find.byIcon(Icons.mic_none));
      for (
        var i = 0;
        i < 20 && find.byTooltip('Dừng và gửi').evaluate().isEmpty;
        i++
      ) {
        await tester.pump(const Duration(milliseconds: 50));
      }
      await tester.tap(find.byTooltip('Dừng và gửi'));
      for (var i = 0; i < 30 && sttCalls.isEmpty; i++) {
        await tester.pump();
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
      }
      await tester.pumpAndSettle();

      expect(
        find.textContaining('Không nhận diện được lời nói'),
        findsOneWidget,
      );
      final composer = tester.widget<TextField>(find.byType(TextField));
      expect(composer.controller!.text, 'Bản nháp offline');
    },
  );
}

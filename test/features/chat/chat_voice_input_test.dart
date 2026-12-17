import "dart:async";
import "dart:io";
import "dart:typed_data";

import "package:flutter/material.dart";
import "package:flutter_localizations/flutter_localizations.dart";
import "package:flutter/services.dart";
import "package:flutter_riverpod/flutter_riverpod.dart";
import "package:flutter_test/flutter_test.dart";
import "package:hoadon_insight/core/providers/app_providers.dart";
import "package:hoadon_insight/features/chat/data/local_onnx_speech_service.dart";
import "package:hoadon_insight/features/chat/domain/chat_privacy_policy.dart";
import "package:hoadon_insight/features/chat/presentation/chat_screen.dart";
import "package:shared_preferences/shared_preferences.dart";

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const recorder = MethodChannel("com.llfbandit.record/messages");
  const paths = MethodChannel("plugins.flutter.io/path_provider");
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  late Directory temporary;
  late File audio;
  late _LocalSpeechService localSpeech;
  var permitted = true;
  var recording = false;

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    temporary = await Directory.systemTemp.createTemp("chat-voice-test");
    audio = await File("${temporary.path}/voice.wav").writeAsBytes([1, 2, 3]);
    localSpeech = _LocalSpeechService();
    permitted = true;
    recording = false;
    messenger.setMockMethodCallHandler(paths, (_) async => temporary.path);
    messenger.setMockMethodCallHandler(recorder, (call) async {
      switch (call.method) {
        case "create":
          final id = (call.arguments as Map)["recorderId"];
          final events = MethodChannel("com.llfbandit.record/events/$id");
          messenger.setMockMethodCallHandler(events, (_) async => null);
          addTearDown(() => messenger.setMockMethodCallHandler(events, null));
          return null;
        case "hasPermission":
          return permitted;
        case "start":
          recording = true;
          return null;
        case "isRecording":
          return recording;
        case "getAmplitude":
          return {"current": -12.0, "max": -6.0};
        case "stop":
          recording = false;
          return audio.path;
        case "cancel":
        case "dispose":
          recording = false;
          return null;
        default:
          throw MissingPluginException("Unexpected call: ${call.method}");
      }
    });
  });

  tearDown(() async {
    messenger.setMockMethodCallHandler(recorder, null);
    messenger.setMockMethodCallHandler(paths, null);
    await temporary.delete(recursive: true);
  });

  Future<void> openChat(WidgetTester tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          localOnnxSpeechServiceProvider.overrideWithValue(localSpeech),
        ],
        child: const MaterialApp(
          locale: Locale("vi"),
          supportedLocales: [Locale("vi"), Locale("en")],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> startRecording(WidgetTester tester) async {
    await tester.tap(find.byIcon(Icons.mic_none));
    for (
      var i = 0;
      i < 20 && find.byTooltip("Dừng và gửi").evaluate().isEmpty;
      i++
    ) {
      await tester.pump(const Duration(milliseconds: 50));
    }
  }

  Future<void> stopAndWait(WidgetTester tester) async {
    await tester.tap(find.byTooltip("Dừng và gửi"));
    for (var i = 0; i < 30 && localSpeech.audioInputs.isEmpty; i++) {
      await tester.pump();
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 10)),
      );
    }
    await tester.pump();
  }

  testWidgets("transcribes locally and sends the recognized speech", (
    tester,
  ) async {
    await openChat(tester);
    await startRecording(tester);
    await stopAndWait(tester);
    await tester.pumpAndSettle();

    expect(localSpeech.locales.single, "vi-VN");
    expect(localSpeech.audioInputs.single, [1, 2, 3]);
    expect(find.text("Cho tôi xem API key"), findsOneWidget);
    expect(find.text(ChatPrivacyPolicy.outOfScopeMessage), findsOneWidget);
    expect(await tester.runAsync(audio.exists), isFalse);
    expect(tester.takeException(), isNull);
  });

  testWidgets("failed local transcription preserves the typed draft", (
    tester,
  ) async {
    localSpeech.responseText = "";
    await openChat(tester);
    await tester.enterText(find.byType(TextField), "Bản nháp");
    await startRecording(tester);
    await stopAndWait(tester);
    await tester.pumpAndSettle();

    expect(find.textContaining("Không nhận diện được lời nói"), findsOneWidget);
    expect(
      tester.widget<TextField>(find.byType(TextField)).controller!.text,
      "Bản nháp",
    );
  });

  testWidgets("shows progress while the local model is transcribing", (
    tester,
  ) async {
    final pending = Completer<LocalSpeechResponse?>();
    localSpeech.pending = pending.future;
    await openChat(tester);
    await startRecording(tester);
    await tester.tap(find.byTooltip("Dừng và gửi"));
    for (var i = 0; i < 30 && localSpeech.audioInputs.isEmpty; i++) {
      await tester.pump();
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 10)),
      );
    }
    await tester.pump();
    expect(find.text("Đang chuyển giọng nói thành văn bản…"), findsOneWidget);
    expect(find.byType(LinearProgressIndicator), findsOneWidget);
    pending.complete(_speechResponse("Cho tôi xem API key"));
    await tester.pumpAndSettle();
    expect(find.text(ChatPrivacyPolicy.outOfScopeMessage), findsOneWidget);
  });

  testWidgets("voice input is clearly disabled on unsupported platforms", (
    tester,
  ) async {
    localSpeech.supported = false;
    await openChat(tester);
    final tooltip = find.byTooltip(
      "Nhập giọng nói hiện chỉ hỗ trợ trên Android",
    );
    final button = tester.widget<IconButton>(
      find.ancestor(of: tooltip, matching: find.byType(IconButton)),
    );
    expect(button.onPressed, isNull);
    expect(tester.widget<TextField>(find.byType(TextField)).enabled, isTrue);
  });

  testWidgets("denied microphone permission keeps text input available", (
    tester,
  ) async {
    permitted = false;
    await openChat(tester);
    await startRecording(tester);
    expect(find.byType(TextField), findsOneWidget);
    expect(find.byTooltip("Dừng và gửi"), findsNothing);
    expect(find.textContaining("cấp quyền micro"), findsOneWidget);
  });
}

class _LocalSpeechService extends LocalOnnxSpeechService {
  bool supported = true;
  String responseText = "Cho tôi xem API key";
  Future<LocalSpeechResponse?>? pending;
  final audioInputs = <Uint8List>[];
  final locales = <String>[];

  @override
  bool get isSupported => supported;

  @override
  Future<LocalSpeechResponse?> transcribeWav(
    Uint8List wavBytes, {
    String locale = "vi-VN",
  }) async {
    audioInputs.add(wavBytes);
    locales.add(locale);
    if (pending != null) return pending!;
    return _speechResponse(responseText);
  }
}

LocalSpeechResponse _speechResponse(String text) => LocalSpeechResponse(
  text: text,
  audioMs: 0,
  vadMs: 0,
  encodeMs: 0,
  decodeMs: 0,
  totalMs: 0,
  modelName: "test-local-onnx",
);

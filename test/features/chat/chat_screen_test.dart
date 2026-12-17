import 'dart:async';

import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/config/feature_flags.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/ai_lab/application/ai_lab_providers.dart';
import 'package:hoadon_insight/features/chat/application/chat_metrics.dart';
import 'package:hoadon_insight/features/chat/data/ai_chat_client.dart';
import 'package:hoadon_insight/features/chat/data/chat_history_store.dart';
import 'package:hoadon_insight/features/chat/domain/chat_models.dart';
import 'package:hoadon_insight/features/chat/domain/local_chat_assistant.dart';
import 'package:hoadon_insight/features/chat/presentation/chat_screen.dart';
import 'package:hoadon_insight/features/income/data/income_repository.dart';
import 'package:hoadon_insight/features/ingestion/data/ai_extraction_client.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_repository.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:hoadon_insight/shared/widgets/finmi_assistant_button.dart';
import 'package:hoadon_insight/app/theme/app_theme.dart';

/// B1 chat flags: local router + merged calls (classification is always
/// on-device since the classifyLocal flag was removed).
const _chatOptimized = FeatureFlags(
  aiOptimizations: {
    AiOptimizationFlag.chatLocalRouter,
    AiOptimizationFlag.chatMergeCalls,
  },
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const recorderChannel = MethodChannel('com.llfbandit.record/messages');
  setUpAll(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(recorderChannel, (call) async {
          if (call.method != 'create' && call.method != 'dispose') {
            throw MissingPluginException(
              'Unexpected recorder call: ${call.method}',
            );
          }
          return null;
        });
  });
  tearDownAll(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(recorderChannel, null);
  });

  testWidgets('closing the assistant starts a fresh chat session', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    const history = ChatHistoryStore();
    const question = 'Tháng này tôi đã thu bao nhiêu?';
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          chatHistoryStoreProvider.overrideWithValue(history),
          localChatAssistantProvider.overrideWithValue(
            LocalChatAssistant(_InvoiceRepository(), _IncomeRepository()),
          ),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,

          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () => showFinmiAssistant(context),
                child: const Text('Mở trợ lý'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Mở trợ lý'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), question);
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pumpAndSettle();
    expect(find.textContaining('tổng thu 250.000'), findsOneWidget);
    await tester.tap(find.byTooltip('Đóng trợ lý'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mở trợ lý'));
    await tester.pumpAndSettle();
    expect(find.textContaining('tổng thu 250.000'), findsNothing);
    expect(await history.loadLocal(), isEmpty);
    expect(tester.takeException(), isNull);
  });
  testWidgets(
    'assistant opens as a bottom sheet, supports keyboard, and closes to the same page',
    (tester) async {
      SharedPreferences.setMockInitialValues({});
      tester.view.physicalSize = const Size(390, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
            chatHistoryStoreProvider.overrideWithValue(
              const ChatHistoryStore(),
            ),
          ],
          child: MaterialApp(
            locale: const Locale('vi'),
            supportedLocales: const [Locale('vi'), Locale('en')],
            localizationsDelegates: GlobalMaterialLocalizations.delegates,

            theme: AppTheme.light(),
            home: const Scaffold(body: Center(child: FinmiAssistantButton())),
          ),
        ),
      );
      await tester.tap(find.byType(FinmiAssistantButton));
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsOneWidget);
      final bounds = tester.getRect(find.byType(ChatScreen));
      expect(bounds.height, closeTo(630, 1));
      expect(bounds.top, greaterThan(200));
      tester.view.viewInsets = const FakeViewPadding(bottom: 300);
      await tester.enterText(find.byType(TextField), 'Xem thu chi');
      await tester.pumpAndSettle();
      expect(
        tester.getBottomLeft(find.byType(TextField)).dy,
        lessThanOrEqualTo(600),
      );
      expect(tester.takeException(), isNull);
      await tester.tap(find.byTooltip('Đóng trợ lý'));
      await tester.pumpAndSettle();
      expect(find.byType(ChatScreen), findsNothing);
      expect(find.byType(FinmiAssistantButton), findsOneWidget);
    },
  );
  testWidgets('text-only chat answers income without persisting history', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    const history = ChatHistoryStore();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          localChatAssistantProvider.overrideWithValue(
            LocalChatAssistant(_InvoiceRepository(), _IncomeRepository()),
          ),
          chatHistoryStoreProvider.overrideWithValue(history),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byIcon(Icons.add_photo_alternate_outlined), findsNothing);

    await tester.enterText(
      find.byType(TextField),
      'Tháng này tôi đã thu bao nhiêu?',
    );
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pumpAndSettle();

    expect(find.textContaining('tổng thu 250.000'), findsOneWidget);
    final saved = await history.loadLocal();
    expect(saved, isEmpty);
  });
  testWidgets('LLM still answers when local facts never load', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _AnsweringAiChatClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            _PendingLocalChatAssistant(),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextField),
      'Tháng nào chênh lệch thu chi là bao nhiêu?',
    );
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();

    expect(find.text('Câu trả lời từ LLM'), findsOneWidget);
    expect(aiClient.receivedFacts, isEmpty);
  });
  testWidgets('keeps the local loading indicator while AI is pending', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _PendingAiChatClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            _PendingLocalChatAssistant(),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Tổng chi tháng này?');
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pump();

    expect(find.text('Đang suy nghĩ ...'), findsOneWidget);
    // The H3 local router gives up after its 2 s timeout, then asks the LLM.
    await tester.pump(const Duration(seconds: 3));
    expect(find.text('Đang suy nghĩ ...'), findsOneWidget);
    aiClient.complete();
    await tester.pumpAndSettle();
    expect(find.text('Câu trả lời sau khi suy nghĩ'), findsOneWidget);
  });
  testWidgets('H4: prefetched local FACTS answer in a single LLM call', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _ToolSelectingAiChatClient();
    final metrics = ChatMetricsRecorder(log: false);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            _ToolExecutingLocalChatAssistant(),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
          chatMetricsRecorderProvider.overrideWithValue(metrics),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextField),
      'Chênh lệch thu chi tháng này?',
    );
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pump();
    await tester.pumpAndSettle();

    expect(aiClient.calls, 1);
    expect(aiClient.toolCallsAllowed, isFalse);
    expect(
      aiClient.receivedFacts,
      contains(const ChatFact('total_minor_vnd', '4424997')),
    );
    expect(find.text('Chênh lệch là 1.575.003 đồng.'), findsOneWidget);
    expect(metrics.events.single['route'], 'llm');
    expect(metrics.events.single['llm_calls'], 1);
    expect(metrics.events.single['prefetched_tools'], ['get_cashflow_summary']);
  });
  testWidgets('H3: standard lookups are answered locally with 0 LLM calls', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _ToolSelectingAiChatClient();
    final metrics = ChatMetricsRecorder(log: false);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            LocalChatAssistant(_InvoiceRepository(), _IncomeRepository()),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
          chatMetricsRecorderProvider.overrideWithValue(metrics),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextField),
      'Tháng này tôi đã thu bao nhiêu?',
    );
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pumpAndSettle();

    expect(find.textContaining('tổng thu 250.000'), findsOneWidget);
    expect(aiClient.calls, 0);
    expect(metrics.events.single['route'], 'local');
    expect(metrics.events.single['llm_calls'], 0);
    expect(metrics.events.single['local_intent'], 'incomeTotal');
  });
  testWidgets('AI Lab: a prompt request is sent, answered and published', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          localChatAssistantProvider.overrideWithValue(
            LocalChatAssistant(_InvoiceRepository(), _IncomeRepository()),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final container = ProviderScope.containerOf(
      tester.element(find.byType(ChatScreen)),
    );

    // The quick-prompt chip already shows this text once.
    expect(find.text('Tháng này tôi đã thu bao nhiêu?'), findsOneWidget);
    container.read(aiLabPromptRequestProvider.notifier).state =
        'Tháng này tôi đã thu bao nhiêu?';
    await tester.pumpAndSettle();

    expect(container.read(aiLabPromptRequestProvider), isNull);
    // Chip + the user's bubble.
    expect(find.text('Tháng này tôi đã thu bao nhiêu?'), findsNWidgets(2));
    expect(find.textContaining('tổng thu 250.000'), findsOneWidget);
    final answer = container.read(aiLabLastAnswerProvider);
    expect(answer, isNotNull);
    expect(answer!.text, contains('tổng thu 250.000'));
  });
  testWidgets('AI Lab: a prompt request waits while a turn is running', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _PendingAiChatClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            _PendingLocalChatAssistant(),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final container = ProviderScope.containerOf(
      tester.element(find.byType(ChatScreen)),
    );
    await tester.enterText(find.byType(TextField), 'Tổng chi tháng này?');
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pump();
    expect(find.text('Đang suy nghĩ ...'), findsOneWidget);

    container.read(aiLabPromptRequestProvider.notifier).state =
        'Câu hỏi đang chờ';
    await tester.pump();
    expect(container.read(aiLabPromptRequestProvider), 'Câu hỏi đang chờ');
    expect(find.text('Câu hỏi đang chờ'), findsNothing);

    await tester.pump(const Duration(seconds: 3));
    aiClient.complete();
    await tester.pump();
    await tester.pump();

    expect(container.read(aiLabPromptRequestProvider), isNull);
    expect(find.text('Câu hỏi đang chờ'), findsOneWidget);
    // Let the second turn finish (local router timeout, then the LLM client).
    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();
  });
  testWidgets('B0: with all AI flags off the LLM selects a tool (2 calls)', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final aiClient = _ToolSelectingAiChatClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith(
            (ref) async => const FeatureFlags(),
          ),
          aiChatClientProvider.overrideWithValue(aiClient),
          localChatAssistantProvider.overrideWithValue(
            _ToolExecutingLocalChatAssistant(),
          ),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextField),
      'Chênh lệch thu chi tháng này?',
    );
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pump();
    await tester.pumpAndSettle();

    expect(aiClient.calls, 2);
    expect(
      aiClient.receivedFacts,
      contains(const ChatFact('total_minor_vnd', '4424997')),
    );
    expect(find.text('Chênh lệch là 1.575.003 đồng.'), findsOneWidget);
  });
  testWidgets('quick prompts stay available after the conversation starts', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    tester.view.physicalSize = const Size(900, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    const history = ChatHistoryStore();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          localChatAssistantProvider.overrideWithValue(
            LocalChatAssistant(_InvoiceRepository(), _IncomeRepository()),
          ),
          chatHistoryStoreProvider.overrideWithValue(history),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final incomeChip = find.widgetWithText(
      ActionChip,
      'Tháng này tôi đã thu bao nhiêu?',
    );
    expect(find.byType(ActionChip), findsWidgets);
    await tester.ensureVisible(incomeChip);
    await tester.tap(incomeChip);
    await tester.pumpAndSettle();

    expect(find.textContaining('tổng thu 250.000'), findsOneWidget);
    expect(incomeChip, findsOneWidget);
    expect(find.byType(ActionChip), findsWidgets);
  });
  testWidgets('transaction drafts fall back to the existing Khác category', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final other = CategoryEntity(
      id: 'other',
      name: 'Khác',
      iconName: 'category',
      colorValue: 0xFF64748B,
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          featureFlagsProvider.overrideWith((ref) async => _chatOptimized),
          aiExtractionClientProvider.overrideWithValue(
            _DraftingAiClient(
              const TransactionDraftResult(
                isTransaction: true,
                type: 'expense',
                amountMinor: 90000,
                date: null,
                description: 'Chi tiêu kiểm thử',
                categoryId: null,
                clarification: '',
              ),
            ),
          ),
          incomeCategoriesProvider.overrideWith((ref) => Stream.value([])),
          categoriesProvider.overrideWith((ref) => Stream.value([other])),
          chatHistoryStoreProvider.overrideWithValue(const ChatHistoryStore()),
          invoiceRepositoryProvider.overrideWithValue(_InvoiceRepository()),
        ],
        child: const MaterialApp(
          locale: Locale('vi'),
          supportedLocales: [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'Hôm nay chi 90 nghìn');
    await tester.pump();
    await tester.tap(find.byTooltip('Gửi câu hỏi'));
    await tester.pumpAndSettle();

    expect(find.textContaining('Khác'), findsOneWidget);
    expect(find.text('Xác nhận lưu'), findsOneWidget);
    expect(find.textContaining('Mình đã tạo bản nháp'), findsNothing);
  });
}

class _InvoiceRepository extends Fake implements InvoiceRepository {
  @override
  Stream<List<CategoryEntity>> watchIncomeCategories() => Stream.value([]);
}

class _IncomeRepository extends Fake implements IncomeRepository {
  @override
  Stream<List<IncomeEntry>> watchAll() {
    final now = DateTime.now();
    return Stream.value([
      IncomeEntry(
        id: 'test-income',
        amountMinor: 250000,
        source: IncomeSource.manual,
        receivedAt: now,
        updatedAt: now,
      ),
    ]);
  }
}

class _DraftingAiClient extends AiExtractionClient {
  _DraftingAiClient(this.result) : super(enabled: false);

  final TransactionDraftResult result;

  @override
  Future<TransactionDraftResult> draftTransaction(
    String text, {
    required DateTime today,
    required List<CategoryEntity> categories,
    TransactionDraftResult? previous,
  }) async {
    return result;
  }
}

class _PendingLocalChatAssistant extends Fake implements LocalChatAssistant {
  final _pendingReply = Completer<ChatReply>();

  @override
  Future<ChatReply> answer(String question, {DateTime? now}) =>
      _pendingReply.future;
}

class _AnsweringAiChatClient extends Fake implements AiChatClient {
  List<ChatFact>? receivedFacts;

  @override
  Future<ChatReply> answer(
    String question, {
    required List<ChatFact> facts,
    bool allowToolCalls = false,
  }) {
    receivedFacts = facts;
    return Future.value(const ChatReply(text: 'Câu trả lời từ LLM'));
  }
}

class _PendingAiChatClient extends Fake implements AiChatClient {
  final _pendingReply = Completer<ChatReply>();

  void complete() => _pendingReply.complete(
    const ChatReply(text: 'Câu trả lời sau khi suy nghĩ'),
  );

  @override
  Future<ChatReply> answer(
    String question, {
    required List<ChatFact> facts,
    bool allowToolCalls = false,
  }) => _pendingReply.future;
}

class _ToolSelectingAiChatClient extends Fake implements AiChatClient {
  int calls = 0;
  List<ChatFact>? receivedFacts;
  bool? toolCallsAllowed;

  @override
  Future<ChatReply> answer(
    String question, {
    required List<ChatFact> facts,
    bool allowToolCalls = false,
  }) async {
    calls++;
    toolCallsAllowed = allowToolCalls;
    if (allowToolCalls) {
      return const ChatReply(
        text: 'Đang kiểm tra dữ liệu.',
        toolCall: ChatToolCall(name: 'get_cashflow_summary', period: 'current'),
      );
    }
    receivedFacts = facts;
    return const ChatReply(text: 'Chênh lệch là 1.575.003 đồng.');
  }
}

class _ToolExecutingLocalChatAssistant extends Fake
    implements LocalChatAssistant {
  @override
  Future<ChatReply> executeTool(ChatToolCall call, {DateTime? now}) async =>
      const ChatReply(
        text: 'Đã lấy dữ liệu.',
        facts: [
          ChatFact('income_total_minor_vnd', '6000000'),
          ChatFact('total_minor_vnd', '4424997'),
        ],
      );
}

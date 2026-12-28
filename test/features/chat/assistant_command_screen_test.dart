import 'package:drift/native.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/config/feature_flags.dart';
import 'package:hoadon_insight/core/database/app_database.dart';
import 'package:hoadon_insight/core/errors/app_exception.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/chat/data/assistant_command_client.dart';
import 'package:hoadon_insight/features/chat/domain/assistant_command.dart';
import 'package:hoadon_insight/features/chat/presentation/chat_screen.dart';
import 'package:hoadon_insight/features/debts/data/debt_repository.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart' show FunctionException;

class _Planner extends AssistantCommandClient {
  final List<AssistantCommand> commands = [];
  final List<AssistantCommand?> pendingSeen = [];
  final List<AssistantCommand?> lastSeen = [];
  Object? error;
  @override
  bool get isConfigured => true;
  @override
  Future<AssistantCommand> interpret(
    String text, {
    required List<CategoryEntity> categories,
    AssistantCommand? pending,
    AssistantCommand? last,
  }) async {
    pendingSeen.add(pending);
    lastSeen.add(last);
    if (error != null) throw error!;
    return commands.removeAt(0);
  }
}

void main() {
  const recorder = MethodChannel('com.llfbandit.record/messages');
  TestWidgetsFlutterBinding.ensureInitialized();
  late AppDatabase db;
  late ProviderContainer container;
  late _Planner planner;
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(recorder, (_) async => null);
    db = AppDatabase(NativeDatabase.memory());
    planner = _Planner();
    container = ProviderContainer(
      overrides: [
        databaseProvider.overrideWithValue(db),
        supabaseClientProvider.overrideWithValue(null),
        assistantCommandClientProvider.overrideWithValue(planner),
      ],
    );
  });
  tearDown(() async {
    container.dispose();
    await db.close();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(recorder, null);
  });
  Future<void> open(WidgetTester tester, {String language = 'vi'}) async {
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(
          locale: Locale(language),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: const ChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> send(WidgetTester tester, String text) async {
    await tester.enterText(find.byType(TextField), text);
    await tester.pump();
    await tester.tap(find.byIcon(Icons.send_rounded));
    await tester.pumpAndSettle();
  }

  testWidgets(
    'ambiguous debt asks, follow-up saves, correction updates same record',
    (tester) async {
      planner.commands.addAll([
        const AssistantCommand(
          kind: 'debt',
          personName: 'Nam',
          amountMinor: 500000,
        ),
        const AssistantCommand(
          kind: 'debt',
          personName: 'Nam',
          amountMinor: 500000,
          debtDirection: 'they_owe',
        ),
        const AssistantCommand(
          kind: 'debt',
          operation: 'update_last',
          personName: 'Nam',
          amountMinor: 600000,
          debtDirection: 'they_owe',
        ),
      ]);
      await open(tester);
      await send(tester, 'Ghi nợ Nam 500k');
      expect(find.text('Bạn nợ người đó hay người đó nợ bạn?'), findsOneWidget);
      expect(await container.read(debtRepositoryProvider).loadDebts(), isEmpty);
      await send(tester, 'Nam nợ tôi');
      expect(await container.read(debtRepositoryProvider).loadDebts(), isEmpty);
      await send(tester, 'Có');
      final first =
          (await container.read(debtRepositoryProvider).loadDebts()).single;
      expect(first.amountMinor, 500000);
      expect(planner.pendingSeen.last!.personName, 'Nam');
      await send(tester, 'Sửa khoản vừa ghi thành 600k');
      await send(tester, 'Có');
      final updated =
          (await container.read(debtRepositoryProvider).loadDebts()).single;
      expect(updated.id, first.id);
      expect(updated.amountMinor, 600000);
      expect(planner.lastSeen.last!.amountMinor, 500000);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
    },
  );
  testWidgets(
    'English UI returns English identity and refusal without model calls',
    (tester) async {
      await open(tester, language: 'en');
      await send(tester, 'Bạn là ai?');
      expect(
        find.text('I’m FinmiAI, your financial assistant.'),
        findsOneWidget,
      );
      await send(tester, 'Neural Network là gì');
      expect(
        find.textContaining('I can help with your finances'),
        findsOneWidget,
      );
      expect(planner.lastSeen, isEmpty);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
    },
  );
  testWidgets('cancel clears pending debt without writing', (tester) async {
    planner.commands.addAll([
      const AssistantCommand(kind: 'debt', amountMinor: 500000),
      const AssistantCommand(kind: 'cancel'),
    ]);
    await open(tester);
    await send(tester, 'Ghi nợ 500k');
    await send(tester, 'Hủy');
    expect(await container.read(debtRepositoryProvider).loadDebts(), isEmpty);
    expect(find.textContaining('Đã hủy yêu cầu'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });

  testWidgets('C7: a write waits for "có"; "không" discards it', (
    tester,
  ) async {
    const owe = AssistantCommand(
      kind: 'debt',
      personName: 'Nam',
      amountMinor: 500000,
      debtDirection: 'i_owe',
    );
    planner.commands.addAll([owe, owe]);
    final repo = container.read(debtRepositoryProvider);
    await open(tester);
    await send(tester, 'Tôi nợ Nam 500k');
    expect(find.textContaining('"có"'), findsOneWidget);
    expect(await repo.loadDebts(), isEmpty);
    await send(tester, 'Không');
    expect(find.textContaining('Đã hủy'), findsOneWidget);
    expect(await repo.loadDebts(), isEmpty);
    await send(tester, 'Tôi nợ Nam 500k');
    await send(tester, 'Có');
    expect((await repo.loadDebts()).single.amountMinor, 500000);
    // Confirming or cancelling never calls the model.
    expect(planner.lastSeen, hasLength(2));
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });

  testWidgets('C7: AI budget exceeded says so instead of "offline"', (
    tester,
  ) async {
    // What SupabaseFunctionClient throws for the server's 429 body.
    planner.error = NetworkException(
      'FinmiAI unavailable',
      cause: FunctionException(
        status: 429,
        details: {'code': 'AI_COST_BUDGET_EXCEEDED', 'message': 'x'},
      ),
    );
    await open(tester);
    await send(tester, 'Tôi nợ Nam 500k');
    expect(find.textContaining('hết lượt AI hôm nay'), findsOneWidget);
    expect(find.textContaining('kết nối'), findsNothing);
    expect(find.textContaining('Chưa xác nhận'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });

  // O1: B1 parses a simple entry on device and saves it through the same
  // AssistantActions; B0 still asks assistant_command.
  for (final optimized in [true, false]) {
    testWidgets(
      'simple expense entry, ${optimized ? 'B1 on device' : 'B0 via assistant_command'}',
      (tester) async {
        final scoped = ProviderContainer(
          parent: container,
          overrides: [
            featureFlagsProvider.overrideWith(
              (ref) async => optimized
                  ? const FeatureFlags(
                      aiOptimizations: {
                        AiOptimizationFlag.chatLocalRouter,
                        AiOptimizationFlag.chatMergeCalls,
                      },
                    )
                  : FeatureFlags.defaults,
            ),
          ],
        );
        addTearDown(scoped.dispose);
        if (!optimized) {
          planner.commands.add(
            AssistantCommand(
              kind: 'expense',
              amountMinor: 45000,
              date: DateTime.now(),
              description: 'ăn sáng',
            ),
          );
        }
        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: scoped,
            child: MaterialApp(
              locale: const Locale('vi'),
              supportedLocales: const [Locale('vi'), Locale('en')],
              localizationsDelegates: GlobalMaterialLocalizations.delegates,
              home: const ChatScreen(),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await send(tester, 'Chi 45k ăn sáng');
        expect(find.text("Xác nhận lưu"), findsOneWidget);
        if (optimized) {
          await tester.tap(find.text("Hủy"));
          await tester.pumpAndSettle();
          expect(find.text("Xác nhận lưu"), findsNothing);
          expect(find.textContaining("Đã hủy"), findsOneWidget);
          await send(tester, "Chi 45k ăn sáng");
        }
        await tester.tap(find.text("Xác nhận lưu"));
        await tester.pumpAndSettle();
        expect(find.text("Xác nhận lưu"), findsNothing);

        final saved = await tester.runAsync(
          () => scoped.read(invoiceRepositoryProvider).fetchInvoicePage(),
        );
        expect(saved!.items.single.totalMinor, 45000);
        expect(planner.lastSeen, optimized ? isEmpty : hasLength(1));
        await tester.pumpWidget(const SizedBox());
        await tester.pumpAndSettle();
      },
    );
  }
}

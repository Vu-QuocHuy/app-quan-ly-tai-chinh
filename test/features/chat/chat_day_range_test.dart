import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/database/app_database.dart';
import 'package:hoadon_insight/features/chat/domain/chat_routing_rules.dart';
import 'package:hoadon_insight/features/chat/domain/local_chat_assistant.dart';
import 'package:hoadon_insight/features/income/data/income_repository.dart';
import 'package:hoadon_insight/features/invoices/data/drift_invoice_repository.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  late AppDatabase database;
  late DriftInvoiceRepository repository;
  late IncomeRepository incomes;
  // A Friday; its week is Monday 30/11 to Sunday 6/12, across two months.
  final now = DateTime(2026, 12, 4, 15);

  Future<void> spend(
    String id,
    int amount,
    DateTime date, {
    String categoryId = 'food',
    InvoiceStatus status = InvoiceStatus.confirmed,
  }) => repository.saveInvoice(
    InvoiceEntity(
      id: id,
      sellerName: 'Cửa hàng $id',
      currencyCode: 'VND',
      subtotalMinor: amount,
      taxMinor: 0,
      totalMinor: amount,
      categoryId: categoryId,
      sourceType: InvoiceSourceType.manual,
      status: status,
      issuedAt: date,
      createdAt: now,
      updatedAt: now,
    ),
  );

  Future<String> ask(String question) async => (await LocalChatAssistant(
    repository,
    incomes,
  ).answer(question, now: now)).text;

  setUp(() async {
    database = AppDatabase(NativeDatabase.memory());
    repository = DriftInvoiceRepository(database);
    incomes = IncomeRepository(database);
    await spend('today', 35000, DateTime(2026, 12, 4));
    await spend('late', 5000, DateTime(2026, 12, 4, 23, 59));
    await spend(
      'draft',
      900000,
      DateTime(2026, 12, 4, 9),
      status: InvoiceStatus.needsReview,
    );
    await spend('yesterday', 60000, DateTime(2026, 12, 3, 12));
    await spend(
      'monday',
      200000,
      DateTime(2026, 11, 30),
      categoryId: 'transport',
    );
    await spend('lastSunday', 1000000, DateTime(2026, 11, 29, 23, 59));
    await spend('lastMonday', 3000000, DateTime(2026, 11, 23));
    await spend('older', 7000000, DateTime(2026, 11, 22, 23));
  });

  tearDown(() => database.close());

  test('spending totals follow the day or week asked for', () async {
    final today = await ask('Hôm nay tôi chi bao nhiêu?');
    expect(today, contains('40.000'));
    expect(today, contains('2 hóa đơn'));
    expect(today, contains('04/12/2026'));
    expect(await ask('hom qua toi chi bao nhieu'), contains('60.000'));
    final week = await ask('Tuần này tôi chi bao nhiêu?');
    expect(week, contains('300.000'));
    expect(week, contains('30/11/2026'));
    expect(week, contains('06/12/2026'));
    expect(await ask('Tuần trước tôi chi bao nhiêu?'), contains('4.000.000'));
  });

  test('categories follow the day or week asked for', () async {
    final food = await ask('Tuần này tôi chi bao nhiêu cho ăn uống?');
    expect(food, contains('Ăn uống'));
    expect(food, contains('100.000'));
    final top = await ask('Tuần này danh mục nào chi nhiều nhất?');
    expect(top, contains('200.000'));
    expect(top, isNot(contains('3.000.000')));
  });

  test('income follows the day asked for', () async {
    await incomes.save(
      500000,
      source: IncomeSource.manual,
      receivedAt: DateTime(2026, 12, 4),
    );
    await incomes.save(
      9000000,
      source: IncomeSource.manual,
      receivedAt: DateTime(2026, 12, 1),
    );
    final reply = await ask('Hôm nay tôi thu bao nhiêu?');
    expect(reply, contains('500.000'));
    expect(reply, contains('1 khoản thu'));
    expect(await ask('Tuần này tôi thu bao nhiêu?'), contains('9.500.000'));
  });

  test('an empty day says so instead of giving the month', () async {
    await database.delete(database.invoices).go();
    final reply = await ask('Hôm nay tôi chi bao nhiêu?');
    expect(reply, contains('Hôm nay'));
    expect(reply, contains('0 đ'));
  });

  test('month questions are unchanged', () async {
    expect(await ask('Tháng này tôi chi bao nhiêu?'), contains('100.000'));
    expect(
      await ask('Tháng này tính đến hôm nay tôi chi bao nhiêu?'),
      contains('Tháng 12/2026'),
    );
  });

  test('routing keeps supported periods local and refuses to guess', () {
    for (final (question, intent) in [
      ('Hôm nay tôi chi bao nhiêu?', LocalChatIntent.expenseTotal),
      ('Tuần trước tôi chi bao nhiêu?', LocalChatIntent.expenseTotal),
      ('Tuần này tôi chi bao nhiêu cho ăn uống?', LocalChatIntent.expenseTotal),
      ('Hôm nay tôi chi ở Highlands bao nhiêu?', LocalChatIntent.expenseTotal),
      ('Hôm nay tôi thu bao nhiêu?', LocalChatIntent.incomeTotal),
      ('Tuần này danh mục nào chi nhiều nhất?', LocalChatIntent.topCategory),
      ('Tháng này tôi chi bao nhiêu?', LocalChatIntent.expenseTotal),
      (
        'Tháng này tính đến hôm nay tôi chi bao nhiêu?',
        LocalChatIntent.expenseTotal,
      ),
    ]) {
      expect(ChatRoutingRules.localIntent(question), intent, reason: question);
    }
    for (final question in [
      'Năm nay tôi chi bao nhiêu?',
      '3 ngày qua tôi chi bao nhiêu?',
      'Ngày 5 tháng 12 tôi chi bao nhiêu?',
      'Cuối tuần tôi chi bao nhiêu?',
      'So sánh chi tiêu tuần này với tuần trước',
    ]) {
      expect(ChatRoutingRules.localIntent(question), isNull, reason: question);
    }
  });
}

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/database/app_database.dart';
import 'package:hoadon_insight/features/chat/domain/chat_routing_rules.dart';
import 'package:hoadon_insight/features/chat/domain/local_chat_assistant.dart';
import 'package:hoadon_insight/features/chat/domain/local_write_parser.dart';
import 'package:hoadon_insight/features/income/data/income_repository.dart';
import 'package:hoadon_insight/features/invoices/data/drift_invoice_repository.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  late AppDatabase database;
  late LocalChatAssistant assistant;
  final now = DateTime(2026, 12, 20, 10);

  setUp(() async {
    database = AppDatabase(NativeDatabase.memory());
    final repository = DriftInvoiceRepository(database);
    assistant = LocalChatAssistant(repository, IncomeRepository(database));
    Future<void> save(
      String id,
      String seller,
      int amount,
      String category,
      DateTime date, {
      InvoiceStatus status = InvoiceStatus.confirmed,
    }) => repository.saveInvoice(
      InvoiceEntity(
        id: id,
        sellerName: seller,
        currencyCode: 'VND',
        subtotalMinor: amount,
        taxMinor: 0,
        totalMinor: amount,
        categoryId: category,
        sourceType: InvoiceSourceType.manual,
        status: status,
        issuedAt: date,
        createdAt: date,
        updatedAt: date,
      ),
    );
    final month = DateTime(2026, 12, 10);
    await save('1', 'Nhà hàng A', 900000, 'food', month);
    // More rows than one search page (10).
    for (var i = 0; i < 12; i++) {
      await save('h$i', 'Highlands Coffee', 50000, 'food', month);
    }
    await save('2', 'Shop B', 250000, 'shopping', month);
    await save('3', 'Highlands Coffee', 70000, 'food', DateTime(2026, 11, 5));
    await save('4', 'Highlands Coffee', 30000, 'food', now);
    await save(
      '5',
      'Highlands Coffee',
      999000,
      'food',
      month,
      status: InvoiceStatus.needsReview,
    );
  });
  tearDown(() => database.close());

  for (final question in [
    'Tôi chi bao nhiêu cho cà phê tháng này?',
    'Hôm nay tôi chi bao nhiêu cho cà phê?',
    'Tháng này tôi tiêu bao nhiêu tiền cà phê?',
    'Tháng này tôi chi tiền điện bao nhiêu?',
    'Tháng này tôi chi ở đâu bao nhiêu?',
    'Tháng này tôi chi cho ăn uống và cà phê bao nhiêu?',
  ]) {
    test('goes to the LLM, not the month total: $question', () {
      expect(ChatRoutingRules.localIntent(question), isNull);
      expect(ChatRoutingRules.isReadOnlyQuestion(question), isTrue);
    });
  }

  for (final (question, amount) in [
    ('Tháng này tôi chi bao nhiêu cho mua sắm?', '250.000'),
    ('Tháng này tôi chi bao nhiêu cho ăn uống?', '1.530.000'),
    ('Tháng này chi cho ăn uống bao nhiêu?', '1.530.000'),
    ('Tháng 11 tôi chi bao nhiêu cho ăn uống?', '70.000'),
    ('Tháng trước tôi chi bao nhiêu cho mua sắm?', '0'),
    ('Tháng này tôi chi tại Highlands bao nhiêu?', '630.000'),
    ('Tôi chi bao nhiêu ở Highlands tháng này?', '630.000'),
    ('Tôi chi bao nhiêu tại Highlands tháng trước?', '70.000'),
    ('Hôm nay tôi chi bao nhiêu tại Highlands?', '30.000'),
    ('Tôi chi bao nhiêu ở Nhà hàng A tháng này?', '900.000'),
    ('Tôi đã chi ở Highlands bao nhiêu?', '700.000'),
    ('Tháng này tôi chi tại Starbucks bao nhiêu?', '0'),
  ]) {
    test('answers what was asked: $question', () async {
      expect(
        ChatRoutingRules.localIntent(question),
        LocalChatIntent.expenseTotal,
      );
      final text = (await assistant.answer(question, now: now)).text;
      expect(text, matches(RegExp('(^|[^\\d.])${RegExp.escape(amount)}\\s')));
      expect(text, isNot(contains('nhiều nhất')));
    });
  }

  for (final question in [
    'Tháng này tôi chi bao nhiêu?',
    'Tổng chi tháng 10/2026 là bao nhiêu?',
    'Tôi thường chi bao nhiêu tháng 8/2026?',
    'Cho tôi biết tháng này chi hết bao nhiêu tiền rồi',
  ]) {
    test('still a plain total: $question', () {
      expect(ChatRoutingRules.spendingTarget(question), isNull);
      expect(
        ChatRoutingRules.localIntent(question),
        LocalChatIntent.expenseTotal,
      );
    });
  }

  for (final entry in [
    'Ngày 5 mua sách 100k',
    'Hôm kia ăn phở hết 50k',
    'Mua áo 200k ngày 28/12',
    'Thứ hai mua sách 100k',
    'Tuần trước mua áo 200k',
  ]) {
    test('never saves another date as today: $entry', () {
      expect(LocalWriteParser.parse(entry, now: now), isNull);
    });
  }

  test('today and yesterday are still saved on device', () {
    expect(
      LocalWriteParser.parse('Hôm qua ăn phở hết 50k', now: now)?.date,
      DateTime(2026, 12, 19),
    );
    expect(
      LocalWriteParser.parse('Thu hai trăm nghìn', now: now)?.kind,
      'income',
    );
  });
}

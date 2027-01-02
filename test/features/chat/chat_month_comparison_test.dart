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
  late LocalChatAssistant assistant;
  final now = DateTime(2027, 1, 2, 10);

  // Every month has a different total, so a shifted month cannot pass.
  const totals = {10: 1000000, 11: 2000000, 12: 4000000, 1: 5000000};

  setUp(() async {
    database = AppDatabase(NativeDatabase.memory());
    final repository = DriftInvoiceRepository(database);
    assistant = LocalChatAssistant(repository, IncomeRepository(database));
    for (final MapEntry(key: month, value: amount) in totals.entries) {
      final date = DateTime(month == 1 ? 2027 : 2026, month);
      await repository.saveInvoice(
        InvoiceEntity(
          id: 'm$month',
          sellerName: 'Cửa hàng $month',
          currencyCode: 'VND',
          subtotalMinor: amount,
          taxMinor: 0,
          totalMinor: amount,
          categoryId: 'food',
          sourceType: InvoiceSourceType.manual,
          status: InvoiceStatus.confirmed,
          issuedAt: date,
          createdAt: date,
          updatedAt: date,
        ),
      );
    }
  });

  tearDown(() => database.close());

  Future<String> ask(String question) async =>
      (await assistant.answer(question, now: now)).text;

  for (final question in [
    'So sánh chi tiêu tháng này với tháng trước',
    'So sánh chi tiêu với tháng trước',
    'so sanh chi tieu voi thang truoc',
    'So sánh chi tiêu tháng trước với tháng này',
    'Chi tiêu tăng hay giảm so với tháng trước?',
    'Chi tiêu tháng này có nhiều hơn tháng trước không?',
  ]) {
    test('compares this month with last month: $question', () async {
      final text = await ask(question);
      expect(text, contains('Tháng 01/2027'));
      expect(text, contains('5.000.000'));
      expect(text, contains('4.000.000'));
      expect(text, contains('tăng 25.0%'));
    });
  }

  test('a named month is compared with the month before it', () async {
    final text = await ask('So sánh chi tiêu tháng 11/2026 với tháng trước');
    expect(text, contains('Tháng 11/2026'));
    expect(text, contains('2.000.000'));
    expect(text, contains('1.000.000'));
  });

  test('last month itself can still be compared with the one before', () async {
    final text = await ask('So sánh tháng trước với tháng trước nữa');
    expect(text, contains('Tháng 12/2026'));
    expect(text, contains('4.000.000'));
    expect(text, contains('2.000.000'));
  });

  test('a plain question about last month still means last month', () async {
    final text = await ask('Tháng trước tôi chi bao nhiêu?');
    expect(text, contains('Tháng 12/2026'));
    expect(text, contains('4.000.000'));
  });

  for (final question in [
    'Tổng chi tháng 10/2026 là bao nhiêu?',
    'Tháng 10 tôi đã chi bao nhiêu?',
  ]) {
    test('finds last year\'s month after New Year: $question', () async {
      final text = await ask(question);
      expect(text, contains('Tháng 10/2026'));
      expect(text, contains('1.000.000'));
    });
  }

  test('preloaded data uses the same month', () {
    String period(String question) =>
        ChatRoutingRules.periodFor(question, now: now);
    expect(period('Tại sao tháng này chi nhiều hơn tháng trước?'), 'current');
    expect(period('Vì sao chi tiêu tăng so với tháng trước?'), 'current');
    expect(period('Tại sao tháng trước chi nhiều?'), '2026-12');
    expect(period('Vì sao tháng 10 tôi chi nhiều?'), '2026-10');
    expect(
      period('Vì sao tháng 11/2026 chi nhiều hơn tháng trước?'),
      '2026-11',
    );
  });
}

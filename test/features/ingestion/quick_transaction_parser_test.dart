import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/domain/quick_transaction_parser.dart';

void main() {
  test('parses whole dong and yesterday expense', () {
    final result = QuickTransactionParser.parse(
      'Ăn trưa 35k hôm qua',
      now: DateTime(2026, 10, 20),
    );
    expect(result.amountMinor, 35000);
    expect(result.isIncome, false);
    expect(result.date, DateTime(2026, 10, 19));
  });

  test('parses income with fractional million into whole dong', () {
    final result = QuickTransactionParser.parse('Nhận lương 12,5 triệu');
    expect(result.amountMinor, 12500000);
    expect(result.isIncome, true);
  });

  test('rejects missing and zero amounts', () {
    expect(
      () => QuickTransactionParser.parse('Ăn trưa'),
      throwsFormatException,
    );
    expect(
      () => QuickTransactionParser.parse('Ăn trưa 0đ'),
      throwsFormatException,
    );
    expect(
      () => QuickTransactionParser.parse('Ăn trưa 1,5đ'),
      throwsFormatException,
    );
  });

  test('a short tail after a scale is a fraction of it (PR #16 review)', () {
    const cases = {
      'Chi 1tr2 ăn': 1200000,
      'Chi 2tr500 tiền nhà': 2500000,
      'Chi 1 triệu 2 tiền nhà': 1200000,
      'Chi 5k2 gửi xe': 5200,
      'Chi 1 triệu 200 nghìn tiền nhà': 1200000,
      // A spaced number after "k" is a count, not part of the amount.
      'Chi 45k 3 ly cà phê': 45000,
      'Chi năm triệu hai mua laptop': 5200000,
      'Chi hai triệu ba trăm tiền nhà': 2300000,
      'Chi một triệu hai trăm tiền nhà': 1200000,
      'Chi năm nghìn hai gửi xe': 5200,
    };
    for (final MapEntry(key: text, value: amount) in cases.entries) {
      expect(
        QuickTransactionParser.parse(text).amountMinor,
        amount,
        reason: text,
      );
      expect(QuickTransactionParser.amountCount(text), 1, reason: text);
    }
    expect(
      QuickTransactionParser.parse('Chi 1 triệu 200 nghìn tiền nhà').title,
      isNot(contains('nghìn')),
    );
  });

  test('accented words are not income markers (PR #16 review)', () {
    for (final text in [
      'Mua thuốc 50k',
      'Mua thuế xe 2 triệu',
      'Thuê xe 300k',
    ]) {
      expect(
        QuickTransactionParser.parse(text).isIncome,
        isFalse,
        reason: text,
      );
    }
    for (final text in ['Thu 50k bán đồ cũ', 'Nhận 2 triệu', 'Lương 10tr']) {
      expect(QuickTransactionParser.parse(text).isIncome, isTrue, reason: text);
    }
  });
}

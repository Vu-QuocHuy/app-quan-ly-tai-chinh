import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/chat/domain/local_write_parser.dart';
import 'package:hoadon_insight/features/ingestion/domain/quick_transaction_parser.dart';
import 'package:hoadon_insight/features/ingestion/domain/vietnamese_number_words.dart';

void main() {
  final now = DateTime(2026, 12, 18, 9);

  test('simple expense and income entries are parsed on device', () {
    final cases = <String, (String, int, String, String?, int)>{
      // text: (kind, amount, description, category, day)
      'Hôm nay ăn trưa hết 35k': ('expense', 35000, 'ăn trưa', 'food', 18),
      'Ghi chi 120k tiền xăng': (
        'expense',
        120000,
        'tiền xăng',
        'transport',
        18,
      ),
      'Thu lương 10 triệu hôm nay': ('income', 10000000, 'lương', null, 18),
      'Record lunch, 35,000 VND today': ('expense', 35000, 'lunch', 'food', 18),
      'Chi 45k ăn sáng': ('expense', 45000, 'ăn sáng', 'food', 18),
      'Mua xăng 80 nghìn': ('expense', 80000, 'Mua xăng', 'transport', 18),
      'Thêm khoản chi tiền điện 650k': (
        'expense',
        650000,
        'tiền điện',
        'utilities',
        18,
      ),
      'Ghi nhận thu nhập 5 triệu từ freelance': (
        'income',
        5000000,
        'freelance',
        null,
        18,
      ),
      'Hôm qua đi siêu thị hết 320.000đ': (
        'expense',
        320000,
        'đi siêu thị',
        'food',
        17,
      ),
      'Nhập hóa đơn tiền nước 150k': (
        'expense',
        150000,
        'hóa đơn tiền nước',
        'utilities',
        18,
      ),
      'Spent 60k on taxi': ('expense', 60000, 'taxi', 'transport', 18),
      'Add income 3 million bonus': ('income', 3000000, 'bonus', null, 18),
      'Chi ba mươi lăm nghìn cà phê': ('expense', 35000, 'cà phê', 'food', 18),
    };
    for (final MapEntry(key: text, value: want) in cases.entries) {
      final command = LocalWriteParser.parse(text, now: now);
      expect(command, isNotNull, reason: text);
      expect(command!.kind, want.$1, reason: text);
      expect(command.amountMinor, want.$2, reason: text);
      expect(command.description, want.$3, reason: text);
      expect(command.categoryId, want.$4, reason: text);
      expect(command.date, DateTime(2026, 12, want.$5), reason: text);
      expect(command.operation, 'create', reason: text);
    }
  });

  test('anything beyond a simple entry stays with the LLM', () {
    for (final text in [
      'Tôi vay Nam 500k',
      'Tôi cho Nam vay 500k',
      'Đặt ngân sách ăn uống 3 triệu',
      'Tạo lịch thu lương 10 triệu hàng tháng bắt đầu ngày 05/11/2026',
      'Lan trả tôi 200k',
      'Tôi trả nợ anh Minh 1 triệu',
      'Xóa giao dịch cà phê hôm nay',
      'Sửa khoản ăn trưa thành 50k',
      'Cập nhật ngân sách mua sắm 2 triệu',
      'Chuyển 300k vào quỹ nhóm',
      'Đặt lịch nhắc đóng học phí ngày 10',
      'Hủy lệnh vừa rồi',
      'Tháng này tôi chi bao nhiêu?',
      'Ăn trưa 35k và cà phê 20k',
      'Thu 2 triệu rồi chi 500k',
      'Ăn trưa hôm nay',
    ]) {
      expect(LocalWriteParser.parse(text, now: now), isNull, reason: text);
    }
  });

  test('amounts written in Vietnamese words', () {
    final cases = {
      'ba mươi lăm nghìn': 35000,
      'mười lăm nghìn': 15000,
      'hai mươi tư nghìn': 24000,
      'hai trăm năm mươi ngàn': 250000,
      'một trăm linh năm nghìn': 105000,
      'một triệu rưỡi': 1500000,
      'một triệu hai trăm nghìn': 1200000,
      'năm trăm đồng': 500,
    };
    for (final MapEntry(key: words, value: amount) in cases.entries) {
      expect(
        QuickTransactionParser.parse('Chi $words ăn sáng').amountMinor,
        amount,
        reason: words,
      );
    }
    // Digit words that are not amounts stay as they are.
    for (final text in ['năm nay', 'sau đó', 'thu nhập từ freelance']) {
      expect(VietnameseNumberWords.replaceWithDigits(text), text);
    }
  });

  test('a question that quotes an amount is not saved (PR #16 review)', () {
    for (final text in [
      'Ăn sáng 45k hôm qua có đắt không',
      'Chi 200k ăn tối vậy là nhiều à',
    ]) {
      expect(LocalWriteParser.parse(text), isNull, reason: text);
    }
  });
}

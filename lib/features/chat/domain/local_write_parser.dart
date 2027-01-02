import '../../ingestion/domain/merchant_category_classifier.dart';
import '../../ingestion/domain/quick_transaction_parser.dart';
import 'assistant_command.dart';
import 'chat_routing_rules.dart';

/// O1: turns a simple "add an expense / income" sentence into the same
/// [AssistantCommand] that `assistant_command` would return, without an LLM
/// call. Examples: "Chi 45k ăn sáng", "Hôm qua đi siêu thị hết 320.000đ",
/// "Thu lương 10 triệu hôm nay", "Spent 60k on taxi".
///
/// Anything else returns `null` and keeps going to the LLM: debts, budgets,
/// schedules, groups and funds, edits, deletes, transfers, questions, more
/// than one amount, or a sentence that reads as both income and expense.
abstract final class LocalWriteParser {
  static const _notSimple = [
    ' vay ',
    ' no ',
    ' tra ',
    ' owe ',
    ' lend ',
    ' lent ',
    ' borrow ',
    ' ngan sach ',
    ' han muc ',
    ' budget ',
    ' hang thang ',
    ' moi thang ',
    ' hang tuan ',
    ' dinh ky ',
    ' lich ',
    ' nhac ',
    ' monthly ',
    ' weekly ',
    ' quy ',
    ' nhom ',
    ' chia ',
    ' group ',
    ' fund ',
    ' xoa ',
    ' sua ',
    ' cap nhat ',
    ' huy ',
    ' doi ',
    ' thanh ',
    ' delete ',
    ' edit ',
    ' update ',
    ' cancel ',
    ' chuyen ',
    ' transfer ',
    ' hoan tien ',
    ' refund ',
  ];

  // Only today and yesterday are read on device; any other date needs the LLM.
  static final _otherDate = RegExp(
    r'(?<![\p{L}\d])(ngày\s+\d|ngày (mai|kia|mốt)|hôm (kia|trước|nọ)|'
    r'(tuần|tháng) (trước|qua|sau)|'
    r'thứ\s+(\d|hai|ba|tư|năm|sáu|bảy)|chủ nhật)|'
    r'(?<!\d)\d{1,2}[/-]\d{1,2}(?!\d)|'
    r'(?<![\p{L}\d])(ngay \d|hom kia|hom truoc|tuan truoc|thang truoc)',
    caseSensitive: false,
    unicode: true,
  );

  static const _incomeMarkers = [
    ' thu ',
    ' luong ',
    ' thuong ',
    ' income ',
    ' salary ',
    ' bonus ',
    ' earned ',
    ' received ',
  ];

  static const _expenseMarkers = [
    ' chi ',
    ' het ',
    ' mua ',
    ' tieu ',
    ' tra tien ',
    ' an ',
    ' uong ',
    ' spent ',
    ' paid ',
    ' bought ',
    ' expense ',
    ' lunch ',
    ' dinner ',
    ' breakfast ',
  ];

  // Command words removed from the start of the description.
  static final _leading = RegExp(
    r'^(ghi nhận|ghi lại|ghi|thêm|nhập|record|add|log|chi|thu)\s+',
    caseSensitive: false,
    unicode: true,
  );

  // Filler removed anywhere. Lookarounds, not \b: \b treats "ừ" in "từ" as
  // a non-word character.
  static final _filler = RegExp(
    r'(?<![\p{L}\d])(khoản chi|khoản thu|thu nhập|an expense of|an income of|income|'
    r'expense|hôm nay|hôm qua|today|yesterday|hết|spent|on|for|từ)'
    r'(?![\p{L}\d])',
    caseSensitive: false,
    unicode: true,
  );

  // Everyday words the shared merchant rules do not know.
  static const _chatCategories = <(String, List<String>)>[
    (
      'food',
      [
        'an sang',
        'an trua',
        'an toi',
        'com',
        'ca phe',
        'sieu thi',
        'di cho',
        'lunch',
        'dinner',
        'breakfast',
      ],
    ),
    ('transport', ['xang', 'xe', 'taxi', 'grab', 'gui xe']),
    ('utilities', ['tien dien', 'tien nuoc', 'internet', 'wifi']),
  ];

  static AssistantCommand? parse(String text, {DateTime? now}) {
    final padded = ' ${ChatRoutingRules.normalize(text)} ';
    if (padded.trim().isEmpty ||
        text.trim().endsWith('?') ||
        ChatRoutingRules.questionEnding.hasMatch(padded)) {
      return null;
    }
    if (ChatRoutingRules.isReadOnlyQuestion(text)) return null;
    if (_notSimple.any(padded.contains)) return null;
    if (_otherDate.hasMatch(text)) return null;
    // "thu nhập" folds to "thu nhap"; it is income, not "nhập" (enter).
    final income = _incomeMarkers.any(padded.contains);
    final expense = _expenseMarkers.any(
      padded.replaceAll(' ghi chi ', ' chi ').contains,
    );
    final isEntry =
        income ||
        expense ||
        RegExp(r'^ (ghi|them|nhap|record|add|log) ').hasMatch(padded);
    if (!isEntry || (income && expense)) return null;
    if (QuickTransactionParser.amountCount(text) != 1) return null;

    final QuickTransaction parsed;
    try {
      parsed = QuickTransactionParser.parse(text, now: now);
    } on FormatException {
      return null;
    }
    final reference = now ?? DateTime.now();
    final day = padded.contains(' hom qua ') || padded.contains(' yesterday ')
        ? DateTime(reference.year, reference.month, reference.day - 1)
        : DateTime(reference.year, reference.month, reference.day);
    var description = parsed.title
        .replaceAll(_filler, ' ')
        .replaceAll(RegExp(r'[\s,.;:]+'), ' ')
        .trim();
    for (var i = 0; i < 2; i++) {
      description = description.replaceFirst(_leading, '').trim();
    }
    return AssistantCommand(
      kind: income ? 'income' : 'expense',
      amountMinor: parsed.amountMinor,
      date: day,
      description: description,
      categoryId: income ? null : _category(description),
    );
  }

  static String? _category(String description) {
    final folded = ' ${ChatRoutingRules.normalize(description)} ';
    for (final (id, words) in _chatCategories) {
      if (words.any((word) => folded.contains(' $word '))) return id;
    }
    return const MerchantCategoryClassifier().classify(description);
  }
}

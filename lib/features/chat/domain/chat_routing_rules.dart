import '../../ingestion/domain/quick_transaction_parser.dart';
import 'chat_day_range.dart';
import 'chat_models.dart';

/// Standard lookups that [LocalChatAssistant] (or the local debt reader) can
/// answer exactly from on-device SQLite, without any LLM call (H3).
enum LocalChatIntent {
  expenseTotal,
  incomeTotal,
  budget,
  debt,
  topCategory,
  comparison,
  forecast,
  recurring,
  anomaly,
  recentInvoices,
  scenario,
}

/// Deterministic, client-side routing rules for the chatbot.
///
/// Every rule is deliberately conservative: when in doubt the caller falls
/// back to the previous (LLM) path, so a write command is never answered as a
/// question and an analytical question is never answered with a canned number.
abstract final class ChatRoutingRules {
  /// Tools the `chat` action accepts (mirrors `answerChat` on the server).
  static const supportedTools = {
    'get_cashflow_summary',
    'get_expense_summary',
    'get_income_summary',
    'get_budget_status',
    'get_spending_insights',
    'get_recent_invoices',
    'get_debt_summary',
    'get_recurring_schedules',
    'get_group_summary',
  };

  // Questions that need reasoning/explanation rather than a lookup.
  static const _analyticMarkers = [
    ' tai sao ',
    ' vi sao ',
    ' goi y ',
    ' tu van ',
    ' phan tich ',
    ' danh gia ',
    ' lam sao ',
    ' lam the nao ',
    ' the nao ',
    ' cach ',
    ' meo ',
    ' ke hoach ',
    ' giai thich ',
    ' nen ',
    ' khuyen ',
    ' y kien ',
    ' thang nao ',
    ' ngay nao ',
    ' khi nao ',
    ' chenh lech ',
    ' va ',
    ' why ',
    ' how can ',
    ' should ',
    ' advice ',
  ];

  // Anything that may ask the assistant to change data.
  static const _writeMarkers = [
    ' ghi ',
    ' them ',
    ' tao ',
    ' luu ',
    ' xoa ',
    ' sua ',
    ' cap nhat ',
    ' dat ngan sach ',
    ' dat han muc ',
    ' dat lich ',
    ' nhac toi ',
    ' cho vay ',
    ' tra no ',
    ' gop ',
    ' chuyen ',
    ' huy ',
    ' nhap ',
    ' thanh toan ',
    ' dong tien ',
    ' nop ',
    ' hoan tien ',
    ' tra lai ',
    ' add ',
    ' record ',
    ' log ',
    ' create ',
    ' save ',
    ' delete ',
    ' remove ',
    ' update ',
    ' set ',
    ' paid ',
    ' spent ',
    ' bought ',
    ' lent ',
    ' borrowed ',
    ' cancel ',
  ];

  static const _questionMarkers = [
    ' bao nhieu ',
    ' nhieu nhat ',
    ' it nhat ',
    ' lon nhat ',
    ' nao ',
    ' gi ',
    ' sao ',
    ' ai ',
    ' o dau ',
    ' liet ke ',
    ' xem ',
    ' cho toi biet ',
    ' tom tat ',
    ' tong ket ',
    ' so sanh ',
    ' du bao ',
    ' con lai ',
    ' how much ',
    ' how many ',
    ' what ',
    ' which ',
    ' who ',
    ' show ',
    ' list ',
  ];

  // Runs on normalized text ("500.000đ" → "500 000d"). Years such as
  // "tháng 8/2026" must not count as an amount, hence \d{5,} for bare numbers.
  static final _amountPattern = RegExp(
    r'\d+\s*(?:k|nghin|ngan|trieu|tr|dong|d|vnd)\b|\d{5,}|\b\d{1,3}(?: \d{3})+\b',
  );

  /// Write verbs in [padded] (normalized, space padded). Without diacritics
  /// the income word "thu nhập" contains "nhap" (nhập = enter a record), so
  /// it is masked first; a real "nhập ..." command still matches.
  static bool _hasWriteMarker(String padded) {
    final masked = padded.replaceAll(' thu nhap ', ' thunhap ');
    return _writeMarkers.any(masked.contains);
  }

  /// Advice or analysis requests: read-only even without "?" and even when
  /// they quote an amount ("Tôi chi 35k cà phê là nhiều hay ít?").
  static const _adviceMarkers = [
    ' goi y ',
    ' phan tich ',
    ' danh gia ',
    ' lam the nao ',
    ' lam sao ',
    ' co nen ',
    ' tu van ',
    ' nhieu hay it ',
    ' hop ly khong ',
    ' how can ',
    ' how do ',
    ' should i ',
    ' what should ',
    ' why ',
  ];

  /// A sentence that starts with one of these is an instruction, whatever
  /// else it contains ("Ghi nhận giúp tôi tháng này chi bao nhiêu").
  static const _imperativeStarts = [
    ' ghi ',
    ' them ',
    ' tao ',
    ' luu ',
    ' xoa ',
    ' sua ',
    ' cap nhat ',
    ' dat ',
    ' huy ',
    ' nhap ',
    ' nhac ',
    ' gop ',
    ' record ',
    ' add ',
    ' log ',
    ' create ',
    ' save ',
    ' delete ',
    ' remove ',
    ' update ',
    ' set ',
    ' cancel ',
  ];

  static bool _startsImperative(String padded) =>
      _imperativeStarts.any(padded.startsWith);

  /// `true` for advice / analysis requests ([_adviceMarkers]).
  static bool isAdviceQuestion(String question) {
    final padded = ' ${normalize(question)} ';
    return !_startsImperative(padded) && _adviceMarkers.any(padded.contains);
  }

  /// H2: `true` when [question] is a read-only question, so the
  /// `assistant_command` interpretation call can be skipped safely.
  ///
  /// Without diacritics some nouns look like write verbs: "mua sữa" →
  /// "sua" (sửa = edit), "chuyển khoản" → "chuyen", "nhập bao nhiêu hóa
  /// đơn" → "nhap". A sentence that asks for an amount ("bao nhiêu") or a
  /// yes/no ("…chưa?") and quotes no amount is a question unless it starts
  /// with an instruction.
  static bool isReadOnlyQuestion(String question) {
    // Spoken amounts ("hai mươi nghìn") count as amounts too.
    final padded =
        ' ${normalize(QuickTransactionParser.expandAmounts(question))} ';
    if (padded.trim().isEmpty) return false;
    final imperative = _startsImperative(padded);
    if (!imperative && _adviceMarkers.any(padded.contains)) return true;
    final asksAmount = padded.contains(' bao nhieu ');
    final asksYesNo =
        question.trim().endsWith('?') &&
        RegExp(r' (chua|khong) $').hasMatch(padded);
    if (!imperative &&
        (asksAmount || asksYesNo) &&
        !_amountPattern.hasMatch(padded)) {
      return true;
    }
    if (_hasWriteMarker(padded)) return false;
    if (_amountPattern.hasMatch(padded)) return false;
    final endsAsQuestion =
        question.trim().endsWith('?') || questionEnding.hasMatch(padded);
    return endsAsQuestion || _questionMarkers.any(padded.contains);
  }

  /// H3: the local intent for a standard lookup, or `null` when the question
  /// must go to the LLM. Vietnamese only — local answers are Vietnamese.
  static LocalChatIntent? localIntent(String question) {
    final intent = _monthIntent(question);
    const periodBound = {
      LocalChatIntent.expenseTotal,
      LocalChatIntent.incomeTotal,
      LocalChatIntent.topCategory,
      LocalChatIntent.comparison,
      LocalChatIntent.forecast,
      LocalChatIntent.anomaly,
    };
    if (!periodBound.contains(intent)) return intent;
    if (intent == LocalChatIntent.expenseTotal) {
      // Only a category or a shop has its own total on the device.
      final target = spendingTarget(question);
      if (target != null &&
          !target.isPlace &&
          !_localCategories.contains(target.name)) {
        return null;
      }
    }
    // Never answer a day, week or year question with a month total.
    final normalized = normalize(question);
    if (ChatDayRange.isUnsupported(normalized)) return null;
    if (ChatDayRange.from(normalized, DateTime.now()) == null) return intent;
    final totals =
        intent == LocalChatIntent.expenseTotal ||
        intent == LocalChatIntent.incomeTotal ||
        intent == LocalChatIntent.topCategory;
    final namesPlace =
        RegExp(r'\b(chi|tieu|mua) (tai|o|cho)\b').hasMatch(normalized) &&
        !RegExp(r'\bcho (an uong|mua sam)\b').hasMatch(normalized);
    // [spendingTarget] has already checked expenses.
    return totals && (!namesPlace || intent == LocalChatIntent.expenseTotal)
        ? intent
        : null;
  }

  static const _localCategories = {
    'an uong',
    'mua sam',
    'tien ich',
    'y te',
    'giao duc',
    'giai tri',
  };

  // Words of a plain "how much did I spend" question.
  static final _totalWords = RegExp(
    r'\b(hom nay|hom qua|(?:thang|tuan) (?:nay|truoc|qua)|'
    r'thang \d{1,2}(?: \d{4})?|tat ca|tong cong|bao nhieu|cho toi biet|'
    r'cho toi hoi|chi tieu|tieu xai|khoan chi|so tien|toi|minh|da|dang|chi|'
    r'tieu|xai|mua(?! sam)|tong|het|la|cua|trong|vao|roi|vay|nhe|nhi|a|the|khoan|'
    r'tien(?! ich)|duoc|nhung|cac|thuong|ve|danh muc|tinh|den|nay|gio|moi|co|dong)\b',
  );

  /// What an expense question asks about besides the period, normalized:
  /// "Tôi chi bao nhiêu cho cà phê tháng này?" → "ca phe", "… tại
  /// Highlands" → a place. `null` when it asks for the whole total.
  static ({String name, bool isPlace})? spendingTarget(String question) {
    final normalized = normalize(question);
    final place = RegExp(
      r'\b(?:tai|o) (.+)$',
    ).firstMatch(normalized)?.group(1)!.replaceFirst(_afterPlace, '').trim();
    if (place != null &&
        place.isNotEmpty &&
        !RegExp(r'^dau$|\bnao\b').hasMatch(place)) {
      return (name: place, isPlace: true);
    }
    final name = normalized
        .replaceAll(_totalWords, ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim()
        .replaceFirst(RegExp(r'^cho\b'), '')
        .trim();
    return name.isEmpty ? null : (name: name, isPlace: false);
  }

  // Ends a shop name: "Highlands tháng này hết bao nhiêu".
  static final _afterPlace = RegExp(
    r'\b(bao nhieu|het|tong|trong|la|roi|vay|hom nay|hom qua|'
    r'(?:thang|tuan) (?:nay|truoc|qua|\d)).*$',
  );

  static LocalChatIntent? _monthIntent(String question) {
    final normalized = normalize(
      QuickTransactionParser.expandAmounts(question),
    );
    if (normalized.isEmpty || normalized.length > 160) return null;
    final padded = ' $normalized ';

    final isScenario =
        padded.contains(' neu ') &&
        (padded.contains(' giam chi ') ||
            padded.contains(' tang thu ') ||
            padded.contains(' tiet kiem ')) &&
        RegExp(r'\d').hasMatch(padded);
    if (isScenario) return LocalChatIntent.scenario;

    if (_analyticMarkers.any(padded.contains)) return null;
    if (_hasWriteMarker(padded)) return null;
    if (_amountPattern.hasMatch(padded)) return null;

    bool has(String phrase) => padded.contains(' $phrase ');
    final mentionsIncome = RegExp(
      r' (thu nhap|khoan thu|tong thu|da thu|tien thu|nguon thu|nhan duoc|luong|tien thuong|thu) ',
    ).hasMatch(padded);
    final mentionsExpense =
        has('chi') || has('chi tieu') || has('tieu') || has('tieu xai');
    final asksAmount =
        has('bao nhieu') || has('tong') || has('het') || has('tong cong');

    if (has('no') ||
        has('cong no') ||
        has('vay') ||
        has('khoan no') ||
        has('ai no')) {
      final debtQuestion =
          has('dang no') ||
          has('no ai') ||
          has('ai no') ||
          has('khoan no') ||
          has('cong no') ||
          has('con no') ||
          has('tong no') ||
          has('no bao nhieu');
      return debtQuestion ? LocalChatIntent.debt : null;
    }
    if (has('ngan sach') || has('han muc')) return LocalChatIntent.budget;
    if (has('dinh ky')) {
      // "lịch định kỳ"/"nhắc" means configured schedules → LLM + schedule tool.
      return has('lich') || has('nhac') ? null : LocalChatIntent.recurring;
    }
    if (has('du bao') || has('cuoi thang')) return LocalChatIntent.forecast;
    if (has('bat thuong')) return LocalChatIntent.anomaly;
    if (has('hoa don') && (has('gan day') || has('moi nhat'))) {
      return LocalChatIntent.recentInvoices;
    }
    if (mentionsIncome && mentionsExpense) return null;
    if (has('so sanh')) {
      return mentionsExpense ? LocalChatIntent.comparison : null;
    }
    if (has('danh muc') && (has('nhieu nhat') || has('lon nhat'))) {
      return mentionsIncome ? null : LocalChatIntent.topCategory;
    }
    if (mentionsIncome && asksAmount) return LocalChatIntent.incomeTotal;
    if (mentionsExpense && asksAmount) return LocalChatIntent.expenseTotal;
    return null;
  }

  /// H4: local read-only tools whose FACTS should be attached to the first
  /// `chat` call. Returns at most two tools; empty means "let the LLM choose".
  static List<ChatToolCall> guessTools(String question, {DateTime? now}) {
    final padded = ' ${normalize(question)} ';
    bool has(String phrase) => padded.contains(' $phrase ');
    final period = periodFor(question, now: now);
    final names = <String>[];
    void add(String name) {
      if (!names.contains(name)) names.add(name);
    }

    final mentionsIncome = RegExp(
      r' (thu nhap|khoan thu|tong thu|da thu|tien thu|nguon thu|nhan duoc|luong|tien thuong|thu|income|earn|earned|salary) ',
    ).hasMatch(padded);
    final mentionsExpense =
        has('chi') ||
        has('chi tieu') ||
        has('tieu') ||
        has('danh muc') ||
        has('mua sam') ||
        has('an uong') ||
        has('spend') ||
        has('spent') ||
        has('spending') ||
        has('expense') ||
        has('expenses');

    if (has('no') ||
        has('cong no') ||
        has('vay') ||
        has('debt') ||
        has('owe')) {
      add('get_debt_summary');
    }
    if ((has('lich') || has('nhac')) && (has('dinh ky') || has('hang thang'))) {
      add('get_recurring_schedules');
    }
    if (has('nhom') || has('quy nhom') || has('group')) {
      add('get_group_summary');
    }
    if (has('ngan sach') || has('han muc') || has('budget')) {
      add('get_budget_status');
    }
    if (has('dinh ky') ||
        has('bat thuong') ||
        has('du bao') ||
        has('lap lai') ||
        has('xu huong') ||
        has('forecast') ||
        has('recurring') ||
        has('unusual')) {
      add('get_spending_insights');
    }
    if ((has('hoa don') || has('invoice') || has('invoices')) &&
        (has('gan day') ||
            has('moi nhat') ||
            has('liet ke') ||
            has('recent'))) {
      add('get_recent_invoices');
    }
    if ((mentionsIncome && mentionsExpense) ||
        has('chenh lech') ||
        has('tiet kiem') ||
        has('dong tien') ||
        has('savings') ||
        has('cashflow')) {
      add('get_cashflow_summary');
    } else if (mentionsIncome) {
      add('get_income_summary');
    } else if (mentionsExpense) {
      add('get_expense_summary');
    }
    return [
      for (final name in names.take(2))
        ChatToolCall(name: name, period: period),
    ];
  }

  /// Whether "tháng trước" is only the baseline of a comparison, as in "so với
  /// tháng trước", so the month asked about is this one or a named one.
  /// Expects text without diacritics.
  static bool lastMonthIsBaseline(String normalized) {
    if (!normalized.contains('thang truoc') ||
        RegExp(r'thang truoc (nua|do)\b').hasMatch(normalized)) {
      return false;
    }
    return normalized.contains('thang nay') ||
        RegExp(
          r'\b(voi|hon)\s+(\w+\s+){0,2}thang truoc',
        ).hasMatch(normalized) ||
        (normalized.contains('so sanh') && !normalized.contains(' voi '));
  }

  /// The latest such month when no year is given: in January, "tháng 10" is
  /// last October, not one that has no data yet.
  static DateTime namedMonth(int month, int? year, DateTime reference) =>
      DateTime(
        year ?? (month > reference.month ? reference.year - 1 : reference.year),
        month,
      );

  /// `current` or `YYYY-MM` derived from "tháng trước" / "tháng 8/2026".
  static String periodFor(String question, {DateTime? now}) {
    final reference = now ?? DateTime.now();
    final normalized = normalize(question);
    DateTime? month;
    if ((normalized.contains('thang truoc') &&
            !lastMonthIsBaseline(normalized)) ||
        normalized.contains('last month')) {
      month = DateTime(reference.year, reference.month - 1);
    } else {
      final match = RegExp(
        r'thang\s+(\d{1,2})(?:\s+(\d{4}))?',
      ).firstMatch(normalized);
      final value = int.tryParse(match?.group(1) ?? '');
      if (value != null && value >= 1 && value <= 12) {
        month = namedMonth(
          value,
          int.tryParse(match?.group(2) ?? ''),
          reference,
        );
      }
    }
    if (month == null) return 'current';
    if (month.year == reference.year && month.month == reference.month) {
      return 'current';
    }
    return '${month.year.toString().padLeft(4, '0')}-'
        '${month.month.toString().padLeft(2, '0')}';
  }

  /// Lower-case, diacritics removed, punctuation collapsed to single spaces.
  /// Vietnamese question particle at the end of normalized, padded text:
  /// "… có đắt không", "… nhiều à".
  static final questionEnding = RegExp(r' (khong|chua|ha|a|nhi) $');

  static String normalize(String value) {
    final buffer = StringBuffer();
    for (final rune in value.toLowerCase().runes) {
      final char = String.fromCharCode(rune);
      buffer.write(_fold[char] ?? char);
    }
    return buffer.toString().replaceAll(RegExp(r'[^a-z0-9]+'), ' ').trim();
  }

  static final Map<String, String> _fold = () {
    const groups = {
      'a': 'àáạảãâầấậẩẫăằắặẳẵ',
      'e': 'èéẹẻẽêềếệểễ',
      'i': 'ìíịỉĩ',
      'o': 'òóọỏõôồốộổỗơờớợởỡ',
      'u': 'ùúụủũưừứựửữ',
      'y': 'ỳýỵỷỹ',
      'd': 'đ',
    };
    return {
      for (final entry in groups.entries)
        for (final char in entry.value.split('')) char: entry.key,
    };
  }();
}

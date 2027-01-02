/// A day or week named in a question: "hôm nay", "hôm qua", "tuần này",
/// "tuần trước" / "tuần qua". Weeks run from Monday to Sunday.
class ChatDayRange {
  const ChatDayRange._(this.title, this.start, this.end);

  /// "Hôm nay (04/12/2026)", used at the start of an answer.
  final String title;
  final DateTime start;

  /// Exclusive.
  final DateTime end;

  bool contains(DateTime date) => !date.isBefore(start) && date.isBefore(end);

  static final _supported = RegExp(
    r' (hom nay|hom qua|tuan nay|tuan truoc|tuan qua)(?= )',
  );
  static final _other = RegExp(
    r' (ngay|tuan|hom kia|nam nay|nam ngoai|nam truoc|nam qua|quy nay|quy truoc|quy qua)(?= )',
  );

  /// [normalized] is lower-case text without diacritics. Returns `null` when
  /// the question names no single supported day or week, or names a month.
  static ChatDayRange? from(String normalized, DateTime now) {
    final padded = ' ${normalized.replaceAll(RegExp(r'[^a-z0-9]+'), ' ')} ';
    if (padded.contains(' thang ')) return null;
    final names = {
      for (final match in _supported.allMatches(padded)) match.group(1)!,
    };
    if (names.length != 1 || _namesOther(padded)) return null;
    // Calendar arithmetic, so a clock change cannot shift the boundary.
    DateTime day(int offset) => DateTime(now.year, now.month, now.day + offset);
    final monday = 1 - now.weekday;
    final (title, first, last) = switch (names.single) {
      'hom nay' => ('Hôm nay', 0, 0),
      'hom qua' => ('Hôm qua', -1, -1),
      'tuan nay' => ('Tuần này', monday, monday + 6),
      _ => ('Tuần trước', monday - 7, monday - 1),
    };
    final dates = first == last
        ? _date(day(first))
        : '${_date(day(first))} đến ${_date(day(last))}';
    return ChatDayRange._('$title ($dates)', day(first), day(last + 1));
  }

  /// `true` when the question names a period that only a month total could
  /// answer wrongly: "năm nay", "3 ngày qua", "cuối tuần", or two periods.
  static bool isUnsupported(String normalized) {
    final padded = ' ${normalized.replaceAll(RegExp(r'[^a-z0-9]+'), ' ')} ';
    final names = {
      for (final match in _supported.allMatches(padded)) match.group(1)!,
    };
    return names.length > 1 || _namesOther(padded);
  }

  static bool _namesOther(String padded) =>
      _other.hasMatch(padded.replaceAll(_supported, ' '));

  static String _date(DateTime value) =>
      '${value.day.toString().padLeft(2, '0')}/'
      '${value.month.toString().padLeft(2, '0')}/${value.year}';
}

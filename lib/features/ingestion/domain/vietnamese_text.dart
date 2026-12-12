/// Small text helpers shared by the local receipt extractors.
class VietnameseText {
  const VietnameseText._();

  static const String _src =
      'áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệóòỏõọôốồổỗộơớờởỡợíìỉĩịúùủũụưứừửữựýỳỷỹỵđ'
      'ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÉÈẺẼẸÊẾỀỂỄỆÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÍÌỈĨỊÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴĐ';
  static const String _dst =
      'aaaaaaaaaaaaaaaaaeeeeeeeeeeeoooooooooooooooooiiiiiuuuuuuuuuuuyyyyyd'
      'AAAAAAAAAAAAAAAAAEEEEEEEEEEEOOOOOOOOOOOOOOOOOIIIIIUUUUUUUUUUUYYYYYD';

  /// Removes Vietnamese diacritics (`đ` -> `d`), keeping case.
  static String stripAccents(String input) {
    final buf = StringBuffer();
    for (var i = 0; i < input.length; i++) {
      final ch = input[i];
      final idx = _src.indexOf(ch);
      buf.write(idx >= 0 ? _dst[idx] : ch);
    }
    return buf.toString();
  }

  /// Lower-case, accent-free text.
  static String fold(String input) => stripAccents(input).toLowerCase();

  /// Only `[a-z0-9]` of the folded text; used for fuzzy keyword matching that
  /// tolerates stray spaces and punctuation (`"T.TOÁN"` -> `"ttoan"`).
  static String compact(String input) =>
      fold(input).replaceAll(RegExp(r'[^a-z0-9]'), '');

  /// True when [needle] occurs in [hay] with at most [maxErrors] edits
  /// (approximate substring match, Sellers' algorithm).
  static bool fuzzyContains(String hay, String needle, int maxErrors) {
    if (needle.isEmpty) return true;
    if (hay.isEmpty) return false;
    if (maxErrors <= 0) return hay.contains(needle);
    var prev = List<int>.filled(needle.length + 1, 0);
    for (var j = 0; j <= needle.length; j++) {
      prev[j] = j;
    }
    for (var i = 1; i <= hay.length; i++) {
      final cur = List<int>.filled(needle.length + 1, 0);
      cur[0] = 0; // match may start anywhere in [hay]
      for (var j = 1; j <= needle.length; j++) {
        final cost = hay.codeUnitAt(i - 1) == needle.codeUnitAt(j - 1) ? 0 : 1;
        var v = prev[j - 1] + cost;
        if (prev[j] + 1 < v) v = prev[j] + 1;
        if (cur[j - 1] + 1 < v) v = cur[j - 1] + 1;
        cur[j] = v;
      }
      if (cur[needle.length] <= maxErrors) return true;
      prev = cur;
    }
    return false;
  }
}

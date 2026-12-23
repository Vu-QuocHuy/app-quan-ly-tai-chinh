/// Reads amounts written in Vietnamese words, e.g. "ba mươi lăm nghìn"
/// (35 000), "một triệu rưỡi" (1 500 000), "hai trăm năm mươi ngàn".
///
/// Voice input often produces words instead of digits. Only a run that ends
/// in a scale word (nghìn / ngàn / triệu / đồng) counts, so ordinary words
/// that are also digits ("năm nay", "sau đó", "từ freelance") are left alone.
abstract final class VietnameseNumberWords {
  static const _digits = {
    'khong': 0,
    'mot': 1,
    'hai': 2,
    'ba': 3,
    'bon': 4,
    'nam': 5,
    'lam': 5,
    'sau': 6,
    'bay': 7,
    'tam': 8,
    'chin': 9,
  };
  static const _scales = {'nghin': 1000, 'ngan': 1000, 'trieu': 1000000};

  /// Replaces each amount written in words with digits ("35000 đồng").
  /// Text without such an amount is returned unchanged.
  static String replaceWithDigits(String input) {
    final words = input.split(RegExp(r'\s+'));
    final folded = [for (final word in words) _fold(word)];
    final out = <String>[];
    var i = 0;
    while (i < words.length) {
      final match = _readAmount(folded, i);
      if (match == null) {
        out.add(words[i]);
        i++;
        continue;
      }
      out.add('${match.$1} đồng');
      i = match.$2;
    }
    return out.join(' ');
  }

  /// Amount starting at [start] and the index after it, or `null`.
  static (int, int)? _readAmount(List<String> words, int start) {
    var total = 0;
    var hundreds = 0;
    var tens = 0;
    var pending = -1;
    var lastScale = 0;
    var sawScale = false;
    var sawNumber = false;
    var linh = false;
    var i = start;
    int group() => hundreds * 100 + tens * 10 + (pending < 0 ? 0 : pending);
    void resetGroup() {
      hundreds = 0;
      tens = 0;
      pending = -1;
      linh = false;
    }

    while (i < words.length) {
      final word = words[i];
      final digit =
          _digits[word] ??
          // "tư" (4) and "mốt" (1) only after "mươi": "hai mươi tư".
          (word == 'tu' && i > start && words[i - 1] == 'muoi' ? 4 : null);
      if (digit != null && pending < 0) {
        pending = digit;
        sawNumber = true;
      } else if (word == 'muoi' && pending != 0) {
        // "mười" (10) has no digit before it; "hai mươi" (20) does.
        tens = pending < 0 ? 1 : pending;
        pending = -1;
        sawNumber = true;
      } else if (word == 'tram' && pending > 0) {
        hundreds = pending;
        pending = -1;
      } else if ((word == 'linh' || word == 'le') && sawNumber) {
        // "một trăm linh năm" = 105
        linh = true;
      } else if (_scales.containsKey(word) && sawNumber) {
        final scale = _scales[word]!;
        total += group() * scale;
        lastScale = scale;
        sawScale = true;
        resetGroup();
      } else if (word == 'ruoi' && lastScale > 0 && group() == 0) {
        total += lastScale ~/ 2;
        i++;
        break;
      } else if (word == 'dong' && sawNumber) {
        total += group();
        resetGroup();
        sawScale = true;
        i++;
        break;
      } else {
        break;
      }
      i++;
    }
    if (!sawScale) return null;
    if (group() > 0) {
      // A bare tail after a scale is a fraction of it, like "rưỡi":
      // "năm triệu hai" = 5 200 000, "hai triệu ba trăm" = 2 300 000.
      final digit = linh || tens > 0
          ? -1
          : hundreds == 0
          ? pending
          : (pending < 0 ? hundreds : -1);
      // "hai triệu hai mươi" has no single reading: leave it to the LLM.
      if (digit <= 0) return null;
      total += digit * lastScale ~/ 10;
    }
    return total > 0 ? (total, i) : null;
  }

  static String _fold(String word) {
    const map = {
      'à': 'a', 'á': 'a', 'ạ': 'a', 'ả': 'a', 'ã': 'a', 'â': 'a', 'ầ': 'a', //
      'ấ': 'a', 'ậ': 'a', 'ẩ': 'a', 'ẫ': 'a', 'ă': 'a', 'ằ': 'a', 'ắ': 'a',
      'ặ': 'a', 'ẳ': 'a', 'ẵ': 'a', 'è': 'e', 'é': 'e', 'ẹ': 'e', 'ẻ': 'e',
      'ẽ': 'e', 'ê': 'e', 'ề': 'e', 'ế': 'e', 'ệ': 'e', 'ể': 'e', 'ễ': 'e',
      'ì': 'i', 'í': 'i', 'ị': 'i', 'ỉ': 'i', 'ĩ': 'i', 'ò': 'o', 'ó': 'o',
      'ọ': 'o', 'ỏ': 'o', 'õ': 'o', 'ô': 'o', 'ồ': 'o', 'ố': 'o', 'ộ': 'o',
      'ổ': 'o', 'ỗ': 'o', 'ơ': 'o', 'ờ': 'o', 'ớ': 'o', 'ợ': 'o', 'ở': 'o',
      'ỡ': 'o', 'ù': 'u', 'ú': 'u', 'ụ': 'u', 'ủ': 'u', 'ũ': 'u', 'ư': 'u',
      'ừ': 'u', 'ứ': 'u', 'ự': 'u', 'ử': 'u', 'ữ': 'u', 'ỳ': 'y', 'ý': 'y',
      'ỵ': 'y', 'ỷ': 'y', 'ỹ': 'y', 'đ': 'd',
    };
    final buffer = StringBuffer();
    for (final rune in word.toLowerCase().runes) {
      final char = String.fromCharCode(rune);
      buffer.write(map[char] ?? char);
    }
    return buffer.toString().replaceAll(RegExp(r'[^a-z0-9]'), '');
  }
}

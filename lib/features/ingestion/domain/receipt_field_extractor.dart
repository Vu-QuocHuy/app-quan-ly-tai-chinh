import 'dart:math' as math;

import '../data/local_onnx_ocr_service.dart';
import 'vietnamese_text.dart';

/// How sure the extractor is about the total.
enum TotalConfidence { high, medium, low, none }

/// Numeric confidence stored in field evidence for a [TotalConfidence] tier;
/// the review screen flags fields below its low-confidence threshold.
double totalConfidenceScore(TotalConfidence c) => switch (c) {
  TotalConfidence.high => 0.97,
  TotalConfidence.medium => 0.8,
  TotalConfidence.low => 0.5,
  TotalConfidence.none => 0.0,
};

/// Fields the local pipeline extracts from a receipt (line items are not
/// extracted for display; see docs/ai-optimization/ocr-4-truong-ke-hoach-trien-khai.md).
class ReceiptFields {
  const ReceiptFields({
    required this.totalMinor,
    required this.totalConfidence,
    required this.totalEvidence,
    required this.issuedAt,
    required this.dateRaw,
    required this.sellerName,
    required this.sellerAddress,
    this.sellerRaw = '',
    this.dateConfidence = 0.0,
    this.sellerConfidence = 0.0,
    this.totalRaw = '',
  });

  final int totalMinor;
  final TotalConfidence totalConfidence;

  /// Human readable reason for the chosen total (kept for debugging/evidence).
  final String totalEvidence;
  final String totalRaw;
  final DateTime? issuedAt;
  final String dateRaw;
  final double dateConfidence;
  final String sellerName;
  final String sellerRaw;
  final double sellerConfidence;
  final String? sellerAddress;
}

enum _Kind { totalStrong, totalMid, totalWeak, totalCell, subtotal, cash, cashMethod, change, discount, tax, noise }

class _Kw {
  const _Kw(this.compact, this.kind);
  final String compact;
  final _Kind kind;
}

// Compact (accent-free, [a-z0-9]) keywords. Precedence between kinds is `_precedence`.
const List<_Kw> _keywords = [
  // --- noise: never an amount we want
  _Kw('tongsoluong', _Kind.noise),
  _Kw('tongsl', _Kind.noise),
  _Kw('soluong', _Kind.noise),
  _Kw('phuongthuc', _Kind.noise),
  _Kw('hinhthuc', _Kind.noise),
  _Kw('tichluy', _Kind.noise),
  _Kw('diemtich', _Kind.noise),
  _Kw('vnd1', _Kind.noise),
  _Kw('hotline', _Kind.noise),
  // --- cash tendered / change
  _Kw('tienkhachdua', _Kind.cash),
  _Kw('tienkhachtra', _Kind.cash),
  _Kw('khachdua', _Kind.cash),
  _Kw('khachtra', _Kind.cash),
  _Kw('tiendua', _Kind.cash),
  _Kw('tienmat', _Kind.cashMethod),
  _Kw('vinid', _Kind.cashMethod),
  _Kw('tienkhachthanhtoan', _Kind.cash),
  _Kw('cashtendered', _Kind.cash),
  _Kw('tienthua', _Kind.change),
  _Kw('tientralai', _Kind.change),
  _Kw('tralai', _Kind.change),
  _Kw('thoilai', _Kind.change),
  _Kw('tienthoi', _Kind.change),
  _Kw('change', _Kind.change),
  // --- discount / tax / fee
  _Kw('giamgia', _Kind.discount),
  _Kw('giangia', _Kind.discount),
  _Kw('chietkhau', _Kind.discount),
  _Kw('khuyenmai', _Kind.discount),
  _Kw('dagiam', _Kind.discount),
  _Kw('tongtiendagiam', _Kind.discount),
  _Kw('tongtienagiam', _Kind.discount),
  _Kw('tongtiengiam', _Kind.discount),
  _Kw('agiam', _Kind.discount),
  _Kw('tietkiem', _Kind.discount),
  _Kw('voucher', _Kind.discount),
  _Kw('discount', _Kind.discount),
  _Kw('thuegtgt', _Kind.tax),
  _Kw('vat', _Kind.tax),
  _Kw('phidichvu', _Kind.tax),
  _Kw('phiphucvu', _Kind.tax),
  _Kw('servicecharge', _Kind.tax),
  // --- totals
  _Kw('tongtienphaithanhtoan', _Kind.totalStrong),
  _Kw('tongtienphaittoan', _Kind.totalStrong),
  _Kw('tongsotienphaithanhtoan', _Kind.totalStrong),
  _Kw('tongsotienthanhtoan', _Kind.totalStrong),
  _Kw('tongtienthanhtoan', _Kind.totalStrong),
  _Kw('tongthanhtoan', _Kind.totalStrong),
  _Kw('tongcongthanhtoan', _Kind.totalStrong),
  _Kw('tongsotienphaitra', _Kind.totalStrong),
  _Kw('tienphaitra', _Kind.totalStrong),
  _Kw('sotienphaitra', _Kind.totalStrong),
  _Kw('tongtienphaitra', _Kind.totalStrong),
  _Kw('phaithanhtoan', _Kind.totalStrong),
  _Kw('tonggiatritt', _Kind.totalStrong),
  _Kw('tonggiatrithanhtoan', _Kind.totalStrong),
  _Kw('grandtotal', _Kind.totalStrong),
  _Kw('amountdue', _Kind.totalStrong),
  _Kw('tongcong', _Kind.totalMid),
  _Kw('tongtien', _Kind.totalMid),
  _Kw('tongsotien', _Kind.totalMid),
  _Kw('tongphaitra', _Kind.totalMid),
  _Kw('tongsauthue', _Kind.totalMid),
  _Kw('tongbill', _Kind.totalMid),
  _Kw('total', _Kind.totalMid),
  _Kw('thanhtoan', _Kind.totalWeak),
  // "Thành tiền: 85,000" under the item list; as a column header it has no value on its row.
  _Kw('thanhtien', _Kind.totalCell),
  // --- subtotal (items before discount/tax)
  _Kw('congtienhang', _Kind.subtotal),
  _Kw('tongtienhang', _Kind.subtotal),
  _Kw('tongtientruocthue', _Kind.subtotal),
  _Kw('tongtruocthue', _Kind.subtotal),
  _Kw('thanhtienhang', _Kind.subtotal),
  _Kw('tamtinh', _Kind.subtotal),
  _Kw('subtotal', _Kind.subtotal),
  _Kw('tongso', _Kind.subtotal),
  _Kw('tongkm', _Kind.subtotal),
];

const List<_Kind> _precedence = [
  _Kind.noise,
  _Kind.cash,
  _Kind.cashMethod,
  _Kind.change,
  _Kind.discount,
  _Kind.totalStrong,
  _Kind.totalMid,
  _Kind.subtotal,
  _Kind.tax,
  _Kind.totalWeak,
  _Kind.totalCell,
];

class _Amount {
  _Amount(this.value, this.negative, this.line, {this.tiny = false});
  final int value;
  final bool negative;
  final LocalOcrBoxLine line;

  /// Numbers below 1.000 (e.g. a printed "0"): never a payable total, but they
  /// claim their row so a neighbouring row's amount is not linked by mistake.
  final bool tiny;
}

class _Link {
  _Link(this.kind, this.label, this.amount, this.via);
  final _Kind kind;
  final LocalOcrBoxLine label;
  final _Amount amount;
  final String via;
}

class _Scored {
  _Scored(this.value, this.score, this.reason, this.rawText, this.label);
  final int value;
  double score;
  final List<String> reason;
  final String rawText;
  final _Kind? label;
  bool overridesKie = false;
}

/// Extracts seller, address, date and total from OCR box lines using layout
/// (box coordinates) and arithmetic evidence (cash - change, subtotal - discount,
/// repeated totals, optional internal line-item sum).
class ReceiptFieldExtractor {
  const ReceiptFieldExtractor();

  ReceiptFields extract(
    LocalOcrResponse ocr, {
    int Function(int totalHint)? lineItemsSum,
    DateTime? now,
  }) {
    final lines = ocr.lines.where((l) => l.text.trim().isNotEmpty).toList();
    final refNow = now ?? DateTime.now();
    if (ocr.hasKieProbs) {
      return _extractWithKieHybrid(ocr, lines, refNow, lineItemsSum);
    }
    return _extractWithRules(lines, ocr.imageHeight, refNow, lineItemsSum);
  }

  ReceiptFields _extractWithRules(
    List<LocalOcrBoxLine> lines,
    int imageHeight,
    DateTime now,
    int Function(int totalHint)? lineItemsSum,
  ) {
    final totalPick = _extractTotal(lines, imageHeight, lineItemsSum);
    final datePick = _extractDate(lines, imageHeight, now);
    final sellerPick = _extractSeller(lines, imageHeight);
    final address = _extractAddress(lines, imageHeight, sellerPick?.line);

    return ReceiptFields(
      totalMinor: totalPick?.value ?? 0,
      totalConfidence: totalPick == null ? TotalConfidence.none : _confidence(totalPick),
      totalEvidence: totalPick?.reason.join('; ') ?? '',
      totalRaw: totalPick?.rawText ?? '',
      issuedAt: datePick?.date,
      dateRaw: datePick?.raw ?? '',
      dateConfidence: datePick?.confidence ?? 0.0,
      sellerName: sellerPick?.text ?? '',
      sellerRaw: sellerPick?.line.text ?? '',
      sellerConfidence: sellerPick?.confidence ?? 0.0,
      sellerAddress: address,
    );
  }

  // ------------------------------------------------------- Layout-mMiniLM KIE

  static const int _clsSeller = 1;
  static const int _clsAddress = 2;
  static const int _clsTimestamp = 3;
  static const int _clsTotalKey = 4;
  static const int _clsTotalVal = 5;

  static const List<String> _kiePosTotalKw = [
    'tong cong',
    'tong tien',
    'thanh toan',
    'phai tra',
    'total',
    'cong tien',
  ];

  static const List<String> _kieNegTotalKw = [
    'khach dua',
    'tien mat',
    'tien thua',
    'tra lai',
    'thoi lai',
    'change',
    'cash',
    'chiet khau',
    'giam gia',
    'gian gia',
    'da giam',
    'da gian',
    'khuyen mai',
    'discount',
    'diem tich',
    'tich luy',
    'so luong',
    'don gia',
    'vat',
    'thue gtgt',
  ];

  static int _argmax6(List<double> probs) {
    var bestIdx = 0;
    var bestVal = probs[0];
    for (var i = 1; i < probs.length; i++) {
      if (probs[i] > bestVal) {
        bestVal = probs[i];
        bestIdx = i;
      }
    }
    return bestIdx;
  }

  static List<LocalOcrBoxLine> _sortReadingOrder(List<LocalOcrBoxLine> boxes) {
    if (boxes.length <= 1) return boxes;
    final byY = List<LocalOcrBoxLine>.from(boxes)
      ..sort((a, b) {
        final byYc = a.yc.compareTo(b.yc);
        return byYc != 0 ? byYc : a.x1.compareTo(b.x1);
      });
    final rows = <List<LocalOcrBoxLine>>[];
    for (final b in byY) {
      var placed = false;
      for (final row in rows) {
        final ref = row.last;
        final minH = math.max(1.0, math.min(ref.height, b.height));
        if ((b.yc - ref.yc).abs() <= 0.55 * minH) {
          final inter = math.max(0.0, math.min(ref.x2, b.x2) - math.max(ref.x1, b.x1));
          final minW = math.max(1.0, math.min(ref.width, b.width));
          if (inter / minW < 0.30) {
            row.add(b);
            placed = true;
            break;
          }
        }
      }
      if (!placed) rows.add([b]);
    }
    final out = <LocalOcrBoxLine>[];
    for (final row in rows) {
      row.sort((a, b) => a.x1.compareTo(b.x1));
      out.addAll(row);
    }
    return out;
  }

  /// Hybrid KIE decoder combining on-device 2D Layout-mMiniLM INT8 probabilities
  /// with VND amount parsing, date parsing, and per-field fallback to Rule v17.
  ReceiptFields _extractWithKieHybrid(
    LocalOcrResponse ocr,
    List<LocalOcrBoxLine> lines,
    DateTime now,
    int Function(int totalHint)? lineItemsSum,
  ) {
    var maxX2 = 1.0;
    var maxY2 = 1.0;
    for (final l in lines) {
      if (l.x2 > maxX2) maxX2 = l.x2;
      if (l.y2 > maxY2) maxY2 = l.y2;
    }
    final imgW = ocr.imageWidth > 0 ? ocr.imageWidth.toDouble() : maxX2;
    final imgH = ocr.imageHeight > 0 ? ocr.imageHeight.toDouble() : maxY2;

    double normX1(LocalOcrBoxLine l) => (l.x1 / imgW * 1000.0).clamp(0.0, 1000.0);
    double normYc(LocalOcrBoxLine l) => (l.yc / imgH * 1000.0).clamp(0.0, 1000.0);

    final ordered = _sortReadingOrder(lines);

    // 1) SELLER
    final sellerBoxes = <LocalOcrBoxLine>[];
    LocalOcrBoxLine? bestSellerBox;
    var bestSellerProb = -1.0;
    for (final l in ordered) {
      final p = l.kieProbs;
      if (p == null || p.length != 6) continue;
      final ps = p[_clsSeller];
      if (ps > bestSellerProb) {
        bestSellerProb = ps;
        bestSellerBox = l;
      }
      if (ps >= 0.40 || (_argmax6(p) == _clsSeller && ps >= 0.25)) {
        sellerBoxes.add(l);
      }
    }
    if (sellerBoxes.isEmpty && bestSellerBox != null && bestSellerProb >= 0.15) {
      sellerBoxes.add(bestSellerBox);
    }

    String sellerName;
    String sellerRaw;
    double sellerConfidence;
    LocalOcrBoxLine? sellerAnchor;
    final merchant = _merchantValue(lines);
    if (sellerBoxes.any((b) => _nonMerchant.hasMatch(VietnameseText.fold(b.text)))) {
      sellerBoxes.clear();
    }
    final joinedSeller = sellerBoxes.map((l) => l.text.trim()).join(' ');
    if (sellerBoxes.isNotEmpty &&
        (sellerBoxes.every((b) => b.confidence < 0.75 || VietnameseText.fold(b.text).startsWith('www.')) ||
            (sellerBoxes.any((b) => b.confidence < 0.70) && joinedSeller.length <= 12))) {
      final alternative = _extractSeller(lines, ocr.imageHeight);
      if (alternative != null && alternative.line.confidence >= 0.90 &&
          !alternative.text.contains('@') &&
          _chainHit(VietnameseText.compact(alternative.text)) &&
          (sellerBoxes.every((b) => b.confidence < 0.75 || VietnameseText.fold(b.text).startsWith('www.')) ||
              alternative.text.length > joinedSeller.length)) {
        sellerBoxes.clear();
      }
    }
    if (merchant != null) {
      sellerName = _cardMerchantName(merchant.text);
      sellerRaw = merchant.text;
      sellerConfidence = merchant.confidence;
      sellerAnchor = merchant;
    } else if (sellerBoxes.isNotEmpty) {
      // Logos often produce short, unreliable fragments before a clearly read name.
      if (sellerBoxes.any((l) => l.confidence >= 0.90 && l.text.trim().length >= 6)) {
        sellerBoxes.removeWhere((l) => l.confidence < 0.60 && l.text.trim().length <= 5);
      }
      final rawJoined = sellerBoxes.map((l) => l.text.trim()).join(' ');
      final cleaned = _sellerTitle(sellerBoxes, rawJoined);
      if (cleaned.isNotEmpty) {
        sellerName = cleaned;
        sellerRaw = rawJoined;
        sellerConfidence = sellerBoxes
            .map((l) => l.kieProbs![_clsSeller])
            .reduce(math.max)
            .clamp(0.5, 0.99)
            .toDouble();
        sellerAnchor = sellerBoxes.first;
      } else {
        final fb = _extractSeller(lines, ocr.imageHeight);
        sellerName = fb?.text ?? '';
        sellerRaw = fb?.line.text ?? '';
        sellerConfidence = fb?.confidence ?? 0.0;
        sellerAnchor = fb?.line;
      }
    } else {
      final fb = _extractSeller(lines, ocr.imageHeight);
      sellerName = fb?.text ?? '';
      sellerRaw = fb?.line.text ?? '';
      sellerConfidence = fb?.confidence ?? 0.0;
      sellerAnchor = fb?.line;
    }

    // 2) ADDRESS
    final addrBoxes = <LocalOcrBoxLine>[];
    for (final l in ordered) {
      final p = l.kieProbs;
      if (p == null || p.length != 6) continue;
      final pa = p[_clsAddress];
      if (pa >= 0.40 || (_argmax6(p) == _clsAddress && pa >= 0.25)) {
        addrBoxes.add(l);
      }
    }
    String? sellerAddress;
    if (addrBoxes.isNotEmpty) {
      final cleanedAddr = addrBoxes
          .map(
            (l) => l.text
                .replaceFirst(
                  RegExp(
                    r'^(địa\s*chỉ\s*đại\s*lý|địa\s*chỉ|đại\s*lý|dia\s*chi\s*dai\s*ly|dia\s*chi|dai\s*ly|đc|d/c)\s*[:\-]?\s*',
                    caseSensitive: false,
                  ),
                  '',
                )
                .replaceAll(RegExp(r'\s+'), ' ')
                .replaceAll(RegExp(r'^[,.\s]+|[,.\s]+$'), '')
                .trim(),
          )
          .where((t) => t.isNotEmpty)
          .join(', ')
          .replaceAll(_contactNumber, '')
          .replaceAll(RegExp(r',\s*,'), ',')
          .replaceAll(RegExp(r'^[,\s-]+|[,\s-]+$'), '');
      if (cleanedAddr.isNotEmpty) {
        sellerAddress = cleanedAddr;
      }
    }
    sellerAddress ??= _extractAddress(lines, ocr.imageHeight, sellerAnchor);

    // 3) TIMESTAMP
    _DateHit? datePick;
    final tsCandidates = ordered
        .where((l) => l.kieProbs != null && l.kieProbs!.length == 6)
        .toList()
      ..sort((a, b) => b.kieProbs![_clsTimestamp].compareTo(a.kieProbs![_clsTimestamp]));
    for (final l in tsCandidates) {
      final pt = l.kieProbs![_clsTimestamp];
      if (pt < 0.08) break;
      final hit = _extractDate([l], ocr.imageHeight, now);
      if (hit != null) {
        datePick = _DateHit(
          hit.date,
          hit.raw,
          hit.score,
          math.max(hit.confidence, pt.clamp(0.5, 0.99).toDouble()),
        );
        break;
      }
    }
    datePick ??= _extractDate(lines, ocr.imageHeight, now);

    // 4) TOTAL (TOTAL_VAL + TOTAL_KEY row bonus + anti-keyword guard)
    final keyBoxes = <LocalOcrBoxLine>[];
    for (final l in ordered) {
      final p = l.kieProbs;
      if (p != null && p.length == 6 && p[_clsTotalKey] >= 0.20) {
        keyBoxes.add(l);
      }
    }

    int? bestTotalVal;
    double bestTotalScore = -1e9;
    double bestTotalPVal = 0.0;
    double bestTotalKeyBonus = 0.0;
    String bestTotalRaw = '';

    final repeats = <int, int>{};
    final payableLabels = <LocalOcrBoxLine>[];
    final amountsByLine = {for (final line in ordered) line: _amountsOf(line)};
    for (final line in ordered) {
      final key = VietnameseText.compact(line.text);
      final kind = _kindOf(key);
      if ((key.contains('tong') && kind == _Kind.totalStrong) || key == 'tongcong' ||
          key == 'thanhtoan' || kind == _Kind.totalStrong) {
        payableLabels.add(line);
      }
      for (final amount in amountsByLine[line]!) {
        if (!amount.negative && !amount.tiny) {
          repeats.update(amount.value, (n) => n + 1, ifAbsent: () => 1);
        }
      }
    }
    for (final l in ordered) {
      final p = l.kieProbs;
      if (p == null || p.length != 6) continue;
      final validAmounts = amountsByLine[l]!.where((a) => !a.tiny && !a.negative).toList();
      if (validAmounts.isEmpty) continue;

      final pVal = p[_clsTotalVal];
      final lyc = normYc(l);
      final lx1 = normX1(l);

      var keyBonus = 0.0;
      for (final k in keyBoxes) {
        if ((lyc - normYc(k)).abs() <= 38.0 && lx1 >= normX1(k) - 25.0) {
          final bonus = 0.40 * k.kieProbs![_clsTotalKey];
          if (bonus > keyBonus) keyBonus = bonus;
        }
      }

      final rowBuf = StringBuffer();
      for (final other in ordered) {
        if ((normYc(other) - lyc).abs() <= 32.0 && normX1(other) <= lx1 + 20.0) {
          rowBuf
            ..write(' ')
            ..write(VietnameseText.fold(other.text));
        }
      }
      final rowFolded = rowBuf.toString();
      final hasPos = _kiePosTotalKw.any(rowFolded.contains);
      final hasNeg = _kieNegTotalKw.any(rowFolded.contains);
      final kwAdj = hasPos ? 0.15 : (hasNeg ? -0.35 : 0.0);

      final pickedAmt = validAmounts.last.value;
      // A nearby payment label is stronger when the amount is printed again.
      final repeated = (repeats[pickedAmt] ?? 0) >= 2;
      final supported = payableLabels.any((key) =>
          key.x1 < l.x1 && (key.yc - l.yc).abs() <= math.max(key.height, l.height) * 1.35);
      final explicitDue = pVal >= 0.5 && payableLabels.any((key) {
        final text = VietnameseText.compact(key.text);
        return (text == 'thanhtoan' || text == 'tienphaitra' || text == 'tongphaitra' ||
                _kindOf(text) == _Kind.totalStrong && !text.contains('dathanhtoan') ||
                (repeated && text == 'tongsotienthanhtoan')) &&
            key.x2 <= l.x1 && (key.yc - l.yc).abs() <= math.max(key.height, l.height) * 0.6;
      });
      final score = pVal + keyBonus + kwAdj +
          (explicitDue ? 1.6 : supported && repeated && pVal >= 0.10 ? 0.75 : 0.0);
      if (score > bestTotalScore ||
          (score == bestTotalScore && bestTotalVal != null && pickedAmt > bestTotalVal)) {
        bestTotalScore = score;
        bestTotalVal = pickedAmt;
        bestTotalPVal = pVal;
        bestTotalKeyBonus = keyBonus;
        bestTotalRaw = l.text;
      }
    }

    // On receipts printing a cash-rounding note "(Đã làm tròn)" under "Thanh toán:",
    // always prefer that rounded payable total (the amount actually paid).
    final roundingNotes = ordered.where((line) {
      final text = VietnameseText.compact(line.text);
      if (text.contains('lamtron')) return true;
      // OCR can split "(Đã làm tròn)" into "(Da" and "tràn)" on the same row.
      if (!const {'tron', 'tran'}.contains(text) || !line.text.trimRight().endsWith(')')) return false;
      return ordered.any((left) =>
          left.x2 <= line.x1 &&
          line.x1 - left.x2 <= line.height * 2 &&
          (left.yc - line.yc).abs() <= line.height * 0.5 &&
          left.text.trimLeft().startsWith('(') &&
          VietnameseText.compact(left.text) == 'da');
    }).toList();
    var pickedRoundedPayable = false;
    if (roundingNotes.isNotEmpty) {
      LocalOcrBoxLine? roundedLine;
      int? roundedVal;
      for (final key in ordered) {
        final label = VietnameseText.compact(key.text);
        if (label != 'thanhtoan' &&
            !(label == 'toan' && ordered.any((left) =>
                left.x2 <= key.x1 &&
                key.x1 - left.x2 <= key.height * 3 &&
                (left.yc - key.yc).abs() <= key.height * 0.5 &&
                const {'th', 'thanh'}.contains(VietnameseText.compact(left.text))))) {
          continue;
        }
        final hasNoteBelow = roundingNotes.any((other) =>
            other.yc > key.yc &&
            other.yc - key.yc <= key.height * 2.5 &&
            (other.xc - key.xc).abs() < math.max(key.width, other.width));
        if (!hasNoteBelow) continue;
        LocalOcrBoxLine? bestAmtLine;
        int? bestAmtVal;
        var bestDy = double.infinity;
        for (final l in ordered) {
          if (l.x1 < key.x2 - 20) continue;
          final dy = (l.yc - key.yc).abs();
          if (dy > math.max(key.height, l.height) * 0.75) continue;
          final validAmounts = amountsByLine[l]!.where((a) => !a.tiny && !a.negative).toList();
          if (validAmounts.isEmpty) continue;
          final v = validAmounts.last.value;
          if (v % 500 == 0 && dy < bestDy) {
            bestDy = dy;
            bestAmtLine = l;
            bestAmtVal = v;
          }
        }
        if (bestAmtVal != null && bestAmtLine != null) {
          roundedVal = bestAmtVal;
          roundedLine = bestAmtLine;
          break;
        }
      }
      if (roundedVal == null && bestTotalVal != null && bestTotalVal % 500 != 0) {
        final targetRounded = (bestTotalVal ~/ 500) * 500;
        for (final note in roundingNotes) {
          for (final l in ordered) {
            if (l.x1 <= note.x1 || note.yc <= l.yc) continue;
            if (note.yc - l.yc > math.max(note.height, l.height) * 3.2) continue;
            final validAmounts = amountsByLine[l]!.where((a) => !a.tiny && !a.negative).toList();
            if (validAmounts.any((a) => a.value == targetRounded)) {
              roundedVal = targetRounded;
              roundedLine = l;
              break;
            }
          }
          if (roundedVal != null) break;
        }
      }
      if (roundedVal != null && roundedLine != null) {
        pickedRoundedPayable = true;
        bestTotalVal = roundedVal;
        bestTotalRaw = roundedLine.text;
        bestTotalPVal = math.max(
          bestTotalPVal,
          roundedLine.kieProbs != null && roundedLine.kieProbs!.length == 6
              ? roundedLine.kieProbs![_clsTotalVal]
              : 0.0,
        );
        bestTotalScore = math.max(bestTotalScore, 0.90);
      }
    }

    int totalMinor;
    TotalConfidence totalConf;
    String totalEvidence;
    String totalRaw;

    final hasKieTotalSignal = bestTotalPVal >= 0.10 || bestTotalKeyBonus > 0.0;
    final useKie = bestTotalVal != null &&
        (pickedRoundedPayable || (hasKieTotalSignal && bestTotalScore >= 0.15));
    // Skew can put the tendered cash or a discount next to the total label.
    final checkPayment = lines.any((l) {
      final text = VietnameseText.compact(l.text);
      return _keywords.any((k) =>
          (k.kind == _Kind.change || k.kind == _Kind.discount || k.kind == _Kind.tax) &&
          text.contains(k.compact));
    });
    final fb = !useKie || (!pickedRoundedPayable && checkPayment)
        ? _extractTotal(lines, ocr.imageHeight, lineItemsSum, kieTotal: bestTotalVal)
        : null;
    if (useKie && fb?.overridesKie != true) {
      totalMinor = bestTotalVal;
      totalConf = bestTotalScore >= 0.75
          ? TotalConfidence.high
          : (bestTotalScore >= 0.40 ? TotalConfidence.medium : TotalConfidence.low);
      totalEvidence = pickedRoundedPayable
          ? 'Thanh toán sau làm tròn'
          : 'Layout-mMiniLM KIE INT8 (p_val=${bestTotalPVal.toStringAsFixed(2)}, score=${bestTotalScore.toStringAsFixed(2)})';
      totalRaw = bestTotalRaw;
    } else {
      totalMinor = fb?.value ?? 0;
      totalConf = fb == null ? TotalConfidence.none : _confidence(fb);
      totalEvidence = fb?.reason.join('; ') ?? '';
      totalRaw = fb?.rawText ?? '';
    }

    return ReceiptFields(
      totalMinor: totalMinor,
      totalConfidence: totalConf,
      totalEvidence: totalEvidence,
      totalRaw: totalRaw,
      issuedAt: datePick?.date,
      dateRaw: datePick?.raw ?? '',
      dateConfidence: datePick?.confidence ?? 0.0,
      sellerName: sellerName,
      sellerRaw: sellerRaw,
      sellerConfidence: sellerConfidence,
      sellerAddress: sellerAddress,
    );
  }

  // ---------------------------------------------------------------- amounts

  static final RegExp _amountRe = RegExp(
    r'(?<![0-9.,])(-\s*)?(\d{1,3}(?:[., ]\d{3})+(?:[.,]00)?|\d{4,9}(?:[.,]00)?)(?![0-9])',
  );

  static List<_Amount> _amountsOf(LocalOcrBoxLine line) {
    var cleaned = line.text.replaceAll(RegExp(r'\b\d{1,2}\s*[/:.-]\s*\d{1,2}\s*[/:.-]\s*\d{2,4}\b'), ' ');
    cleaned = cleaned.replaceAll(RegExp(r'\b\d{1,2}\s*:\s*\d{2}(?:\s*:\s*\d{2})?\b'), ' ');
    cleaned = cleaned.replaceAll(RegExp(r'(?<=\d[.,])\s+(?=\d{3}\b)'), '');
    final folded = VietnameseText.fold(cleaned);
    // Loyalty / unit lines such as "1.000VND=1 diem" never hold a payable amount.
    if (folded.contains('diem') || RegExp(r'vnd\s*=').hasMatch(folded) || folded.contains('/kg')) {
      return const [];
    }
    cleaned = cleaned.replaceAll(RegExp(r'(vnđ|vnd|đ)', caseSensitive: false), ' ');
    final out = <_Amount>[];
    for (final m in _amountRe.allMatches(cleaned)) {
      final token = m.group(2)!.trim().replaceFirst(RegExp(r'[.,]00$'), '');
      final digits = token.replaceAll(RegExp(r'[^0-9]'), '');
      if (digits.isEmpty || digits.startsWith('0')) continue;
      final v = int.tryParse(digits);
      if (v == null || v < 1000 || v > 500000000) continue;
      out.add(_Amount(v, m.group(1) != null, line));
    }
    if (out.isEmpty && line.text.trim().length <= 4 && RegExp(r'^\d{1,3}$').hasMatch(line.text.trim())) {
      out.add(_Amount(0, false, line, tiny: true)); // a lone "0" / "1" in the value column
    }
    return out;
  }

  static _Kind? _kindOf(String compactText) {
    if (compactText.length < 3) return null;
    if (!compactText.contains('tong') && RegExp(r'(hoadon|biennhan|phieuthanhtoan|phieutinhtien|phieuban|vbt)').hasMatch(compactText)) {
      return _Kind.noise; // document titles such as "HOA DON THANH TOAN"
    }
    if (compactText == 'tong') return _Kind.totalMid; // bare "Tổng:" label (cafe / restaurant slips)
    // The most specific (longest) keyword wins, so "cong tien hang" (subtotal) is not
    // mistaken for "tong tien" (total) through a one-letter OCR tolerance.
    _Kind? best;
    var bestSpec = -1.0;
    for (final k in _keywords) {
      final n = k.compact.length;
      // One-letter tolerance only for long keywords: "khachdua" must not match "khach da den".
      final err = n >= 14 ? 2 : (n >= 10 ? 1 : 0);
      double spec;
      if (compactText.contains(k.compact)) {
        spec = n.toDouble();
      } else if (err > 0 && VietnameseText.fuzzyContains(compactText, k.compact, err)) {
        spec = n - 1.5;
      } else {
        continue;
      }
      if (spec > bestSpec || (spec == bestSpec && _precedence.indexOf(k.kind) < _precedence.indexOf(best!))) {
        bestSpec = spec;
        best = k.kind;
      }
    }
    return best;
  }

  // ------------------------------------------------------------------ total

  _Scored? _extractTotal(
    List<LocalOcrBoxLine> lines,
    int imageHeight,
    int Function(int)? lineItemsSum, {
    int? kieTotal,
  }) {
    if (lines.isEmpty) return null;
    final amounts = <_Amount>[];
    for (final l in lines) {
      amounts.addAll(_amountsOf(l));
    }
    final lowerY = imageHeight > 0 ? imageHeight * 0.30 : 0.0;

    // 1) kind of every line + link to an amount
    final links = <_Link>[];
    final kinds = <LocalOcrBoxLine, _Kind>{};
    for (final line in lines) {
      final k = _kindOf(VietnameseText.compact(line.text));
      if (k != null) kinds[line] = k;
    }
    // Rows are matched all at once, in reading order, so a value column that is
    // slightly skewed against its label column (phone photos) still pairs up row by row.
    final rowMatch = _matchRows(lines, amounts, lowerY);
    for (final line in lines) {
      final k = kinds[line];
      if (k == null || k == _Kind.noise) continue;
      final own = _amountsOf(line);
      if (own.isNotEmpty) {
        links.add(_Link(k, line, own.last, 'cùng ô'));
        continue;
      }
      var m = rowMatch[line];
      // The row matching can shift by one row when boxes overlap; if the plain nearest-row rule
      // finds a real (non-tiny) number clearly closer than the matched one, trust that instead.
      final near = _linkAmount(line, amounts, lines);
      if (near != null && near.$2 == 'cùng hàng' && !near.$1.tiny) {
        if (m == null || m.tiny ? false : (near.$1.line.yc - line.yc).abs() + 4 < (m.line.yc - line.yc).abs()) m = near.$1;
        m ??= near.$1;
      }
      if (m != null) {
        links.add(_Link(k, line, m, 'cùng hàng'));
        continue;
      }
      if (k == _Kind.totalCell) continue; // "Thành tiền" as a column header: never take the row below
      final linked = _linkAmount(line, amounts, lines);
      if (linked != null) links.add(_Link(k, line, linked.$1, linked.$2));
    }

    List<int> vals(_Kind k) => links
        .where((l) =>
            l.kind == k &&
            (!l.amount.negative || k == _Kind.discount || k == _Kind.change) &&
            (!l.amount.tiny || k == _Kind.change))
        .map((l) => l.amount.value)
        .toList();
    final cashes = vals(_Kind.cash);
    final changes = vals(_Kind.change);
    final subtotals = vals(_Kind.subtotal);
    final labelledDiscounts = vals(_Kind.discount);
    final discounts = <int>{
      ...labelledDiscounts,
      ...amounts.where((a) => a.negative && !a.tiny).map((a) => a.value),
    }.toList();
    final taxes = links
        .where((l) =>
            l.kind == _Kind.tax &&
            !l.amount.negative &&
            !l.amount.tiny &&
            !VietnameseText.compact(l.label.text).contains('baogom'))
        .map((l) => l.amount.value)
        .toList();

    // 2) candidates from total-labelled links
    final cands = <int, _Scored>{};
    void addCand(int value, double base, String why, _Kind? kind, String raw) {
      final c = cands[value];
      if (c == null) {
        cands[value] = _Scored(value, base, [why], raw, kind);
      } else if (base > c.score) {
        c.score = base;
        c.reason.insert(0, why);
      }
    }

    for (final l in links) {
      if (l.amount.negative || l.amount.tiny) continue;
      final base = switch (l.kind) {
        _Kind.totalStrong => 6.0,
        _Kind.totalMid => 4.0,
        _Kind.totalWeak => 2.5,
        _Kind.totalCell => 3.5,
        // Many small shops print only "Cộng tiền hàng" and no separate total line.
        _Kind.subtotal => 3.5,
        _ => 0.0,
      };
      if (base == 0) continue;
      addCand(l.amount.value, base, 'nhãn "${l.label.text.trim()}" (${l.via})', l.kind, '${l.label.text} -> ${l.amount.line.text}');
    }

    // 3) amounts implied by arithmetic and actually printed on the receipt
    final printed = <int, int>{};
    for (final a in amounts) {
      if (a.negative || a.tiny || a.line.yc < lowerY) continue;
      printed[a.value] = (printed[a.value] ?? 0) + 1;
    }
    for (final c in cashes) {
      for (final g in changes) {
        final x = c - g;
        if (g > 0 && x > 0 && printed.containsKey(x)) {
          addCand(x, 5.0, 'khách đưa $c - tiền thừa $g', null, 'cash-change');
        }
      }
    }
    for (final s in subtotals) {
      for (final d in [...discounts, 0]) {
        for (final t in [...taxes, 0]) {
          if (d == 0 && t == 0) continue;
          final x = s - d + t;
          if (x > 0 && printed.containsKey(x)) {
            addCand(x, 4.5, 'tạm tính $s - giảm $d + thuế/phí $t', null, 'sub-disc+tax');
          }
        }
      }
    }
    final kieTaxTargets = <int>{};
    if (kieTotal != null && taxes.isNotEmpty) {
      for (final t in taxes) {
        if (t <= 0) continue;
        final withTax = kieTotal + t;
        if (printed.containsKey(withTax) && !cashes.contains(withTax) && cands.containsKey(withTax)) {
          kieTaxTargets.add(withTax);
          addCand(withTax, 6.5, 'tổng trước thuế $kieTotal + thuế $t', _Kind.totalMid, 'kie+tax');
        }
      }
    }

    // 3b) card / exact-cash receipts: the total equals the tendered amount when no change was given
    final changeLabels = kinds.values.where((k) => k == _Kind.change).length;
    final changeLinks = links.where((l) => l.kind == _Kind.change).length;
    // "no change" must be positive evidence: either no change label at all, or every change label
    // is linked to a printed 0 (a label whose value was not read tells us nothing).
    final noChange = changes.every((g) => g == 0) && changeLabels == changeLinks;
    if (noChange) {
      for (final l in links.where((l) => l.kind == _Kind.cash && !l.amount.negative && !l.amount.tiny)) {
        addCand(l.amount.value, 3.0, 'bằng tiền khách trả "${l.label.text.trim()}" (không có tiền thừa)', null, 'cash-no-change');
      }
    }

    // 3c) label-free arithmetic in the value column: total, tendered, change with tendered - change == total.
    // Needed when the label column and the value column are offset by a row (Co.opmart style).
    final triples = <int>{};
    final tenderCorrections = <int>{};
    bool nearLabel(LocalOcrBoxLine v, _Kind kind) => kinds.entries
        .any((e) => e.value == kind && (e.key.yc - v.yc).abs() <= math.max(e.key.height, 16.0) * 2.5);
    final hasCash = links.any((l) => l.kind == _Kind.cash);
    final cashLabels = kinds.keys.where((l) => VietnameseText.compact(l.text) == 'tienmat').toList();
    if ((hasCash || cashLabels.isNotEmpty) && kinds.containsValue(_Kind.change)) {
      final col = amounts.where((a) => !a.negative && !a.tiny && a.line.yc >= lowerY).toList()
        ..sort((a, b) => a.line.yc.compareTo(b.line.yc));
      for (var i = 0; i < col.length; i++) {
        for (var j = i + 1; j < math.min(i + 5, col.length); j++) {
          for (var k = j + 1; k < math.min(j + 4, col.length); k++) {
            final x = col[i].value, c = col[j].value, g = col[k].value;
            if (g <= 0 || c - g != x || c <= x) continue;
            if ((col[i].line.x1 - col[j].line.x1).abs() > 90 || (col[j].line.x1 - col[k].line.x1).abs() > 90) continue;
            // the tendered and change amounts must sit on (or next to) the rows of their labels,
            // otherwise three line-item amounts that happen to add up pass as a "triple"
            if (!nearLabel(col[k].line, _Kind.change)) continue;
            final cashRow = hasCash && nearLabel(col[j].line, _Kind.cash);
            if (!cashRow) {
              // A payment method alone is ambiguous. Require consecutive printed
              // amounts and evidence that KIE actually selected tendered cash.
              if (c != kieTotal || j != i + 1 || k != j + 1 ||
                  !nearLabel(col[i].line, _Kind.totalStrong) ||
                  !cashLabels.any((label) =>
                      (label.yc - col[j].line.yc).abs() <= math.max(label.height, 16.0) * 1.5)) continue;
            }
            triples.add(x);
            if (c == kieTotal) tenderCorrections.add(x);
            addCand(x, 5.0, 'bộ ba cột số: $c - $g = $x', null, 'triple');
          }
        }
      }
    }

    // 4) evidence scoring
    final maxCash = cashes.isEmpty ? 0 : cashes.reduce(math.max);
    final kieIsCashMinusChange = kieTotal != null &&
        cashes.any((cash) => changes.any((ch) => ch > 0 && cash - ch == kieTotal));
    for (final c in cands.values) {
      final x = c.value;
      var strong = false; // cash - change or subtotal - discount + tax
      var lineSumOk = false;
      var tripleHit = false;
      if (triples.contains(x)) {
        c.score += 5;
        tripleHit = true;
        c.overridesKie = tenderCorrections.contains(x) ||
            (!kieIsCashMinusChange &&
                kieTotal != null &&
                kieTotal != x &&
                (printed[x] ?? 0) >= 2);
        c.reason.add('khớp bộ ba tổng - khách đưa - tiền thừa');
      }
      for (final cash in cashes) {
        for (final ch in changes) {
          if (ch > 0 && cash - ch == x) {
            c.score += 8;
            if (cash == kieTotal ||
                (!kieIsCashMinusChange &&
                    kieTotal != null &&
                    kieTotal != x &&
                    (c.label == _Kind.totalStrong ||
                        c.label == _Kind.totalMid ||
                        (printed[x] ?? 0) >= 2))) {
              c.overridesKie = true;
            }
            strong = true;
            c.reason.add('khớp khách đưa - tiền thừa');
          }
        }
      }
      if (!kieIsCashMinusChange && kieTaxTargets.contains(x)) {
        c.overridesKie = true;
        strong = true;
      }
      if ((changes.isEmpty || changes.every((c) => c == 0)) && cashes.contains(x)) {
        c.score += 2.5;
        c.reason.add('bằng tiền khách trả');
      }
      for (final s in subtotals) {
        for (final d in [...discounts, 0]) {
          for (final t in [...taxes, 0]) {
            if (s - d + t == x && (d > 0 || t > 0) && s != x) {
              c.score += 7;
              strong = true;
              c.reason.add('khớp tạm tính - giảm + thuế');
            } else if (s == x && d == 0 && t == 0 && c.label != _Kind.subtotal) {
              c.score += 2.5;
              c.reason.add('bằng tạm tính');
            }
          }
        }
      }
      if (lineItemsSum != null) {
        final ls = lineItemsSum(x);
        if (ls > 0 && (ls - x).abs() <= math.max(500, (x * 0.005).round())) {
          c.score += 4;
          lineSumOk = true;
          c.reason.add('khớp tổng các dòng hàng');
        }
      }
      final rep = printed[x] ?? 0;
      if (rep >= 2) {
        c.score += 3;
        c.reason.add('xuất hiện $rep lần');
      }
      if (cashes.contains(x) && changes.any((g) => g > 0)) {
        c.score -= 6;
        c.reason.add('trùng tiền khách đưa (có tiền thừa)');
      }
      if (maxCash > 0 && x > maxCash) {
        c.score -= 6;
        c.reason.add('lớn hơn tiền khách đưa');
      }
      if (discounts.contains(x) && (c.label == null || c.label == _Kind.totalWeak)) c.score -= 3;
      if (const {100000, 200000, 500000, 1000000}.contains(x) && !strong && c.label != _Kind.totalStrong) {
        c.score -= 2;
        c.reason.add('số tròn nghi tiền khách đưa');
      }
      // A labelled total that also equals the sum of the parsed lines and is printed
      // at least twice is as good as exact arithmetic; the line sum alone is not.
      if (lineSumOk && rep >= 2 && (c.label == _Kind.totalStrong || c.label == _Kind.totalMid)) strong = true;
      // A triple only counts as proof when the value is also labelled as a total or printed twice.
      if (tripleHit && (rep >= 2 || c.label == _Kind.totalStrong || c.label == _Kind.totalMid)) strong = true;
      if (kieTotal != null &&
          labelledDiscounts.contains(kieTotal) &&
          !discounts.contains(x) &&
          (c.label == _Kind.totalStrong || c.label == _Kind.totalMid) &&
          x > kieTotal) {
        c.overridesKie = true;
      }
      if (strong) c.reason.insert(0, '[kiểm số học]');
    }

    if (cands.isNotEmpty) {
      final sorted = cands.values.toList()
        ..sort((a, b) {
          final byScore = b.score.compareTo(a.score);
          return byScore != 0 ? byScore : b.value.compareTo(a.value);
        });
      return sorted.first;
    }

    // 5) fallback: frequent large amount in the lower part, never from cash/change/discount/tax/noise rows
    bool isTotalish(_Kind k) =>
        k == _Kind.totalStrong || k == _Kind.totalMid || k == _Kind.totalWeak || k == _Kind.totalCell || k == _Kind.subtotal;
    final banned = <LocalOcrBoxLine>{};
    for (final e in kinds.entries) {
      if (!isTotalish(e.value)) banned.add(e.key);
    }
    for (final l in links) {
      if (!isTotalish(l.kind)) banned.add(l.amount.line);
    }
    final fb = <int, int>{};
    for (final a in amounts) {
      if (a.negative || a.tiny || a.line.yc < imageHeight * 0.35 || banned.contains(a.line)) continue;
      fb[a.value] = (fb[a.value] ?? 0) + 1;
    }
    if (fb.isEmpty) return null;
    final ordered = fb.entries.toList()
      ..sort((a, b) {
        final byRep = (b.value >= 2 ? 1 : 0).compareTo(a.value >= 2 ? 1 : 0);
        return byRep != 0 ? byRep : b.key.compareTo(a.key);
      });
    return _Scored(ordered.first.key, 0.5, ['không có nhãn tổng, lấy số lớn nhất ở nửa dưới'], 'fallback', null);
  }

  /// Order-preserving matching between text rows (labels without a number of their own)
  /// and amount boxes. A number belongs to the row it lines up with; labels and values
  /// are paired top to bottom, so a skewed value column cannot steal the next row's value.
  static Map<LocalOcrBoxLine, _Amount> _matchRows(
    List<LocalOcrBoxLine> lines,
    List<_Amount> amounts,
    double minY,
  ) {
    final ownLines = {for (final a in amounts) a.line};
    final labels = lines
        .where((l) => l.yc >= minY && !ownLines.contains(l) && RegExp(r'[A-Za-zÀ-ỹ]{3}').hasMatch(l.text))
        .toList()
      ..sort((a, b) => a.yc.compareTo(b.yc));
    final vals = amounts.where((a) => a.line.yc >= minY).toList()
      ..sort((a, b) => a.line.yc.compareTo(b.line.yc));
    final n = labels.length, m = vals.length;
    if (n == 0 || m == 0 || n * m > 40000) return const {};
    var maxX = 1.0;
    for (final a in vals) {
      if (a.line.x2 > maxX) maxX = a.line.x2;
    }
    // cost[i][j] < 0 means "not eligible"
    double cost(int i, int j) {
      final l = labels[i], a = vals[j].line;
      if (a.x1 < l.x2 - 20) return -1;
      // box heights over-estimate the row pitch on skewed photos: use the smaller of the two
      final rowH = math.min(math.max(math.min(l.height, a.height), 14.0), 40.0);
      final dy = (a.yc - l.yc).abs();
      if (dy > rowH * 1.7 + 4) return -1;
      final r = dy / rowH;
      return r * r + (1 - a.x2 / maxX) * 0.3 + (vals[j].tiny ? 0.2 : 0.0);
    }

    const unmatched = 1.8;
    final f = List.generate(n + 1, (_) => List<double>.filled(m + 1, 0));
    final take = List.generate(n + 1, (_) => List<int>.filled(m + 1, 0)); // 1 = match, 2 = skip label, 3 = skip value
    for (var i = 1; i <= n; i++) {
      f[i][0] = f[i - 1][0] + unmatched;
      take[i][0] = 2;
    }
    for (var j = 1; j <= m; j++) {
      take[0][j] = 3;
    }
    for (var i = 1; i <= n; i++) {
      for (var j = 1; j <= m; j++) {
        var best = f[i - 1][j] + unmatched;
        var how = 2;
        if (f[i][j - 1] < best) {
          best = f[i][j - 1];
          how = 3;
        }
        final c = cost(i - 1, j - 1);
        if (c >= 0 && f[i - 1][j - 1] + c < best) {
          best = f[i - 1][j - 1] + c;
          how = 1;
        }
        f[i][j] = best;
        take[i][j] = how;
      }
    }
    final out = <LocalOcrBoxLine, _Amount>{};
    var i = n, j = m;
    while (i > 0 && j > 0) {
      switch (take[i][j]) {
        case 1:
          out[labels[i - 1]] = vals[j - 1];
          i--;
          j--;
        case 2:
          i--;
        default:
          j--;
      }
    }
    return out;
  }

  /// Finds the amount that belongs to a label box that carries no number itself.
  ///
  /// A value belongs to the nearest text label on its left, so a number is never
  /// linked to a label whose own value was missed or is a tiny "0" (cases such as
  /// "TIEN TRA LAI ... 0" printed under "VinID ... 50.000").
  (_Amount, String)? _linkAmount(LocalOcrBoxLine label, List<_Amount> amounts, List<LocalOcrBoxLine> lines) {
    final rowH = math.max(label.height, 16.0);
    _Amount? best;
    var bestD = double.infinity;
    for (final a in amounts) {
      if (identical(a.line, label)) continue;
      if (a.line.x1 < label.x2 - 20) continue; // value sits to the right of its label
      final dy = (a.line.yc - label.yc).abs();
      final tol = rowH * 0.55 + (a.line.x1 - label.x2).abs() * 0.04 + 4;
      if (dy > tol) continue;
      // nearest text label to the left of this value
      var nearestDy = double.infinity;
      for (final other in lines) {
        if (identical(other, a.line) || other.x2 > a.line.x1 + 10) continue;
        if (!RegExp(r'[A-Za-zÀ-ỹ]{3}').hasMatch(other.text)) continue;
        final d = (other.yc - a.line.yc).abs();
        if (d < nearestDy) nearestDy = d;
      }
      if (dy > nearestDy + 3) continue;
      final d = dy * 3 + (a.line.x1 - label.x2).abs() * 0.02;
      if (d < bestD) {
        bestD = d;
        best = a;
      }
    }
    if (best != null) return (best, 'cùng hàng');
    for (final a in amounts) {
      final dy = a.line.yc - label.yc;
      if (a.tiny) continue;
      if (dy > 0 && dy <= rowH * 2.4 && (a.line.xc - label.xc).abs() < label.width + rowH * 6) {
        if (best == null || dy < (best.line.yc - label.yc)) best = a;
      }
    }
    return best == null ? null : (best, 'dòng dưới');
  }

  TotalConfidence _confidence(_Scored pick) {
    final strong = pick.reason.contains('[kiểm số học]');
    final repeated = pick.reason.any((r) => r.startsWith('xuất hiện'));
    if (pick.rawText == 'fallback') return TotalConfidence.low;
    if (strong) return TotalConfidence.high;
    if (pick.label == _Kind.totalStrong && repeated) return TotalConfidence.high;
    if (pick.score >= 4) return TotalConfidence.medium;
    return TotalConfidence.low;
  }

  // ------------------------------------------------------------------- date

  static final RegExp _timeRe = RegExp(r'(\d{1,2})\s*[:h]\s*(\d{2})(?:\s*:\s*(\d{2}))?');
  static final RegExp _dmyRe = RegExp(r'(?<!\d)(\d{1,2})\s*[/.\-:]\s*(\d{1,2})\s*[/.\-:]\s*(\d{4}|\d{2})(?!\d)');
  // Garbled separators from OCR: "01.10202009 04", "02.10.202015.30".
  static final RegExp _dmyStrictRe = RegExp(r'(?<!\d)(\d{1,2})\s*[/.\-:]\s*(\d{1,2})\s*[/.\-:]\s*(20[12]\d)(?!\d)');
  static final RegExp _slashAsOneRe = RegExp(r'(?<!\d)(\d{2})[1|l]\s*(0[1-9]|1[0-2])\s*/\s*(20[12]\d)(?!\d)');
  static final RegExp _looseDmyRe = RegExp(r'(?<!\d)(\d{2})\D{0,2}(\d{2})\D{0,2}(20[12]\d)');
  static final RegExp _isoRe = RegExp(r'(?<!\d)(20\d{2})\s*-\s*(\d{1,2})\s*-\s*(\d{1,2})(?!\d)');
  static const _months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
  static final _englishDate = RegExp(r'\b(\d{1,2})\s+([a-z]{3})\s+(\d{4}|\d{2})\b');
  static final RegExp _viRe = RegExp(r'ngay\s*(\d{1,2})\s*thang\s*(\d{1,2})\s*nam\s*(\d{4})');
  static final RegExp _viShortMonthRe = RegExp(r'(?<!\d)(\d{1,2})\s*th(?:ang|\.?)\s*(\d{1,2})\s*,?\s*(20[12]\d)(?!\d)');

  _DateHit? _extractDate(List<LocalOcrBoxLine> lines, int imageHeight, DateTime now) {
    _DateHit? best;
    for (var i = 0; i < lines.length; i++) {
      final line = lines[i];
      final folded = VietnameseText.fold(line.text);
      final candidates = <(int, int, int)>[];
      var loose = false;
      void addDateMatch(RegExpMatch m) {
        final first = int.parse(m.group(1)!);
        final second = int.parse(m.group(2)!);
        final year = int.parse(m.group(3)!);
        final y = year < 100 ? year + 2000 : year;
        if (second > 12 && first <= 12 &&
            (RegExp(r'\bdate\b').hasMatch(folded) || (year >= 2000 && m[0]!.contains('/') && _timeRe.hasMatch(folded)))) {
          candidates.add((y, first, second));
        } else {
          candidates.add((y, second, first));
        }
      }

      // A missing left stroke can turn the zero in a four-digit year into ')'.
      // Some thermal prints leave a speck between the two digits of the day.
      final joinedDay = line.text.replaceFirstMapped(
        RegExp(r'^\s*([0-3])\.(\d)(?=\.\d{2}\.2[0)oO][12]\d\b)'),
        (m) => m[1]! + m[2]!,
      );
      var dateText = joinedDay.replaceFirstMapped(
        RegExp(r'(\d{1,2}[./-]\d{1,2}[./-])2\s*[0)oO6]\s*([12]\d)(?!\d)'),
        (m) => '${m[1]}20${m[2]}',
      );
      // Restore a missing "/2" only on an explicit date line followed by a clock.
      if (folded.contains('ngay') && _timeRe.hasMatch(dateText)) {
        dateText = dateText.replaceFirstMapped(
          RegExp(r'(?<!\d)(\d{2}/\d{2})(0[12]\d)(?!\d)'),
          (m) => m[1]! + '/2' + m[2]!,
        );
      }
      // OCR can read the slash before a four-digit year as 7.
      dateText = dateText.replaceFirstMapped(
        RegExp(r'(?<!\d)(\d{2}/(?:0[1-9]|1[0-2]))7(20[12]\d)(?!\d)'),
        (m) => m[1]! + '/' + m[2]!,
      );
      for (final m in _englishDate.allMatches(folded)) {
        final month = _months.indexOf(m[2]!) + 1;
        if (month == 0) continue;
        final year = int.parse(m[3]!);
        candidates.add((year < 100 ? year + 2000 : year, month, int.parse(m[1]!)));
      }
      _dmyStrictRe.allMatches(dateText).forEach(addDateMatch);
      // 2) "16108/2020": the first slash was read as a "1"
      if (candidates.isEmpty) {
        for (final m in _slashAsOneRe.allMatches(line.text)) {
          candidates.add((int.parse(m.group(3)!), int.parse(m.group(2)!), int.parse(m.group(1)!)));
        }
      }
      // Remove clock times so "18:55:02 - 09/08" cannot be read as 02-09/08 (two-digit years).
      final noTime = line.text.replaceAll(_timeRe, ' ');
      if (candidates.isEmpty) {
        _dmyRe.allMatches(noTime).forEach(addDateMatch);
      }
      if (candidates.isEmpty) {
        for (final m in _looseDmyRe.allMatches(line.text)) {
          candidates.add((int.parse(m.group(3)!), int.parse(m.group(2)!), int.parse(m.group(1)!)));
          loose = true;
        }
      }
      for (final m in _isoRe.allMatches(noTime)) {
        candidates.add((int.parse(m.group(1)!), int.parse(m.group(2)!), int.parse(m.group(3)!)));
      }
      for (final m in _viRe.allMatches(folded)) {
        candidates.add((int.parse(m.group(3)!), int.parse(m.group(2)!), int.parse(m.group(1)!)));
      }
      for (final m in _viShortMonthRe.allMatches(folded)) {
        candidates.add((int.parse(m.group(3)!), int.parse(m.group(2)!), int.parse(m.group(1)!)));
      }
      for (final (y, mo, d) in candidates) {
        if (y < 2015 || y > now.year + 1 || mo < 1 || mo > 12 || d < 1 || d > 31) continue;
        final date = DateTime(y, mo, d);
        if (date.year != y || date.month != mo || date.day != d) continue;
        var score = loose ? 0.2 : 1.0;
        final compactLine = VietnameseText.compact(line.text);
        final prev = i > 0 ? VietnameseText.compact(lines[i - 1].text) : '';
        if (RegExp(r'(ngay|date|thoigian|gio|time)').hasMatch(compactLine)) score += 3;
        if (RegExp(r'(ngay|date|thoigian)').hasMatch(prev) && (lines[i - 1].yc - line.yc).abs() < line.height * 2.5) {
          score += 1.5;
        }
        final tm = _timeRe.firstMatch(line.text);
        if (tm != null) score += 1;
        if (imageHeight > 0 && line.yc < imageHeight * 0.6) score += 0.5;
        if (date.isAfter(now.add(const Duration(days: 1)))) score -= 3;
        if (RegExp(r'(hsd|expir|dennggay|daohan)').hasMatch(compactLine)) score -= 3;
        var when = date;
        if (tm != null) {
          final h = int.parse(tm.group(1)!);
          final mi = int.parse(tm.group(2)!);
          if (h < 24 && mi < 60) when = DateTime(y, mo, d, h, mi);
        }
        if (best == null || score > best.score) {
          best = _DateHit(when, line.text, score, (0.5 + score / 10).clamp(0.5, 0.98).toDouble());
        }
      }
    }
    return best;
  }

  // ----------------------------------------------------------------- seller

  static const List<String> _chains = [
    'vincommerce', 'vinmart', 'winmart', 'wineco', 'coopmart', 'coopfood', 'saigoncoop', 'coopxtra',
    'bachhoaxanh', 'circlek', 'familymart', 'gs25', 'ministop', 'bsmart', 'lottemart', 'aeon', 'bigc', 'gomart',
    'megamarket', 'emart', 'satramart', 'haprofood', '7eleven', 'kfc', 'lotteria', 'jollibee', 'highlands',
    'starbucks', 'thecoffeehouse', 'phuclong', 'katinat', 'trungnguyen', 'mcdonald', 'petrolimex', 'pvoil',
    'guardian', 'watsons', 'medicare', 'thegioididong', 'dienmayxanh', 'fptshop', 'longchau', 'pharmacity',
    'uniqlo', 'minimart', 'nhasach', 'coffee', 'cafe', 'trasua',
  ];

  static final RegExp _contactNumber = RegExp(
    r'(?<!\p{L})(?:sđt|sdt|đt|dt|tel|hotline|điện thoại|dien thoai|fax|mst|mã số thuế|ma so thue)'
    r'\s*[:.-]?\s*,?\s*\+?\d(?:[\s.()-]*\d){7,12}\b',
    unicode: true,
    caseSensitive: false,
  );

  static final _nonMerchant = RegExp(r'^(phieu tinh tien|phieu thanh toan|hoa don ban le|ten dai ly|in luc\s*:.*|baemin|grabfood|shopeefood)$');

  static final RegExp _sellerSkip = RegExp(
    r'^(hoa\s*don|phieu|bien\s*lai|receipt|invoice|www\b|https?|mst|ma\s*so\s*thue|dt|sdt|tel|hotline|dc|d/c|dia\s*chi|ngay|gio|so\s*hd|so\s*phieu|quay|thu\s*ngan|nhan\s*vien|ban\s*hang|khach\s*hang|stt|ten\s*hang|mat\s*hang|t\.?\s*tien|d\.?\s*gia|don\s*gia|thanh\s*tien|sl\b|so\s*luong)\b',
  );

  static final RegExp _explicitStorePrefix = RegExp(
    r'^(cua\s*hang|chi\s*nhanh|sieu\s*thi|ten\s*dai\s*ly)\s*[:\-]',
  );

  static String _cardMerchantName(String raw) {
    // Terminal identifiers surround the chain name on bank slips.
    final match = RegExp(
      r'^(?:[a-z]{2,4}[\s_-]+|\d{3,6}[\s_-]+)?(vinmart|winmart)(?:[\s_-]+\d{3,6}[\s_-]+[a-z]{2,6})?$',
      caseSensitive: false,
    ).firstMatch(raw.trim());
    return match?.group(1) ?? _cleanSeller(raw.replaceFirst(RegExp(r'^\.+'), ''));
  }

  static String _sellerTitle(List<LocalOcrBoxLine> boxes, String raw) {
    final title = _cleanSeller(raw);
    final website = RegExp(r'\bwww\.([a-z0-9]+)\.\w+$', caseSensitive: false).firstMatch(title);
    if (website != null && VietnameseText.compact(title.substring(0, website.start)) ==
        website[1]!.toLowerCase()) {
      return title.substring(0, website.start).trim().replaceAll(' ', '');
    }
    if (boxes.length != 2) return title;
    final first = boxes.first.text.trim(), last = boxes.last.text.trim();
    final a = VietnameseText.compact(first), b = VietnameseText.compact(last);
    if (a.length >= 5 && b.startsWith(a) && _cleanSeller(last).isNotEmpty) {
      return _cleanSeller(last);
    }
    if (a.length >= 5 && b.startsWith('congty') && b.contains(a)) return first;
    // Prefer the branch to the parent cooperative printed above it.
    if (b.startsWith('coopfood') && a.endsWith('coop') && a.length <= 12) {
      return last.replaceFirst(RegExp(r'^co\.?op\s+food\b', caseSensitive: false), 'Co.op Food');
    }
    if (boxes.first.confidence >= 0.9 && boxes.last.confidence < 0.6 &&
        b.length >= 5 && a.endsWith(b.substring(b.length - 5))) return first;
    return title;
  }

  // On card slips the bank logo can score higher than the merchant.
  LocalOcrBoxLine? _merchantValue(List<LocalOcrBoxLine> lines) {
    for (final label in lines.take(12)) {
      if (!RegExp(r'^[a-z]?tendaily$').hasMatch(VietnameseText.compact(label.text))) continue;
      for (final value in lines.take(12)) {
        if (value.x1 < label.x2 || value.confidence < 0.65) continue;
        if ((label.yc - value.yc).abs() > (label.y2 - label.y1) * 0.8) continue;
        final name = VietnameseText.fold(value.text);
        if (RegExp(r'[a-z]{3}').hasMatch(name) && !_sellerSkip.hasMatch(name) &&
            _chainHit(VietnameseText.compact(value.text))) {
          return value;
        }
      }
    }
    return null;
  }

  _SellerHit? _extractSeller(List<LocalOcrBoxLine> lines, int imageHeight) {
    if (lines.isEmpty) return null;
    final merchant = _merchantValue(lines);
    if (merchant != null) {
      return _SellerHit(_cardMerchantName(merchant.text), merchant, 10, merchant.confidence);
    }
    final maxY = _headerLimit(lines, 0.40);
    _SellerHit? best;
    for (var i = 0; i < lines.length; i++) {
      final line = lines[i];
      if (line.yc > maxY || _nonMerchant.hasMatch(VietnameseText.fold(line.text))) continue;
      final rawFolded = VietnameseText.fold(line.text);
      final cleaned = _cleanSeller(line.text);
      final folded = VietnameseText.fold(cleaned);
      final compact = VietnameseText.compact(cleaned);
      final letters = RegExp(r'[a-z]').allMatches(folded).length;
      final digits = RegExp(r'\d').allMatches(cleaned).length;
      if (letters < 4 || cleaned.length > 60) continue;
      if (!RegExp(r'[a-z]{3}').hasMatch(folded)) continue;
      if (digits > cleaned.length * 0.35) continue;
      if (_sellerSkip.hasMatch(folded) || _sellerSkip.hasMatch(rawFolded)) continue;
      if (RegExp(r'\b(dat\s*hang|lien\s*he)\b').hasMatch(folded)) continue;
      final chain = _chainHit(compact);
      if (!chain && _looksLikeAddress(folded)) continue;
      if (!chain && _kindOf(compact) != null) continue;
      var score = 0.0;
      if (chain) score += 8;
      if (_explicitStorePrefix.hasMatch(rawFolded)) score += 3;
      if (line.confidence >= 0.85) score += 1.5;
      final upper = RegExp(r'[A-ZÀ-Ỵ]').allMatches(cleaned).length;
      if (upper / math.max(letters, 1) > 0.6) score += 1.5;
      if (RegExp(r'(cua hang|sieu thi|nha hang|quan|cafe|coffee|tiem|shop|mart|store|milktea|pastry|tea|bakery)').hasMatch(folded)) score += 2;
      score -= i * 0.15;
      if (best == null || score > best.score) {
        best = _SellerHit(cleaned, line, score, (0.45 + score / 12).clamp(0.4, 0.97).toDouble());
      }
    }
    // Keep a printed store domain as evidence when the only alternative is a product code.
    final header = lines.first;
    if (RegExp(r'^www\.[a-z0-9-]+\.(vn|com|com\.vn)$', caseSensitive: false).hasMatch(header.text.trim()) &&
        (best == null || RegExp(r'^\d{3,}[-.]').hasMatch(best.text))) {
      return _SellerHit(header.text.trim(), header, 0.1, 0.4);
    }
    if (best != null) return best;
    // Second pass: the first plausible line even if it looks like a street word
    // (e.g. the shop is called "PHO MO"); still skips titles, labels and numbers.
    for (final line in lines) {
      if (line.yc > maxY || _nonMerchant.hasMatch(VietnameseText.fold(line.text))) continue;
      final cleaned = _cleanSeller(line.text);
      final folded = VietnameseText.fold(cleaned);
      final letters = RegExp(r'[a-z]').allMatches(folded).length;
      final digits = RegExp(r'\d').allMatches(cleaned).length;
      if (letters < 4 || cleaned.length > 60 || digits > cleaned.length * 0.35) continue;
      if (!RegExp(r'[a-z]{3}').hasMatch(folded) || _sellerSkip.hasMatch(folded)) continue;
      if (RegExp(r'\b(dat\s*hang|lien\s*he)\b').hasMatch(folded)) continue;
      if (_kindOf(VietnameseText.compact(cleaned)) != null) continue;
      return _SellerHit(cleaned, line, 0.1, 0.4);
    }
    return null; // nothing plausible: the field is left empty for the user
  }

  /// Bottom edge of the "header" band, measured on the printed text block rather
  /// than on the whole photo (receipts are often photographed with large margins).
  static double _headerLimit(List<LocalOcrBoxLine> lines, double fraction) {
    var top = double.infinity, bottom = 0.0;
    for (final l in lines) {
      if (l.y1 < top) top = l.y1;
      if (l.y2 > bottom) bottom = l.y2;
    }
    if (top == double.infinity) return double.infinity;
    return top + (bottom - top) * fraction;
  }

  static bool _chainHit(String compact) {
    for (final c in _chains) {
      final err = c.length >= 9 ? 2 : (c.length >= 6 ? 1 : 0);
      if (VietnameseText.fuzzyContains(compact, c, err)) return true;
    }
    return false;
  }

  static String _cleanSeller(String raw) {
    return raw
        .replaceAll(RegExp(r'\s+'), ' ')
        .replaceFirst(
          RegExp(r'^(cửa\s*hàng|cua\s*hang|siêu\s*thị|sieu\s*thi|đơn\s*vị|tên\s*đại\s*lý|ten\s*dai\s*ly)\s*[:\-]\s*', caseSensitive: false),
          '',
        )
        .trim();
  }

  // ---------------------------------------------------------------- address

  static final RegExp _addrWord = RegExp(
    r'(\bso\s*\d|\bsn\s*\d|\bduong\b|\bd\.\s|\bpho\b|\bphuong\b|\bp\.\s*\d|\bquan\b|\bq\.\s*\d|\bhuyen\b|\bxa\b|\bthi\s*tran\b|\btp\b|\bthanh\s*pho\b|\btinh\b|\bkdc\b|\bkhu\b|\bto\s*\d|\bap\s*\d|\bthon\b|\bchung\s*cu\b|\bcc\b|\bcho\b|\bngo\b|\bngach\b|\bha\s*noi\b|\bhcm\b|\bda\s*nang\b|\bquang\s*ninh\b|\bdia\s*chi\b|\bdc\s*:|\bd/c\b|\bkm\s*\d|\blo\s*\d|\btang\s*\d|\btoa\b|\bvm\+|\bvinmart|\bco\.?op)',
  );

  static bool _looksLikeAddress(String folded) => _addrWord.hasMatch(folded);

  String? _extractAddress(List<LocalOcrBoxLine> lines, int imageHeight, LocalOcrBoxLine? sellerLine) {
    final maxY = _headerLimit(lines, 0.45);
    final picked = <LocalOcrBoxLine>[];
    for (final line in lines) {
      if (line.yc > maxY) continue;
      if (identical(line, sellerLine)) continue;
      final folded = VietnameseText.fold(line.text);
      if (!_looksLikeAddress(folded)) continue;
      if (RegExp(r'\d').allMatches(line.text).length > line.text.length * 0.45) continue;
      if (RegExp(r'(hoa don|phieu|thu ngan|quay|ngay|gio\b|stt|ten hang)').hasMatch(folded) && !folded.contains('dia chi')) {
        continue;
      }
      if (_kindOf(VietnameseText.compact(line.text)) != null) continue;
      picked.add(line);
    }
    if (picked.isEmpty) return null;
    // Keep one contiguous block (the one starting first), at most 3 lines.
    picked.sort((a, b) => a.yc.compareTo(b.yc));
    final block = <LocalOcrBoxLine>[picked.first];
    for (final l in picked.skip(1)) {
      if (l.yc - block.last.yc <= math.max(block.last.height, l.height) * 2.8 && block.length < 3) {
        block.add(l);
      } else {
        break;
      }
    }
    final text = block
        .map((l) => l.text
            .replaceFirst(RegExp(r'^(địa\s*chỉ\s*đại\s*lý|địa\s*chỉ|đại\s*lý|dia\s*chi\s*dai\s*ly|dia\s*chi|dai\s*ly|đc|d/c)\s*[:\-]?\s*', caseSensitive: false), '')
            .replaceAll(RegExp(r'\d{8,}'), '') // barcodes / phone numbers that leak into the block
            .replaceAll(RegExp(r'\s+'), ' ')
            .replaceAll(RegExp(r'^[,.\s]+|[,.\s]+$'), '')
            .trim())
        .where((t) => t.length >= 3)
        .join(', ');
    return text.isEmpty ? null : text;
  }
}

class _DateHit {
  _DateHit(this.date, this.raw, this.score, this.confidence);
  final DateTime date;
  final String raw;
  final double score;
  final double confidence;
}

class _SellerHit {
  _SellerHit(this.text, this.line, this.score, this.confidence);
  final String text;
  final LocalOcrBoxLine line;
  final double score;
  final double confidence;
}

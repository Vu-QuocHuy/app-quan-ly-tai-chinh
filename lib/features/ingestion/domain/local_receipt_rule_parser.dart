import 'dart:math' as math;

import 'package:uuid/uuid.dart';

import '../../../core/constants/app_constants.dart';
import '../../invoices/domain/invoice_models.dart';
import '../data/local_onnx_ocr_service.dart';
import '../domain/extraction.dart';
import '../domain/invoice_validator.dart';
import '../domain/receipt_field_extractor.dart';
import '../domain/source_hasher.dart';
import '../domain/vietnamese_text.dart';

/// Coordinate-aware Vietnamese receipt post-processor for local ONNX OCR
/// (`PP-OCRv6_tiny_det` + `VieSVTR INT8-Static`).
///
/// Extracts seller name, seller address, issue date and total (VND integer)
/// from OCR lines with bounding boxes and CTC confidences, always producing a
/// `needsReview` draft with no line items and no category.
class LocalReceiptRuleParser {
  LocalReceiptRuleParser({Uuid? uuid, InvoiceValidator? validator})
    : _uuid = uuid ?? const Uuid(),
      _validator = validator ?? const InvoiceValidator();

  final Uuid _uuid;
  final InvoiceValidator _validator;

  static final RegExp _footerBoundaryKw = RegExp(
    r'(tong\s*(so\s*)?(tien|cong|phai\s*tra|thanh\s*toan|sl|so\s*luong)|tong\s*(so|km)\b|thanh\s*toan|phai\s*tra|tam\s*tinh|cong\s*tien\s*hang|tien\s*hang|giam\s*gia|chiet\s*khau|khuyen\s*mai|tien\s*khach|khach\s*dua|tien\s*mat|tien\s*thua|tra\s*lai|thue\s*gtgt|vat\b|phi\s*dich\s*vu|cam\s*on|hen\s*gap\s*lai|thank\s*you|grand\s*total|subtotal|amount\s*due)',
    caseSensitive: false,
  );

  static final RegExp _tableHeaderKw = RegExp(
    r'(\bstt\b.*\b(ten|don\s*gia|t\.?\s*tien)|ten\s*(hang|mon|sp|san\s*pham|hang\s*hoa)|mat\s*hang|don\s*gia|thanh\s*tien|t\.?\s*tien|d\.?\s*gia|\bsl\b.*\bd\.?\s*gia)',
    caseSensitive: false,
  );

  static final RegExp _nonItemMetaKw = RegExp(
    r'(^mst\b|ma\s*so\s*thue|^(dt|sdt|tel|fax|hotline)\b|^(dc|d/c|dia\s*chi)\b|^(ngay|gio|so\s*hd|so\s*phieu|ban|quay|thu\s*ngan|nhan\s*vien|khach\s*hang)\b|(hoa|fa)\s*don(\s*ban\s*hang)?|phieu\s*(tinh\s*tien|thanh\s*toan|ban\s*hang)|gia\s*(dang\s*ky|niem\s*yet)|tiet\s*kiem|vincommerce|sieu\s*thi|cua\s*hang|\bvm\+|\bkdc\b|\bdu\s*an\b|\bthu\s*duc\b|\bso\s*[-–]?\s*duong\b|\bduong\s+so\b|\b(duong|phuong|quan)\b.*\b(tp|ha\s*noi|hcm|quang\s*ninh)\b|\bq\.\s*|\btp\.\s*|wifi|pass\s*:|website|facebook|http)',
    caseSensitive: false,
  );

  static final RegExp _pricePrefixKw = RegExp(
    r'^(?:gi[aá]\s*b[aá]n\s*:?\s*|vat\s*\d+%?\s*)',
    caseSensitive: false,
  );

  /// Field-only extraction (no invoice built); used by [parse] and by the offline evaluation harness.
  ReceiptFields extractFields(LocalOcrResponse ocr, {DateTime? now}) {
    return const ReceiptFieldExtractor().extract(
      ocr,
      now: now,
      // Line items are never returned or shown; they are only parsed here as
      // arithmetic evidence for the total (sum of lines ~ total).
      lineItemsSum: (hint) => _extractLineItems(
        lines: ocr.lines,
        invoiceId: '',
        receiptTotal: hint,
        sellerYc: null,
        imageHeight: ocr.imageHeight,
      ).fold<int>(0, (acc, item) => acc + item.totalMinor),
    );
  }

  ExtractionResult parse({
    required LocalOcrResponse ocr,
    required ExtractionInput input,
  }) {
    final now = DateTime.now();
    final id = _uuid.v4();
    final lines = ocr.lines;
    final f = extractFields(ocr, now: now);
    final total = f.totalMinor;

    final draft = InvoiceEntity(
      id: id,
      sellerName: f.sellerName,
      sellerAddress: f.sellerAddress,
      issuedAt: f.issuedAt,
      currencyCode: AppConstants.defaultCurrency,
      subtotalMinor: total,
      taxMinor: 0,
      totalMinor: total,
      // No line items for scanned receipts; the user picks one category for the whole invoice.
      lines: const [],
      sourceType: input.sourceType,
      sourceHash: input.bytes.isEmpty
          ? null
          : SourceHasher.sha256Of(input.bytes),
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
      evidence: [
        FieldEvidenceEntity(
          id: '$id-seller',
          fieldName: 'sellerName',
          rawValue: f.sellerRaw,
          normalizedValue: f.sellerName,
          source: input.sourceType,
          confidence: f.sellerConfidence,
        ),
        if ((f.sellerAddress ?? '').trim().isNotEmpty)
          FieldEvidenceEntity(
            id: '$id-address',
            fieldName: 'sellerAddress',
            rawValue: f.sellerAddress,
            normalizedValue: f.sellerAddress!.trim(),
            source: input.sourceType,
            // The address is read from the same header block as the seller.
            confidence: f.sellerConfidence,
          ),
        FieldEvidenceEntity(
          id: '$id-date',
          fieldName: InvoiceValidator.dateFieldName,
          rawValue: f.dateRaw,
          normalizedValue: InvoiceValidator.dateEvidenceValue(f.issuedAt),
          source: input.sourceType,
          confidence: f.dateConfidence,
        ),
        FieldEvidenceEntity(
          id: '$id-total',
          fieldName: 'totalMinor',
          rawValue: f.totalEvidence,
          normalizedValue: total.toString(),
          source: input.sourceType,
          confidence: totalConfidenceScore(f.totalConfidence),
        ),
      ],
    );

    // Flags a missing/future date and totals mismatches on the review screen.
    final invoice = _validator.applyRuleConfidence(draft);
    final validation = _validator.validate(invoice);
    final warnings = <String>[
      'OCR cục bộ (${ocr.modelName}, ${ocr.totalMs} ms: det ${ocr.detMs} ms + rec ${ocr.recMs} ms, ${lines.length} dòng). Vui lòng kiểm tra trước khi lưu.',
      ...validation.errors,
      ...validation.warnings,
    ];

    return ExtractionResult(
      invoice: invoice,
      adapterName: 'local-onnx-viesvtr',
      adapterVersion: ocr.modelName,
      warnings: warnings,
    );
  }

  /// Parses line items (`name`, `quantity`, `unitPriceMinor`, `totalMinor`) with
  /// 2D row grouping. Internal helper for the total's arithmetic evidence only.
  List<InvoiceLineEntity> _extractLineItems({
    required List<LocalOcrBoxLine> lines,
    required String invoiceId,
    required int receiptTotal,
    required double? sellerYc,
    required int imageHeight,
  }) {
    if (lines.isEmpty) return const [];

    final rows = _groupVisualRows(lines);
    final out = <InvoiceLineEntity>[];
    final minY = sellerYc != null ? sellerYc + 4.0 : 0.0;
    final footerFloorY = imageHeight > 0 ? imageHeight * 0.35 : 0.0;

    for (var i = 0; i < rows.length; i++) {
      final row = rows[i];
      if (row.yc <= minY) continue;

      final rowNorm = stripVietnameseAccents(row.joinedText).toLowerCase();
      if (_footerBoundaryKw.hasMatch(rowNorm)) {
        // Stop once we enter the summary/payment footer in the lower part of the receipt.
        if (row.yc >= footerFloorY) break;
        continue;
      }
      if (_tableHeaderKw.hasMatch(rowNorm) ||
          _nonItemMetaKw.hasMatch(rowNorm)) {
        continue;
      }

      final parsed = _parseSingleVisualRow(row);
      if (parsed != null) {
        if (receiptTotal <= 0 ||
            parsed.amount <= (receiptTotal * 1.15).round()) {
          out.add(_toLineEntity(invoiceId, out.length, parsed));
        }
        continue;
      }

      // 2-row item pattern: row[i] = item name (letters, no price), row[i+1] = qty/unit/amount.
      if (i + 1 < rows.length && _looksLikePureItemName(row.joinedText)) {
        // Look ahead up to 2 rows (skipping "Giá đăng ký:" in between item name and "Giá bán:")
        for (var k = i + 1; k <= math.min(i + 2, rows.length - 1); k++) {
          final next = rows[k];
          final gap = next.yc - row.yc;
          final maxGap =
              math.max(row.height, next.height) * (k == i + 1 ? 2.5 : 4.2);
          if (gap <= 0 || gap > maxGap) break;
          final nextNorm = stripVietnameseAccents(next.joinedText)
              .toLowerCase();
          if (_footerBoundaryKw.hasMatch(nextNorm)) break;
          if (_nonItemMetaKw.hasMatch(nextNorm)) continue;

          final nextClean = next.joinedText
              .replaceFirst(_pricePrefixKw, '')
              .trim();
          final nextAmounts = _collectRowAmounts(next);
          if (nextAmounts.isNotEmpty && !_looksLikePureItemName(nextClean)) {
            final item = _buildParsedItem(
              name: _cleanItemName(row.joinedText),
              numericText: nextClean,
              amounts: nextAmounts,
            );
            if (item != null &&
                (receiptTotal <= 0 ||
                    item.amount <= (receiptTotal * 1.15).round())) {
              out.add(_toLineEntity(invoiceId, out.length, item));
              i = k;
            }
            break;
          }
          break;
        }
      }
    }

    return out;
  }

  List<_VisualRow> _groupVisualRows(List<LocalOcrBoxLine> lines) {
    final sorted = [...lines]
      ..sort((a, b) {
        final cmpY = a.yc.compareTo(b.yc);
        return cmpY != 0 ? cmpY : a.xc.compareTo(b.xc);
      });

    final rows = <_VisualRow>[];
    for (final box in sorted) {
      if (box.text.trim().isEmpty) continue;
      if (rows.isEmpty) {
        rows.add(_VisualRow([box]));
        continue;
      }
      final last = rows.last;
      final tol = math.min(last.height, box.height) * 0.55;
      if ((box.yc - last.yc).abs() <= math.max(tol, 6.0)) {
        last.add(box);
      } else {
        rows.add(_VisualRow([box]));
      }
    }
    for (final r in rows) {
      r.sortHorizontal();
    }
    return rows;
  }

  _ParsedLineItem? _parseSingleVisualRow(_VisualRow row) {
    final amounts = _collectRowAmounts(row);
    if (amounts.isEmpty) return null;

    // Separate item description boxes from trailing numeric/amount boxes.
    final nameParts = <String>[];
    final numericParts = <String>[];
    var hitTrailingNumbers = false;
    for (final b in row.boxes) {
      final hasAmt = parseVndAmounts(b.text).isNotEmpty;
      final pureQtyOrPrice = _isPureNumericToken(b.text);
      if (!hitTrailingNumbers && !hasAmt && !pureQtyOrPrice) {
        nameParts.add(b.text);
      } else {
        hitTrailingNumbers = true;
        numericParts.add(b.text);
      }
    }

    var name = _cleanItemName(nameParts.join(' '));
    var numericText = numericParts.join(' ');
    if (name.isEmpty) {
      // Single OCR box containing both name and price: strip trailing amounts/qty.
      final full = row.joinedText;
      final stripped = full
          .replaceAll(RegExp(r'\b\d{1,3}(?:[., ]\d{3})+(?:[.,]00)?\b'), ' ')
          .replaceAll(RegExp(r'\b\d{4,9}(?:[.,]00)?\b'), ' ')
          .replaceAll(RegExp(r'(vnđ|vnd|đ)\b', caseSensitive: false), ' ')
          .replaceAll(RegExp(r'\s+[x*×]?\s*\d{1,2}\s*$'), ' ');
      name = _cleanItemName(stripped);
      numericText = full;
    }

    if (!_looksLikePureItemName(name)) return null;
    return _buildParsedItem(
      name: name,
      numericText: numericText,
      amounts: amounts,
    );
  }

  static String _cleanItemName(String raw) {
    var s = normalizeDisplayText(raw);
    // Strip optional leading STT + 6-14 digit EAN/UPC barcode (e.g. "1 8934609209408 Bánh Bibica")
    s = s.replaceFirst(RegExp(r'^(?:\d{1,2}\s+)?\d{6,14}\s+'), '');
    s = s.replaceFirst(_pricePrefixKw, '');
    return normalizeDisplayText(s);
  }

  _ParsedLineItem? _buildParsedItem({
    required String name,
    required String numericText,
    required List<int> amounts,
  }) {
    if (amounts.isEmpty || name.length < 2) return null;
    final amount = amounts.last;
    if (amount < 1000) return null;

    var qty = 1.0;
    var unitPrice = amount;

    if (amounts.length >= 2) {
      final candidateUnit = amounts[amounts.length - 2];
      if (candidateUnit > 0 &&
          amount >= candidateUnit &&
          amount % candidateUnit == 0) {
        final derivedQty = amount ~/ candidateUnit;
        if (derivedQty >= 1 && derivedQty <= 99) {
          qty = derivedQty.toDouble();
          unitPrice = candidateUnit;
        }
      }
    }

    // Check explicit small quantity token like "2", "2x", "x2" before the prices
    if (qty == 1.0) {
      final qtyMatch = RegExp(
        r'(?:^|\s)[x*×]?\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*[x*×]?(?:\s|$)',
      ).firstMatch(numericText);
      if (qtyMatch != null) {
        final parsedQty = double.tryParse(
          qtyMatch.group(1)!.replaceAll(',', '.'),
        );
        if (parsedQty != null && parsedQty > 0 && parsedQty <= 99) {
          final impliedUnit = (amount / parsedQty).round();
          if ((impliedUnit * parsedQty - amount).abs() <= 50) {
            qty = parsedQty;
            unitPrice = impliedUnit;
          }
        }
      }
    }

    return _ParsedLineItem(
      name: name,
      qty: qty,
      unitPrice: unitPrice,
      amount: amount,
    );
  }

  List<int> _collectRowAmounts(_VisualRow row) {
    final amounts = <int>[];
    for (final b in row.boxes) {
      amounts.addAll(parseVndAmounts(b.text));
    }
    return amounts;
  }

  bool _isPureNumericToken(String text) {
    final t = text.trim();
    if (t.isEmpty) return false;
    return RegExp(
      r'^[x*×]?\s*\d[\d.,\s]*(?:vnđ|vnd|đ)?$',
      caseSensitive: false,
    ).hasMatch(t);
  }

  bool _looksLikePureItemName(String text) {
    final cleaned = normalizeDisplayText(text);
    if (cleaned.length < 2) return false;
    if (parseVndAmounts(cleaned).isNotEmpty) return false;
    final letterCount = RegExp(r'[a-zA-Z]')
        .allMatches(stripVietnameseAccents(cleaned))
        .length;
    return letterCount >= 2;
  }

  InvoiceLineEntity _toLineEntity(
    String invoiceId,
    int index,
    _ParsedLineItem item,
  ) {
    return InvoiceLineEntity(
      id: '$invoiceId-line-$index',
      description: item.name,
      quantity: item.qty,
      unitPriceMinor: item.unitPrice,
      totalMinor: item.amount,
    );
  }

  /// Extracts plausible VND integer amounts (`1,000 <= v <= 500,000,000`) from a line,
  /// normalizing spaces (`"75 000"` -> `75000`), currency suffixes (`đ`/`VNĐ`), and `.00` decimals.
  static List<int> parseVndAmounts(String text) {
    // Strip dates and times so they are never mistaken for amounts
    var cleaned = text.replaceAll(
      RegExp(r'\b\d{1,2}[/:.-]\d{1,2}[/:.-]\d{2,4}\b'),
      ' ',
    );
    cleaned = cleaned.replaceAll(
      RegExp(r'\b\d{1,2}\s*:\s*\d{2}(?:\s*:\s*\d{2})?\b'),
      ' ',
    );
    cleaned = cleaned.replaceAll(
      RegExp(r'(vnđ|vnd|đ)', caseSensitive: false),
      ' ',
    );

    final matches = RegExp(
      r'(?<![0-9])(\d{1,3}(?:[., ]\d{3})+(?:[.,]00)?|\d{4,9}(?:[.,]00)?)(?![0-9])',
    ).allMatches(cleaned);

    final out = <int>[];
    for (final m in matches) {
      var token = m.group(1)!.trim();
      token = token.replaceFirst(RegExp(r'[.,]00$'), '');
      final digits = token.replaceAll(RegExp(r'[^0-9]'), '');
      if (digits.isEmpty || digits.startsWith('0')) continue;
      final value = int.tryParse(digits);
      if (value != null && value >= 1000 && value <= 500000000) {
        out.add(value);
      }
    }
    return out;
  }

  static String normalizeDisplayText(String raw) {
    return raw
        .replaceAll(RegExp(r'\s+'), ' ')
        .replaceAllMapped(RegExp(r'\s*([.,;:])\s*'), (m) => '${m.group(1)!} ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }

  static String stripVietnameseAccents(String input) =>
      VietnameseText.stripAccents(input);
}

class _VisualRow {
  _VisualRow(this.boxes);

  final List<LocalOcrBoxLine> boxes;

  double get yc => boxes.fold<double>(0.0, (s, b) => s + b.yc) / boxes.length;
  double get height => boxes.fold<double>(0.0, (m, b) => math.max(m, b.height));
  String get joinedText =>
      boxes.map((b) => b.text.trim()).where((s) => s.isNotEmpty).join(' ');

  void add(LocalOcrBoxLine box) => boxes.add(box);
  void sortHorizontal() => boxes.sort((a, b) => a.xc.compareTo(b.xc));
}

class _ParsedLineItem {
  const _ParsedLineItem({
    required this.name,
    required this.qty,
    required this.unitPrice,
    required this.amount,
  });

  final String name;
  final double qty;
  final int unitPrice;
  final int amount;
}

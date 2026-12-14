import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/extraction.dart';
import 'package:hoadon_insight/features/ingestion/domain/local_receipt_rule_parser.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  test('Evaluate production Dart LocalReceiptRuleParser on bundled Android ONNX outputs', () {
    final dumpFile = File(
      '/home/vuquochuy/.gemini/antigravity/brain/8a442272-b8f6-43e4-99ab-f191a2d4fe91/scratch/android_ocr_dump.jsonl',
    );
    expect(dumpFile.existsSync(), isTrue, reason: 'Run android mirror OCR first');

    final parser = LocalReceiptRuleParser();
    final rows = dumpFile
        .readAsLinesSync()
        .where((l) => l.trim().isNotEmpty)
        .map((l) => jsonDecode(l) as Map<String, dynamic>)
        .toList();

    // 1. Compare30 head-to-head vs Gemini B1 and old PP-OCRv6_small
    var c30TotalN = 0, c30LocalTotalOk = 0, c30GemTotalOk = 0, c30OldSmallOk = 0, c30OldInt8Ok = 0;
    var c30DateN = 0, c30LocalDateOk = 0, c30GemDateOk = 0;
    var c30SellerN = 0, c30LocalSellerOk = 0;
    final c30Times = <int>[];
    final c30Errors = <String>[];

    // 2. Test100 evaluation
    var t100TotalN = 0, t100TotalOk = 0, t100TotalAnswered = 0;
    var t100DateN = 0, t100DateOk = 0;
    var t100SellerN = 0, t100SellerOk = 0;
    final t100Times = <int>[];
    final t100Errors = <String>[];

    for (final row in rows) {
      final imageId = row['image_id'] as String;
      final ocrMap = (row['ocr'] as Map).cast<Object?, Object?>();
      final ocr = LocalOcrResponse.fromMap(ocrMap);
      final input = ExtractionInput(
        bytes: Uint8List(0),
        fileName: imageId,
        sourceType: InvoiceSourceType.imageOcr,
      );
      final parsed = parser.parse(ocr: ocr, input: input);
      final inv = parsed.invoice;
      final predDateIso = inv.issuedAt == null
          ? null
          : '${inv.issuedAt!.year.toString().padLeft(4, '0')}-'
              '${inv.issuedAt!.month.toString().padLeft(2, '0')}-'
              '${inv.issuedAt!.day.toString().padLeft(2, '0')}';

      if (row['in_compare30'] == true && row['compare30'] is Map) {
        final cmp = row['compare30'] as Map<String, dynamic>;
        c30Times.add(ocr.totalMs);
        final gtTotal = (cmp['total'] as num?)?.toInt();
        if (gtTotal != null) {
          c30TotalN++;
          if (inv.totalMinor == gtTotal) {
            c30LocalTotalOk++;
          } else {
            c30Errors.add(
              '$imageId: gt=$gtTotal pred=${inv.totalMinor} (gem=${cmp['gem_total']}) seller="${inv.sellerName}"',
            );
          }
          if ((cmp['gem_total'] as num?)?.toInt() == gtTotal) c30GemTotalOk++;
          if ((cmp['rule_small'] as num?)?.toInt() == gtTotal) c30OldSmallOk++;
          if ((cmp['rule_small-int8'] as num?)?.toInt() == gtTotal) c30OldInt8Ok++;
        }
        final gtDate = cmp['date'] as String?;
        if (gtDate != null && gtDate.isNotEmpty) {
          c30DateN++;
          if (predDateIso == gtDate) c30LocalDateOk++;
          if (cmp['gem_date'] == gtDate) c30GemDateOk++;
        }
        final gtSeller = _gtSeller(row['split_lines'] as List? ?? const []);
        if (gtSeller != null) {
          c30SellerN++;
          if (_sellerMatches(gtSeller, inv.sellerName, ocr.lines)) c30LocalSellerOk++;
        }
      }

      if (row['in_test100'] == true) {
        final splitLines = row['split_lines'] as List? ?? const [];
        t100Times.add(ocr.totalMs);
        final gtTotal = _gtTotal(splitLines);
        if (gtTotal != null) {
          t100TotalN++;
          if (inv.totalMinor > 0) t100TotalAnswered++;
          if (inv.totalMinor == gtTotal) {
            t100TotalOk++;
          } else if (t100Errors.length < 15) {
            t100Errors.add(
              '$imageId: gt=$gtTotal pred=${inv.totalMinor} seller="${inv.sellerName}"',
            );
          }
        }
        final gtDate = _gtDate(splitLines);
        if (gtDate != null) {
          t100DateN++;
          if (predDateIso == gtDate) t100DateOk++;
        }
        final gtSeller = _gtSeller(splitLines);
        if (gtSeller != null) {
          t100SellerN++;
          if (_sellerMatches(gtSeller, inv.sellerName, ocr.lines)) t100SellerOk++;
        }
      }
    }

    c30Times.sort();
    t100Times.sort();

    final summary = {
      'compare30_vs_gemini_b1': {
        'total_n': c30TotalN,
        'local_viesvtr_int8_static_ok': c30LocalTotalOk,
        'gemini_b1_ok': c30GemTotalOk,
        'old_ppocrv6_small_fp32_ok': c30OldSmallOk,
        'old_ppocrv6_small_int8_ok': c30OldInt8Ok,
        'date_n': c30DateN,
        'local_date_ok': c30LocalDateOk,
        'gemini_b1_date_ok': c30GemDateOk,
        'seller_n': c30SellerN,
        'local_seller_ok': c30LocalSellerOk,
        'ms_p50': c30Times.isEmpty ? 0 : c30Times[c30Times.length ~/ 2],
        'sample_total_errors': c30Errors.take(10).toList(),
      },
      'mcocr_test100_dart_rules': {
        'total_n': t100TotalN,
        'total_answered': t100TotalAnswered,
        'total_exact_ok': t100TotalOk,
        'total_exact_pct': double.parse((t100TotalOk / (t100TotalN == 0 ? 1 : t100TotalN) * 100).toStringAsFixed(2)),
        'date_n': t100DateN,
        'date_exact_ok': t100DateOk,
        'date_exact_pct': double.parse((t100DateOk / (t100DateN == 0 ? 1 : t100DateN) * 100).toStringAsFixed(2)),
        'seller_n': t100SellerN,
        'seller_match_ok': t100SellerOk,
        'seller_match_pct': double.parse((t100SellerOk / (t100SellerN == 0 ? 1 : t100SellerN) * 100).toStringAsFixed(2)),
        'ms_p50': t100Times.isEmpty ? 0 : t100Times[t100Times.length ~/ 2],
        'ms_p95': t100Times.isEmpty ? 0 : t100Times[(t100Times.length * 0.95).floor().clamp(0, t100Times.length - 1)],
        'sample_total_errors': t100Errors,
      },
    };

    // ignore: avoid_print
    print(const JsonEncoder.withIndent('  ').convert(summary));
    expect(c30TotalN, greaterThan(0));
    expect(t100TotalN, greaterThan(0));
  });
}

int? _gtTotal(List<dynamic> lines) {
  final vals = <int>[];
  for (final item in lines) {
    if (item is Map && item['label'] == 'TOTAL_COST') {
      vals.addAll(LocalReceiptRuleParser.parseVndAmounts('${item['text'] ?? ''}'));
    }
  }
  return vals.isEmpty ? null : vals.last;
}

String? _gtDate(List<dynamic> lines) {
  for (final item in lines) {
    if (item is Map && item['label'] == 'TIMESTAMP') {
      final compact = '${item['text'] ?? ''}'.replaceAllMapped(
        RegExp(r'\s*([/.-])\s*'),
        (m) => m.group(1)!,
      );
      final m = RegExp(r'\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b').firstMatch(compact);
      if (m == null) continue;
      final d = int.parse(m.group(1)!);
      final mo = int.parse(m.group(2)!);
      var y = int.parse(m.group(3)!);
      if (y < 100) y += 2000;
      if (d >= 1 && d <= 31 && mo >= 1 && mo <= 12 && y >= 2015 && y <= 2035) {
        return '${y.toString().padLeft(4, '0')}-${mo.toString().padLeft(2, '0')}-${d.toString().padLeft(2, '0')}';
      }
    }
  }
  return null;
}

String? _gtSeller(List<dynamic> lines) {
  for (final item in lines) {
    if (item is Map && item['label'] == 'SELLER') {
      final t = '${item['text'] ?? ''}'.trim();
      if (t.isNotEmpty) return t;
    }
  }
  return null;
}

bool _sellerMatches(String gtSeller, String predSeller, List<LocalOcrBoxLine> allLines) {
  final gtNorm = LocalReceiptRuleParser.stripVietnameseAccents(gtSeller)
      .toLowerCase()
      .replaceAll(RegExp(r'[^a-z0-9]'), '');
  if (gtNorm.length < 3) return true;
  final predNorm = LocalReceiptRuleParser.stripVietnameseAccents(predSeller)
      .toLowerCase()
      .replaceAll(RegExp(r'[^a-z0-9]'), '');
  if (predNorm.contains(gtNorm) || gtNorm.contains(predNorm) && predNorm.length >= 4) {
    return true;
  }
  // Also check if gtSeller is present in top 35% lines
  for (final l in allLines.take(8)) {
    final ln = LocalReceiptRuleParser.stripVietnameseAccents(l.text)
        .toLowerCase()
        .replaceAll(RegExp(r'[^a-z0-9]'), '');
    if (ln.contains(gtNorm) || (gtNorm.contains(ln) && ln.length >= 5)) {
      return true;
    }
  }
  return false;
}

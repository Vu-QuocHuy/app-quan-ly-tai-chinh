// Debug helper: prints extracted fields for given image ids from an OCR dump.
//   OCR_DUMPS=... DBG_IDS=id1,id2 flutter test tool/debug_one_test.dart --no-pub
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/local_receipt_rule_parser.dart';

void main() {
  test('debug', () {
    final env = Platform.environment;
    final ids = (env['DBG_IDS'] ?? '').split(',').where((e) => e.isNotEmpty).map((e) => e.startsWith('mcocr') || e.contains('.') ? e : 'mcocr_public_$e.jpg').toSet();
    final parser = LocalReceiptRuleParser();
    for (final p in (env['OCR_DUMPS'] ?? '').split(',')) {
      for (final l in File(p).readAsLinesSync()) {
        if (l.trim().isEmpty) continue;
        final m = jsonDecode(l) as Map<String, dynamic>;
        if (!ids.contains(m['image_id'])) continue;
        final ocr = LocalOcrResponse.fromMap((m['ocr'] as Map).cast<Object?, Object?>());
        final f = parser.extractFields(ocr);
        // ignore: avoid_print
        print('${m['image_id']} total=${f.totalMinor} (${f.totalConfidence.name}) ${f.totalEvidence} | date=${f.issuedAt} raw="${f.dateRaw}" | seller="${f.sellerName}" | addr="${f.sellerAddress}"');
      }
    }
  });
}

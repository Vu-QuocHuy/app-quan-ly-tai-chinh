// Field-level evaluation of the local receipt parser on OCR dumps.
//
// Run (from repo root):
//   OCR_DUMPS=artifacts/ocr4/dumps/dev_existing.jsonl \
//   OUT=artifacts/ocr4/report_dev.json \
//   flutter test tool/eval_fields_test.dart --no-pub
//
// Env:
//   OCR_DUMPS  comma-separated JSONL files ({image_id, ocr:{...}} per line)
//   SPLIT      ground truth file (default artifacts/ocr_step1/split.jsonl)
//   IDS        optional JSON file; IDS_KEY picks the list inside it (e.g. locked_test)
//   OUT        where to write the JSON report (default artifacts/ocr4/report.json)
//
// Ground truth is the human annotation in split.jsonl (total, date, seller, ADDRESS lines).
// Correct means: total exact VND; seller_lenient also accepts containment or similarity >= 0.75 (annotation text is often a longer multi-line string); date exact y-m-d; seller similarity >= 0.90;
// address similarity >= 0.80 (similarity = 1 - Levenshtein / max length, accent-insensitive).
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/local_receipt_rule_parser.dart';

String _norm(String s) {
  final t = LocalReceiptRuleParser.stripVietnameseAccents(s).toLowerCase();
  return t.replaceAll(RegExp(r'[^a-z0-9]+'), ' ').trim();
}

double _sim(String a, String b) {
  final x = _norm(a);
  final y = _norm(b);
  if (x.isEmpty && y.isEmpty) return 1.0;
  if (x.isEmpty || y.isEmpty) return 0.0;
  var prev = List<int>.generate(y.length + 1, (i) => i);
  for (var i = 1; i <= x.length; i++) {
    final cur = List<int>.filled(y.length + 1, 0);
    cur[0] = i;
    for (var j = 1; j <= y.length; j++) {
      final cost = x[i - 1] == y[j - 1] ? 0 : 1;
      cur[j] = [prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost].reduce((p, q) => p < q ? p : q);
    }
    prev = cur;
  }
  return 1.0 - prev[y.length] / (x.length > y.length ? x.length : y.length);
}

String _iso(DateTime? d) => d == null
    ? ''
    : '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

typedef _AddrBox = ({double x1, double y1, double x2, double y2, double yc, String text});

_AddrBox _rotateAddrBox(double x1, double y1, double x2, double y2, int rot, double w, double h, String text) {
  double rx1 = x1, ry1 = y1, rx2 = x2, ry2 = y2;
  if (rot == 90) {
    rx1 = w - y2;
    rx2 = w - y1;
    ry1 = x1;
    ry2 = x2;
  } else if (rot == 180) {
    rx1 = w - x2;
    rx2 = w - x1;
    ry1 = h - y2;
    ry2 = h - y1;
  } else if (rot == 270) {
    rx1 = y1;
    rx2 = y2;
    ry1 = h - x2;
    ry2 = h - x1;
  }
  final nx1 = math.min(rx1, rx2);
  final nx2 = math.max(rx1, rx2);
  final ny1 = math.min(ry1, ry2);
  final ny2 = math.max(ry1, ry2);
  return (x1: nx1, y1: ny1, x2: nx2, y2: ny2, yc: 0.5 * (ny1 + ny2), text: text);
}

double _xOverlapRatio(_AddrBox a, _AddrBox b) {
  final inter = math.max(0.0, math.min(a.x2, b.x2) - math.max(a.x1, b.x1));
  final minW = math.max(1.0, math.min(a.x2 - a.x1, b.x2 - b.x1));
  return inter / minW;
}

String _gtAddress(Map<String, dynamic> row, LocalOcrResponse ocr) {
  final rot = ((ocr.rotation % 360) + 360) % 360;
  final w = ocr.imageWidth.toDouble();
  final h = ocr.imageHeight.toDouble();
  final boxes = <_AddrBox>[];
  for (final l in (row['lines'] as List? ?? const [])) {
    final m = l as Map<String, dynamic>;
    if (m['label'] != 'ADDRESS') continue;
    final seg = (m['segmentation'] as List?)?.first as List?;
    if (seg == null || seg.length < 4) continue;
    var xs = <double>[], ys = <double>[];
    for (var i = 0; i + 1 < seg.length; i += 2) {
      xs.add((seg[i] as num).toDouble());
      ys.add((seg[i + 1] as num).toDouble());
    }
    boxes.add(_rotateAddrBox(
      xs.reduce(math.min),
      ys.reduce(math.min),
      xs.reduce(math.max),
      ys.reduce(math.max),
      rot,
      w,
      h,
      (m['text'] as String).trim(),
    ));
  }
  if (boxes.isEmpty) return '';

  final heights = boxes.map((b) => math.max(1.0, b.y2 - b.y1)).toList()..sort();
  final mid = heights.length ~/ 2;
  final medH = heights.length.isOdd ? heights[mid] : 0.5 * (heights[mid - 1] + heights[mid]);
  final rowThresh = math.max(6.0, 0.50 * medH);

  boxes.sort((a, b) => a.yc != b.yc ? a.yc.compareTo(b.yc) : a.x1.compareTo(b.x1));
  final rows = <List<_AddrBox>>[];
  final rowMeans = <double>[];
  for (final box in boxes) {
    var canMerge = false;
    if (rows.isNotEmpty && (box.yc - rowMeans.last).abs() <= rowThresh) {
      canMerge = rows.last.every((b) => _xOverlapRatio(box, b) < 0.30);
    }
    if (canMerge) {
      rows.last.add(box);
      rowMeans[rowMeans.length - 1] =
          rows.last.map((b) => b.yc).reduce((a, b) => a + b) / rows.last.length;
    } else {
      rows.add([box]);
      rowMeans.add(box.yc);
    }
  }
  final out = <String>[];
  for (final r in rows) {
    r.sort((a, b) => a.x1.compareTo(b.x1));
    out.addAll(r.map((b) => b.text));
  }
  return out.join(' ');
}

void main() {
  test('field-level evaluation', () {
    final env = Platform.environment;
    final dumps = (env['OCR_DUMPS'] ?? 'artifacts/ocr4/dumps/dev_existing.jsonl').split(',');
    final splitPath = env['SPLIT'] ?? 'artifacts/ocr_step1/split.jsonl';
    final outPath = env['OUT'] ?? 'artifacts/ocr4/report.json';

    final gt = <String, Map<String, dynamic>>{};
    for (final l in File(splitPath).readAsLinesSync()) {
      if (l.trim().isEmpty) continue;
      final m = jsonDecode(l) as Map<String, dynamic>;
      gt[m['image_id'] as String] = m;
    }

    Set<String>? only;
    if (env['IDS'] != null) {
      final j = jsonDecode(File(env['IDS']!).readAsStringSync()) as Map<String, dynamic>;
      only = (j[env['IDS_KEY'] ?? 'locked_test'] as List).cast<String>().toSet();
    }

    final rows = <String, Map<String, dynamic>>{};
    for (final p in dumps) {
      for (final l in File(p).readAsLinesSync()) {
        if (l.trim().isEmpty) continue;
        final m = jsonDecode(l) as Map<String, dynamic>;
        rows[m['image_id'] as String] = m;
      }
    }

    final parser = LocalReceiptRuleParser();
    final stats = <String, List<int>>{
      'total': [0, 0, 0],
      'date': [0, 0, 0],
      'seller': [0, 0, 0],
      'seller_lenient': [0, 0, 0],
      'address': [0, 0, 0],
    }; // [n_with_gt, answered, correct]
    final errors = <Map<String, dynamic>>[];
    final perImage = <Map<String, dynamic>>[];
    var images = 0;
    final msList = <int>[];

    for (final e in rows.entries) {
      final id = e.key;
      final g = gt[id];
      if (g == null) continue;
      if (only != null && !only.contains(id)) continue;
      images++;
      final ocr = LocalOcrResponse.fromMap((e.value['ocr'] as Map).cast<Object?, Object?>());
      msList.add(ocr.totalMs);
      final fields = parser.extractFields(ocr);

      final rec = <String, dynamic>{'image_id': id, 'confidence': fields.totalConfidence.name};

      final gTotal = (g['total'] as num?)?.toInt();
      rec['gt_total'] = gTotal;
      rec['pred_total'] = fields.totalMinor;
      rec['total_evidence'] = fields.totalEvidence;
      if (gTotal != null && gTotal > 0) {
        final s = stats['total']!;
        s[0]++;
        final ok = fields.totalMinor == gTotal;
        if (fields.totalMinor > 0) s[1]++;
        if (ok) s[2]++;
        rec['total_ok'] = ok;
        if (!ok) errors.add({'image_id': id, 'field': 'total', 'gt': gTotal, 'pred': fields.totalMinor, 'conf': fields.totalConfidence.name, 'evidence': fields.totalEvidence});
      }
      final gDate = g['date'] as String?;
      rec['gt_date'] = gDate;
      rec['pred_date'] = _iso(fields.issuedAt);
      if (gDate != null && gDate.isNotEmpty) {
        final s = stats['date']!;
        s[0]++;
        final pred = _iso(fields.issuedAt);
        if (pred.isNotEmpty) s[1]++;
        final ok = pred == gDate;
        if (ok) s[2]++;
        rec['date_ok'] = ok;
        if (!ok) errors.add({'image_id': id, 'field': 'date', 'gt': gDate, 'pred': pred, 'raw': fields.dateRaw});
      }
      final gSeller = g['seller'] as String?;
      rec['gt_seller'] = gSeller;
      rec['pred_seller'] = fields.sellerName;
      if (gSeller != null && gSeller.trim().isNotEmpty) {
        final s = stats['seller']!;
        s[0]++;
        if (fields.sellerName.isNotEmpty) s[1]++;
        final sim = _sim(fields.sellerName, gSeller);
        final ok = sim >= 0.90;
        if (ok) s[2]++;
        final x = _norm(fields.sellerName), y = _norm(gSeller);
        final lenient = sim >= 0.75 || (x.length >= 4 && y.contains(x)) || (y.length >= 4 && x.contains(y));
        final sl = stats['seller_lenient']!;
        sl[0]++;
        if (fields.sellerName.isNotEmpty) sl[1]++;
        if (lenient) sl[2]++;
        rec['seller_ok'] = ok;
        rec['seller_lenient_ok'] = lenient;
        if (!ok) errors.add({'image_id': id, 'field': 'seller', 'gt': gSeller, 'pred': fields.sellerName, 'sim': double.parse(sim.toStringAsFixed(2))});
      }
      final gAddr = _gtAddress(g, ocr);
      rec['gt_address'] = gAddr;
      rec['pred_address'] = fields.sellerAddress ?? '';
      if (gAddr.isNotEmpty) {
        final s = stats['address']!;
        s[0]++;
        if ((fields.sellerAddress ?? '').isNotEmpty) s[1]++;
        final sim = _sim(fields.sellerAddress ?? '', gAddr);
        final ok = sim >= 0.80;
        if (ok) s[2]++;
        rec['address_ok'] = ok;
        if (!ok) errors.add({'image_id': id, 'field': 'address', 'gt': gAddr, 'pred': fields.sellerAddress ?? '', 'sim': double.parse(sim.toStringAsFixed(2))});
      }
      perImage.add(rec);
    }

    // Confidence-tier precision for total: of the receipts the parser would auto-accept (high), how many are right.
    final tiers = <String, List<int>>{};
    for (final r in perImage) {
      if (!r.containsKey('total_ok')) continue;
      final t = tiers.putIfAbsent(r['confidence'] as String, () => [0, 0]);
      t[0]++;
      if (r['total_ok'] == true) t[1]++;
    }

    Map<String, dynamic> field(String k) {
      final s = stats[k]!;
      return {
        'n': s[0],
        'answered': s[1],
        'correct': s[2],
        'accuracy_pct': s[0] == 0 ? null : double.parse((100.0 * s[2] / s[0]).toStringAsFixed(2)),
      };
    }

    // Address is optional for expense tracking. Keep four-field scores for comparison.
    Map<String, dynamic> joint(String sellerKey, {bool includeAddress = false}) {
      final keys = [
        'total_ok',
        'date_ok',
        sellerKey,
        if (includeAddress) 'address_ok',
      ];
      final complete = perImage.where((r) => keys.every(r.containsKey)).toList();
      final correct = complete.where((r) => keys.every((k) => r[k] == true)).length;
      return {
        'n': complete.length,
        'correct': correct,
        'accuracy_pct': complete.isEmpty ? null : double.parse((100 * correct / complete.length).toStringAsFixed(2)),
      };
    }
    msList.sort();
    final report = {
      'images': images,
      'all_three': joint('seller_ok'),
      'all_three_lenient': joint('seller_lenient_ok'),
      'all_four': joint('seller_ok', includeAddress: true),
      'all_four_lenient': joint('seller_lenient_ok', includeAddress: true),
      'per_image': perImage,
      'dumps': dumps,
      'ids_filter': env['IDS'] != null ? '${env['IDS']}#${env['IDS_KEY'] ?? 'locked_test'}' : null,
      'total': field('total'),
      'date': field('date'),
      'seller': field('seller'),
      'seller_lenient': field('seller_lenient'),
      'address': field('address'),
      'total_by_confidence': {
        for (final t in tiers.entries) t.key: {'n': t.value[0], 'correct': t.value[1], 'precision_pct': double.parse((100.0 * t.value[1] / t.value[0]).toStringAsFixed(2))},
      },
      'ocr_ms_p50': msList.isEmpty ? null : msList[msList.length ~/ 2],
      'errors': errors,
    };
    File(outPath).createSync(recursive: true);
    File(outPath).writeAsStringSync(const JsonEncoder.withIndent(' ').convert(report));
    // ignore: avoid_print
    print(const JsonEncoder.withIndent(' ').convert({...report}..remove('errors')..remove('per_image')));
  });
}

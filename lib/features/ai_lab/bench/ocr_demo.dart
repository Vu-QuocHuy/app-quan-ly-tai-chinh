import 'dart:io';

import 'package:flutter/foundation.dart';

import '../../ingestion/domain/local_receipt_rule_parser.dart';
import '../../ingestion/domain/receipt_field_extractor.dart';
import 'device_bench_channel.dart';

/// Figures of the original Gemini receipt reader, measured on the same 30
/// MC-OCR receipts before its code was removed (report, Table 3.5). The
/// demo shows them as a fixed reference: that path cannot run any more.
abstract final class GeminiBaseline {
  static const int p50Ms = 11300;
  static const int p95Ms = 27200;
  static const int tokens = 3305;
  static const int quotaUnits = 5;
}

/// The two on-device ways of reading one receipt that the demo compares.
enum OcrDemoMode {
  /// Before: lines recognised one after another, 4 intra-op threads each.
  sequential(
    recWorkers: 1,
    title: 'Trước tối ưu',
    detail: 'đọc lần lượt từng dòng',
  ),

  /// After: 4 lines recognised at once, one thread each.
  parallel(recWorkers: 4, title: 'Sau tối ưu', detail: '4 dòng cùng lúc');

  const OcrDemoMode({
    required this.recWorkers,
    required this.title,
    required this.detail,
  });

  final int recWorkers;
  final String title;
  final String detail;

  static const int threads = 4;
}

/// Ground truth of one receipt, from `bench/ocr/labels.csv`.
@immutable
class OcrDemoLabel {
  const OcrDemoLabel({this.totalMinor, this.date, this.seller = ''});

  final int? totalMinor;

  /// `YYYY-MM-DD`.
  final String? date;
  final String seller;

  /// Reads `file,total,date,seller` rows keyed by file name. Quoted fields
  /// with commas are supported; unknown columns are ignored.
  static Map<String, OcrDemoLabel> parseCsv(String text) {
    final rows = text
        .split(RegExp(r'\r?\n'))
        .where((line) => line.trim().isNotEmpty)
        .map(_splitCsvLine)
        .toList();
    if (rows.isEmpty) return const {};
    final header = rows.first.map((c) => c.trim().toLowerCase()).toList();
    int col(List<String> names) => header.indexWhere((h) => names.contains(h));
    final fileCol = col(['file', 'image_id', 'img_id']);
    final totalCol = col(['total']);
    final dateCol = col(['date']);
    final sellerCol = col(['seller']);
    if (fileCol < 0) return const {};
    String at(List<String> row, int i) =>
        i >= 0 && i < row.length ? row[i].trim() : '';
    final out = <String, OcrDemoLabel>{};
    for (final row in rows.skip(1)) {
      final file = at(row, fileCol);
      if (file.isEmpty) continue;
      final total = at(row, totalCol).replaceAll(RegExp(r'[^0-9]'), '');
      final date = at(row, dateCol);
      out[file] = OcrDemoLabel(
        totalMinor: total.isEmpty ? null : int.tryParse(total),
        date: date.isEmpty ? null : date,
        seller: at(row, sellerCol),
      );
    }
    return out;
  }

  static List<String> _splitCsvLine(String line) {
    final cells = <String>[];
    final cell = StringBuffer();
    var quoted = false;
    for (var i = 0; i < line.length; i++) {
      final ch = line[i];
      if (quoted) {
        if (ch == '"' && i + 1 < line.length && line[i + 1] == '"') {
          cell.write('"');
          i++;
        } else if (ch == '"') {
          quoted = false;
        } else {
          cell.write(ch);
        }
      } else if (ch == '"') {
        quoted = true;
      } else if (ch == ',') {
        cells.add(cell.toString());
        cell.clear();
      } else {
        cell.write(ch);
      }
    }
    cells.add(cell.toString());
    return cells;
  }
}

/// Fields the demo shows for one reading.
@immutable
class OcrDemoFields {
  const OcrDemoFields({
    required this.totalMinor,
    required this.date,
    required this.seller,
    required this.lineCount,
  });

  factory OcrDemoFields.from(ReceiptFields fields, int lineCount) =>
      OcrDemoFields(
        totalMinor: fields.totalMinor,
        date: isoDate(fields.issuedAt),
        seller: fields.sellerName,
        lineCount: lineCount,
      );

  final int totalMinor;
  final String? date;
  final String seller;
  final int lineCount;

  @override
  bool operator ==(Object other) =>
      other is OcrDemoFields &&
      other.totalMinor == totalMinor &&
      other.date == date &&
      other.seller == seller &&
      other.lineCount == lineCount;

  @override
  int get hashCode => Object.hash(totalMinor, date, seller, lineCount);

  bool? totalCorrect(OcrDemoLabel? label) =>
      label?.totalMinor == null ? null : label!.totalMinor == totalMinor;

  bool? dateCorrect(OcrDemoLabel? label) =>
      label?.date == null ? null : label!.date == date;

  bool? sellerCorrect(OcrDemoLabel? label) =>
      label == null || label.seller.isEmpty
      ? null
      : sellerMatches(seller, label.seller);

  static String? isoDate(DateTime? d) => d == null
      ? null
      : '${d.year.toString().padLeft(4, '0')}-'
            '${d.month.toString().padLeft(2, '0')}-'
            '${d.day.toString().padLeft(2, '0')}';
}

/// Same rule as `seller_match` in tool/device_bench/summarize_device_bench.py
/// so the demo and the report score store names alike.
bool sellerMatches(String predicted, String gold) {
  String loose(String s) => LocalReceiptRuleParser.stripVietnameseAccents(
    s,
  ).toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), ' ').trim();
  final x = loose(predicted);
  final y = loose(gold);
  if (x.isEmpty) return false;
  final similarity =
      1.0 - _levenshtein(x, y) / (x.length > y.length ? x.length : y.length);
  return similarity >= 0.75 ||
      (x.length >= 4 && y.contains(x)) ||
      (y.length >= 4 && x.contains(y));
}

int _levenshtein(String a, String b) {
  var prev = List<int>.generate(b.length + 1, (i) => i);
  for (var i = 1; i <= a.length; i++) {
    final cur = List<int>.filled(b.length + 1, 0)..[0] = i;
    for (var j = 1; j <= b.length; j++) {
      final cost = a[i - 1] == b[j - 1] ? 0 : 1;
      cur[j] = [
        prev[j] + 1,
        cur[j - 1] + 1,
        prev[j - 1] + cost,
      ].reduce((m, v) => v < m ? v : m);
    }
    prev = cur;
  }
  return prev[b.length];
}

/// One mode's result on one receipt.
@immutable
class OcrDemoResult {
  const OcrDemoResult({
    required this.mode,
    required this.wallMs,
    required this.runsMs,
    required this.recMs,
    required this.fields,
    required this.warmedUp,
  });

  final OcrDemoMode mode;

  /// Median of [runsMs]: the time the demo reports.
  final int wallMs;
  final List<int> runsMs;

  /// Recognition step of the median run.
  final int recMs;
  final OcrDemoFields fields;

  /// A model-loading run was made first and left out of [runsMs].
  final bool warmedUp;
}

/// Runs both modes on the same image, through the same native engine the
/// bench uses, and extracts fields with the app's parser.
class OcrDemoRunner {
  OcrDemoRunner(this.backend, {LocalReceiptRuleParser? parser})
    : _parser = parser ?? LocalReceiptRuleParser();

  final DeviceBenchBackend backend;
  final LocalReceiptRuleParser _parser;

  Future<OcrBenchRun> _once(String path, OcrDemoMode mode) => backend.ocr(
    path,
    threads: OcrDemoMode.threads,
    recWorkers: mode.recWorkers,
  );

  /// Loads the engines of every mode by reading [path] once with each, so
  /// the first comparison in front of an audience is already warm.
  Future<void> warmUp(String path) async {
    for (final mode in OcrDemoMode.values) {
      await _once(path, mode);
    }
  }

  /// Reads [path] with [mode] [repeats] times (after one loading run when
  /// the engine was cold) and reports the median.
  ///
  /// [onLoaded] fires when a loading run has finished and timing restarts,
  /// so a live clock can leave the model loading out.
  Future<OcrDemoResult> run(
    String path,
    OcrDemoMode mode, {
    int repeats = 1,
    VoidCallback? onLoaded,
  }) async {
    Future<OcrBenchRun> once() => _once(path, mode);
    var first = await once();
    final warmedUp = first.coldStart;
    final runs = <OcrBenchRun>[];
    if (warmedUp) {
      onLoaded?.call();
    } else {
      runs.add(first);
    }
    while (runs.length < repeats.clamp(1, 9)) {
      first = await once();
      runs.add(first);
    }
    final sorted = [...runs]..sort((a, b) => a.wallMs.compareTo(b.wallMs));
    final median = sorted[(sorted.length - 1) ~/ 2];
    final response = median.response;
    return OcrDemoResult(
      mode: mode,
      wallMs: median.wallMs,
      runsMs: [for (final r in runs) r.wallMs],
      recMs: response.recMs,
      fields: OcrDemoFields.from(
        _parser.extractFields(response),
        response.lines.length,
      ),
      warmedUp: warmedUp,
    );
  }
}

/// Copies an image picked from the gallery or camera into `bench/demo`, the
/// only place the native engine accepts files from.
Future<File> copyIntoBench(File source, Directory benchRoot) async {
  final dir = Directory('${benchRoot.path}/demo');
  await dir.create(recursive: true);
  final name = source.uri.pathSegments.last;
  final dot = name.lastIndexOf('.');
  final ext = dot < 0 ? '.jpg' : name.substring(dot).toLowerCase();
  final target = File(
    '${dir.path}/demo_${DateTime.now().millisecondsSinceEpoch}$ext',
  );
  return source.copy(target.path);
}

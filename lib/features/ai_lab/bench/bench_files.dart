import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:flutter/foundation.dart';

/// One CSV cell: quoted when it holds a comma, quote or line break.
String benchCsvCell(Object? value) {
  final text = value == null ? '' : '$value';
  if (text.contains(RegExp('[,"\r\n]'))) {
    return '"${text.replaceAll('"', '""')}"';
  }
  return text;
}

String benchCsvLine(Iterable<Object?> cells) =>
    cells.map(benchCsvCell).join(',');

/// Minimal RFC 4180 reader (quoted cells, doubled quotes, CRLF). The first
/// row is the header; rows become `{column: value}`.
List<Map<String, String>> parseBenchCsv(String text) {
  final rows = <List<String>>[];
  var row = <String>[];
  final cell = StringBuffer();
  var quoted = false;
  for (var i = 0; i < text.length; i++) {
    final char = text[i];
    if (quoted) {
      if (char == '"') {
        if (i + 1 < text.length && text[i + 1] == '"') {
          cell.write('"');
          i++;
        } else {
          quoted = false;
        }
      } else {
        cell.write(char);
      }
    } else if (char == '"') {
      quoted = true;
    } else if (char == ',') {
      row.add(cell.toString());
      cell.clear();
    } else if (char == '\n' || char == '\r') {
      if (char == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++;
      row.add(cell.toString());
      cell.clear();
      if (row.any((value) => value.isNotEmpty)) rows.add(row);
      row = <String>[];
    } else {
      cell.write(char);
    }
  }
  row.add(cell.toString());
  if (row.any((value) => value.isNotEmpty)) rows.add(row);
  if (rows.isEmpty) return const [];
  final header = rows.first
      .map((name) => name.trim().replaceAll('﻿', ''))
      .toList();
  return [
    for (final values in rows.skip(1))
      {
        for (var i = 0; i < header.length; i++)
          header[i]: i < values.length ? values[i] : '',
      },
  ];
}

/// What was found in `<external files>/bench` (filled with `adb push`).
///
/// ```
/// bench/ocr/*.jpg|png        receipt images (labels.csv / split.jsonl optional)
/// bench/models/*.onnx        extra recognizer files, e.g. viesvtr_fp32.onnx
/// bench/voice/*.wav          16 kHz mono PCM16 clips
/// bench/voice/transcripts.csv  file,text[,expected_route]
/// ```
@immutable
class BenchDataset {
  const BenchDataset({
    required this.root,
    this.ocrImages = const [],
    this.recognizerModels = const [],
    this.voiceClips = const [],
    this.ocrLabelFiles = const [],
    this.voiceTranscripts,
  });

  static const _imageExtensions = {'.jpg', '.jpeg', '.png', '.webp'};

  final Directory root;
  final List<File> ocrImages;
  final List<File> recognizerModels;
  final List<File> voiceClips;

  /// `labels.csv` / `split.jsonl` next to the images, copied into the results.
  final List<File> ocrLabelFiles;
  final File? voiceTranscripts;

  Directory get resultsDir => Directory('${root.path}/results');

  static Future<BenchDataset> scan(Directory root) async {
    Future<List<File>> list(String sub, bool Function(String name) keep) async {
      final dir = Directory('${root.path}/$sub');
      if (!await dir.exists()) return const [];
      final files = await dir
          .list()
          .where((entity) => entity is File)
          .cast<File>()
          .where((file) => keep(_name(file).toLowerCase()))
          .toList();
      files.sort((a, b) => _name(a).compareTo(_name(b)));
      return files;
    }

    bool isImage(String name) =>
        _imageExtensions.any((extension) => name.endsWith(extension));
    final transcripts = File('${root.path}/voice/transcripts.csv');
    return BenchDataset(
      root: root,
      ocrImages: await list('ocr', isImage),
      ocrLabelFiles: await list(
        'ocr',
        (name) => name == 'labels.csv' || name == 'split.jsonl',
      ),
      recognizerModels: await list('models', (name) => name.endsWith('.onnx')),
      voiceClips: await list('voice', (name) => name.endsWith('.wav')),
      voiceTranscripts: await transcripts.exists() ? transcripts : null,
    );
  }

  /// `file → {text, expected_route}` from `voice/transcripts.csv`.
  Future<Map<String, Map<String, String>>> readTranscripts() async {
    final file = voiceTranscripts;
    if (file == null) return const {};
    return {
      for (final row in parseBenchCsv(await file.readAsString()))
        if ((row['file'] ?? '').isNotEmpty) row['file']!: row,
    };
  }
}

String _name(File file) => file.uri.pathSegments.last;

String benchFileName(File file) => _name(file);

/// One measuring session: `bench/results/<id>/` with CSV files written row
/// by row (a crash keeps what was measured) and a manifest.
class BenchSession {
  BenchSession._(this.dir, this.id);

  final Directory dir;
  final String id;
  final Map<String, List<String>> _columns = {};

  static Future<BenchSession> start(
    Directory resultsDir, {
    DateTime? now,
    String? deviceTag,
  }) async {
    final time = now ?? DateTime.now();
    String two(int value) => value.toString().padLeft(2, '0');
    final stamp =
        '${time.year}${two(time.month)}${two(time.day)}_'
        '${two(time.hour)}${two(time.minute)}${two(time.second)}';
    final tag = (deviceTag ?? '').replaceAll(RegExp(r'[^A-Za-z0-9]+'), '-');
    final id = tag.isEmpty ? 'finmi_bench_$stamp' : 'finmi_bench_${tag}_$stamp';
    final dir = Directory('${resultsDir.path}/$id');
    await dir.create(recursive: true);
    return BenchSession._(dir, id);
  }

  File file(String name) => File('${dir.path}/$name');

  /// Appends one row to `name`, writing [columns] as header the first time.
  Future<void> appendRow(
    String name,
    List<String> columns,
    List<Object?> cells,
  ) async {
    assert(cells.length == columns.length, '$name: ${cells.length} ô');
    final target = file(name);
    final buffer = StringBuffer();
    if (!_columns.containsKey(name)) {
      _columns[name] = columns;
      if (!await target.exists()) buffer.writeln(benchCsvLine(columns));
    }
    buffer.writeln(benchCsvLine(cells));
    await target.writeAsString(
      buffer.toString(),
      mode: FileMode.append,
      flush: true,
    );
  }

  Future<void> appendJsonLine(String name, Object? value) => file(
    name,
  ).writeAsString('${jsonEncode(value)}\n', mode: FileMode.append, flush: true);

  Future<void> writeJson(String name, Object? value) =>
      file(name).writeAsString(
        const JsonEncoder.withIndent('  ').convert(value),
        flush: true,
      );

  Future<void> copyIn(File source, {String? as}) async {
    if (await source.exists()) {
      await source.copy(file(as ?? _name(source)).path);
    }
  }

  /// Zips the session folder to `results/<id>.zip` (the one file to send).
  Future<File> pack() async {
    final archive = Archive();
    await for (final entity in dir.list()) {
      if (entity is! File) continue;
      final bytes = await entity.readAsBytes();
      archive.addFile(ArchiveFile('$id/${_name(entity)}', bytes.length, bytes));
    }
    final zipped = ZipEncoder().encode(archive);
    final out = File('${dir.parent.path}/$id.zip');
    await out.writeAsBytes(zipped, flush: true);
    return out;
  }
}

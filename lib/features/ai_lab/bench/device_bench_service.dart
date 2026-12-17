import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/ai_flag_overrides.dart';
import '../ai_lab_config.dart';
import 'bench_files.dart';
import 'device_bench_channel.dart';

/// Owns the current measuring session: every suite (OCR, voice, thermal,
/// chat B0/B1) of one sitting writes into the same folder, packed into one
/// zip at the end. That zip is the file to send back.
class DeviceBenchService {
  DeviceBenchService({DeviceBenchBackend? backend, Directory? rootOverride})
    : backend = backend ?? const MethodChannelDeviceBench(),
      _rootOverride = rootOverride;

  final DeviceBenchBackend backend;
  final Directory? _rootOverride;
  BenchSession? _session;
  final List<String> _suites = [];

  BenchSession? get current => _session;

  Future<Directory?> root() async {
    final override = _rootOverride;
    if (override != null) return override;
    final path = await backend.benchDir();
    return path == null ? null : Directory(path);
  }

  /// Sub-folders the app creates itself. Folders made by `adb shell mkdir`
  /// belong to the shell user and the app cannot open them (Android 11+),
  /// while files `adb push`ed into these app-owned folders stay readable.
  static const benchFolders = ['ocr', 'voice', 'models', 'results'];

  Future<BenchDataset?> scan() async {
    final dir = await root();
    if (dir == null) return null;
    for (final name in benchFolders) {
      await Directory('${dir.path}/$name').create(recursive: true);
    }
    return BenchDataset.scan(dir);
  }

  /// The open session, or a new one with a manifest of the device.
  Future<BenchSession> session() async {
    final existing = _session;
    if (existing != null) return existing;
    final dataset = await scan();
    if (dataset == null) {
      throw StateError('Máy không có bộ nhớ ngoài để ghi kết quả.');
    }
    final info = await backend.deviceInfo();
    final session = await BenchSession.start(
      dataset.resultsDir,
      deviceTag: '${info['model'] ?? ''}',
    );
    _session = session;
    _suites.clear();
    await _writeManifest(info);
    return session;
  }

  /// Records that [suite] ran (with its options) in the manifest.
  Future<void> noteSuite(String suite) async {
    _suites.add('${DateTime.now().toIso8601String()} $suite');
    await _writeManifest(await backend.deviceInfo());
  }

  Future<void> _writeManifest(Map<String, Object?> info) async {
    final session = _session;
    if (session == null) return;
    await session.writeJson('manifest.json', {
      'session': session.id,
      'createdAt': DateTime.now().toIso8601String(),
      'buildMode': kReleaseMode
          ? 'release'
          : kProfileMode
          ? 'profile'
          : 'debug',
      'aiLab': AiLabConfig.enabled,
      'flagProfileDefine': AiLabConfig.flagProfile,
      'flagOverride': AiFlagOverrides.instance.headerValue,
      'device': info,
      'suites': _suites,
    });
  }

  /// Zips the session; the next suite starts a new session.
  Future<File?> finish() async {
    final session = _session;
    if (session == null) return null;
    final zip = await session.pack();
    _session = null;
    return zip;
  }
}

final deviceBenchServiceProvider = Provider<DeviceBenchService>(
  (ref) => DeviceBenchService(),
);

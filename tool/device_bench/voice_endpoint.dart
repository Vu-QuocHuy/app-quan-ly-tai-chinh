import 'dart:io';
import '../../lib/features/chat/domain/voice_activity.dart';

// Replay 200 ms peak samples on a virtual clock, including trailing silence.
void main() {
  final root = Directory('build/voice_v1');
  final out = File('${root.path}/endpoint.csv').openWrite();
  out.writeln('file,last_active_ms,stop2500_ms,stop1500_ms');
  for (final line in File('${root.path}/levels.txt').readAsLinesSync()) {
    final parts = line.split(' ');
    final levels = parts.last;
    int? stop(int ms) {
      final vad = VoiceActivity(silence: Duration(milliseconds: ms));
      for (var i = 0; i < levels.length + 15; i++) {
        final active = i < levels.length && levels[i] == '1';
        final t = (i + 1) * 200;
        if (vad.sample(active ? -20 : -60, DateTime.fromMillisecondsSinceEpoch(t))) {
          return t;
        }
      }
      return null;
    }
    final last = (levels.lastIndexOf('1') + 1) * 200;
    out.writeln("${parts.first},$last,${stop(2500) ?? ''},${stop(1500) ?? ''}");
  }
  out.close();
}

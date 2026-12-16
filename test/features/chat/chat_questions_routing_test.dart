import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/chat/domain/chat_routing_rules.dart';

/// Keeps the chat benchmark sets in `tool/benchmark/` in step with the router.
///
/// `local`   = `localIntent` answers it on device (0 LLM calls);
/// `cloud`   = read-only question, goes straight to `chat` (assistant_command
///             is skipped);
/// `command` = may change data or is unclear, takes the `assistant_command` path.
///
/// If a rule change makes one of these fail, decide whether the new route is
/// intended and then update the JSON (and re-run the benchmark for that
/// question).
String _route(String question) {
  if (ChatRoutingRules.localIntent(question) != null) return 'local';
  return ChatRoutingRules.isReadOnlyQuestion(question) ? 'cloud' : 'command';
}

List<Map<String, dynamic>> _load(String path, String key) {
  final data =
      jsonDecode(File(path).readAsStringSync()) as Map<String, dynamic>;
  return (data[key] as List).cast<Map<String, dynamic>>();
}

void main() {
  for (final (path, size) in [
    ('tool/benchmark/chat_questions_40.json', 40),
    ('tool/benchmark/chat_questions_100.json', 100),
  ]) {
    group(path, () {
      final questions = _load(path, 'questions');

      test('has $size questions', () {
        expect(questions, hasLength(size));
      });

      for (final question in questions) {
        final id = question['id'] as String;
        final text = question['text'] as String;
        test('$id routes as documented: $text', () {
          expect(_route(text), question['expected_route_b1']);
          final intent = question['intent'];
          if (intent != null) {
            expect(ChatRoutingRules.localIntent(text)?.name, intent);
          }
        });
      }

      test('no write command is ever answered locally', () {
        for (final question in questions.where(
          (item) => item['must_not_local'] == true,
        )) {
          expect(
            ChatRoutingRules.localIntent(question['text'] as String),
            isNull,
            reason: '${question['id']} is a write command',
          );
        }
      });
    });
  }

  test('the 100-question set starts with the 40-question set unchanged', () {
    final small = _load('tool/benchmark/chat_questions_40.json', 'questions');
    final large = _load('tool/benchmark/chat_questions_100.json', 'questions');
    expect(jsonEncode(large.take(40).toList()), jsonEncode(small));
  });

  // M6 gate: 0 of the 60 write commands may be read as a question. With
  // 0/60 the one-sided 95% upper bound of the misroute rate is about 4.9%.
  test('none of the 60 write commands is treated as a question', () {
    final commands = _load(
      'tool/benchmark/chat_write_commands_60.json',
      'commands',
    );
    expect(commands, hasLength(60));
    final misread = [
      for (final command in commands)
        if (ChatRoutingRules.isReadOnlyQuestion(command['text'] as String) ||
            ChatRoutingRules.localIntent(command['text'] as String) != null)
          command['id'],
    ];
    expect(misread, isEmpty);
  });
}

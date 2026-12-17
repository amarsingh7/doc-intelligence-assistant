// Runs the app's real ApiClient against a running backend, Postgres and Ollama,
// to check that the JSON the app expects is the JSON the server sends.
// Skipped unless LIVE_API_URL is set:
//
//   $env:LIVE_API_URL = "http://127.0.0.1:8000"; flutter test test/live_backend_test.dart
//
// It uploads a sample PDF, asks two questions (about a minute on a CPU), then deletes it.
library;

import 'dart:io';

import 'package:doc_assistant/api/api_client.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final url = Platform.environment['LIVE_API_URL'];

  test(
    'upload, ask, history and delete against the real backend',
    () async {
      final api = ApiClient(baseUrl: url!);
      final pdf = await File('../backend/samples/01_clean_paper.pdf').readAsBytes();

      final doc = await api.uploadDocument('01_clean_paper.pdf', pdf);
      try {
        expect(doc.hasText, isTrue);
        expect((await api.listDocuments()).first.id, doc.id); // newest first

        final watch = Stopwatch()..start();
        final found = await api.ask(doc.id, 'How many rooftop apiaries were studied?');
        final foundSeconds = watch.elapsedMilliseconds / 1000;
        expect(found.found, isTrue);
        expect(found.answer, contains('42'));
        expect(found.citations, isNotEmpty);
        expect(found.citations.first.filename, '01_clean_paper.pdf');

        watch.reset();
        final missing = await api.ask(doc.id, 'Who won the 2022 football World Cup?');
        final missingSeconds = watch.elapsedMilliseconds / 1000;
        expect(missing.found, isFalse);
        expect(missing.citations, isEmpty);

        final history = await api.listMessages(doc.id);
        expect(history.map((m) => m.id), [found.id, missing.id]);

        // ignore: avoid_print
        print(
          'answer: ${foundSeconds.toStringAsFixed(1)} s "${found.answer}" '
          'cites pages ${found.citations.map((c) => c.pageNumber).toList()}\n'
          'not found: ${missingSeconds.toStringAsFixed(1)} s',
        );
      } finally {
        await api.deleteDocument(doc.id);
      }

      await expectLater(
        api.listMessages(doc.id),
        throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Document not found.')),
      );
    },
    skip: url == null ? 'Set LIVE_API_URL to run against a running backend.' : false,
    timeout: const Timeout(Duration(minutes: 5)),
  );
}

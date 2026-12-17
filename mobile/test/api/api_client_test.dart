import 'dart:convert';

import 'package:doc_assistant/api/api_client.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const _documentJson = {
  'id': 'd1',
  'filename': 'résumé.pdf',
  'size_bytes': 52000,
  'page_count': 3,
  'status': 'ready',
  'chunk_count': 12,
  'created_at': '2026-12-17T12:00:00Z',
};

/// A JSON response encoded as UTF-8 without a charset, like FastAPI sends it.
http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

ApiClient _client(Future<http.Response> Function(http.Request request) handler) =>
    ApiClient(baseUrl: 'http://test', client: MockClient(handler));

Future<String> _errorOf(Future<Object?> call) async {
  try {
    await call;
  } on ApiException catch (e) {
    return e.message;
  }
  fail('expected an ApiException');
}

void main() {
  test('listDocuments decodes UTF-8 even without a charset in the response', () async {
    final api = _client((request) async {
      expect(request.method, 'GET');
      expect(request.url.toString(), 'http://test/documents');
      return _json([_documentJson]);
    });

    final docs = await api.listDocuments();

    // `response.body` would have guessed Latin-1 and returned "rÃ©sumÃ©.pdf".
    expect(docs.single.filename, 'résumé.pdf');
  });

  test('uploadDocument sends the PDF as the multipart field "file"', () async {
    final api = _client((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/documents');
      expect(request.headers['content-type'], startsWith('multipart/form-data; boundary='));
      final body = latin1.decode(request.bodyBytes);
      expect(body, contains('name="file"; filename="handbook.pdf"'));
      expect(body, contains('%PDF-1.7'));
      return _json(_documentJson, 201);
    });

    final doc = await api.uploadDocument('handbook.pdf', Uint8List.fromList(utf8.encode('%PDF-1.7 ...')));

    expect(doc.id, 'd1');
  });

  test('ask posts the question and the document as JSON', () async {
    final api = _client((request) async {
      expect(request.url.path, '/ask');
      expect(request.headers['content-type'], startsWith('application/json'));
      expect(jsonDecode(request.body), {'question': 'How many leave days?', 'document_id': 'd1'});
      return _json({
        'id': 'm1',
        'document_id': 'd1',
        'question': 'How many leave days?',
        'answer': 'I could not find this in the document.',
        'found': false,
        'citations': <Object>[],
        'created_at': '2026-12-17T12:00:00Z',
      });
    });

    final message = await api.ask('d1', 'How many leave days?');

    expect(message.found, isFalse);
  });

  test('deleteDocument accepts 204 No Content', () async {
    final api = _client((request) async {
      expect(request.method, 'DELETE');
      expect(request.url.path, '/documents/d1');
      return http.Response('', 204);
    });

    await api.deleteDocument('d1');
  });

  group('errors become readable messages', () {
    test("FastAPI's detail string", () async {
      final api = _client((_) async => _json({'detail': 'Document not found.'}, 404));

      expect(await _errorOf(api.listMessages('missing')), 'Document not found.');
    });

    test('validation errors (422)', () async {
      final api = _client(
        (_) async => _json({
          'detail': [
            {'loc': ['body', 'question'], 'msg': 'String should have at least 1 character', 'type': 'string_too_short'},
          ],
        }, 422),
      );

      expect(await _errorOf(api.ask('d1', '')), 'Invalid request: String should have at least 1 character');
    });

    test('a body that is not JSON', () async {
      final api = _client((_) async => http.Response('<html>Bad Gateway</html>', 502));

      expect(await _errorOf(api.listDocuments()), 'The server returned an error (502).');
    });

    test('the server is not running', () async {
      final api = _client((_) async => throw http.ClientException('Connection refused'));

      expect(await _errorOf(api.listDocuments()), "Can't reach the server at http://test. Is the backend running?");
    });
  });

  group('defaultBaseUrl', () {
    tearDown(() => debugDefaultTargetPlatformOverride = null);

    test('the Android emulator reaches the computer at 10.0.2.2', () {
      debugDefaultTargetPlatformOverride = TargetPlatform.android;
      expect(defaultBaseUrl(), 'http://10.0.2.2:8000');
    });

    test('other platforms use 127.0.0.1', () {
      debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
      expect(defaultBaseUrl(), 'http://127.0.0.1:8000');
    });
  });
}

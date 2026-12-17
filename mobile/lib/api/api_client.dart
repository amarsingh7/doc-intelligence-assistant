import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'models.dart';

/// What the app needs from the backend. Blocs depend on this interface,
/// so tests can pass a fake instead of making HTTP calls.
abstract interface class DocumentApi {
  Future<List<Document>> listDocuments();
  Future<Document> uploadDocument(String filename, Uint8List bytes);
  Future<void> deleteDocument(String id);
  Future<List<ChatMessage>> listMessages(String documentId);
  Future<ChatMessage> ask(String documentId, String question);
}

/// The backend's default upload limit (MAX_UPLOAD_BYTES). The app checks it before
/// reading a picked file, so a huge file isn't loaded into memory just to be refused.
const maxUploadBytes = 20 * 1024 * 1024;

/// A failed API call, with a message that can be shown to the user as is.
class ApiException implements Exception {
  const ApiException(this.message);

  final String message;

  @override
  String toString() => message;
}

/// Where the backend is. Override with `flutter run --dart-define=API_URL=http://...`
/// (for example a phone on Wi-Fi: `http://<computer's LAN address>:8000`).
String defaultBaseUrl() {
  const fromBuild = String.fromEnvironment('API_URL');
  if (fromBuild.isNotEmpty) return fromBuild;
  // Inside the Android emulator, 127.0.0.1 is the emulator itself;
  // 10.0.2.2 is the computer it runs on.
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8000';
  // 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 first (+2 s, Week 4).
  return 'http://127.0.0.1:8000';
}

class ApiClient implements DocumentApi {
  ApiClient({required this.baseUrl, http.Client? client}) : _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  static const _timeout = Duration(seconds: 30);
  // The backend gives the LLM up to 180 s (LLM_TIMEOUT_SECONDS); wait a little longer
  // so the user sees the backend's explanation rather than a bare timeout.
  static const _askTimeout = Duration(seconds: 200);

  @override
  Future<List<Document>> listDocuments() async {
    final json = await _send(() => _client.get(_uri('/documents')));
    return [for (final d in json as List<dynamic>) Document.fromJson(d as Map<String, dynamic>)];
  }

  @override
  Future<Document> uploadDocument(String filename, Uint8List bytes) async {
    final request = http.MultipartRequest('POST', _uri('/documents'))
      ..files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
    final json = await _send(() async => http.Response.fromStream(await _client.send(request)));
    return Document.fromJson(json as Map<String, dynamic>);
  }

  @override
  Future<void> deleteDocument(String id) => _send(() => _client.delete(_uri('/documents/$id')));

  @override
  Future<List<ChatMessage>> listMessages(String documentId) async {
    final json = await _send(() => _client.get(_uri('/documents/$documentId/messages')));
    return [for (final m in json as List<dynamic>) ChatMessage.fromJson(m as Map<String, dynamic>)];
  }

  @override
  Future<ChatMessage> ask(String documentId, String question) async {
    final json = await _send(
      () => _client.post(
        _uri('/ask'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'question': question, 'document_id': documentId}),
      ),
      timeout: _askTimeout,
    );
    return ChatMessage.fromJson(json as Map<String, dynamic>);
  }

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  /// Sends the request and returns the decoded JSON body (null for 204 No Content).
  /// Every failure becomes an [ApiException] with a readable message.
  Future<Object?> _send(Future<http.Response> Function() request, {Duration timeout = _timeout}) async {
    final http.Response response;
    try {
      response = await request().timeout(timeout);
    } on TimeoutException {
      throw const ApiException('The server took too long to answer. Please try again.');
    } on http.ClientException {
      throw ApiException("Can't reach the server at $baseUrl. Is the backend running?");
    }
    if (response.statusCode >= 400) throw ApiException(_errorMessage(response));
    if (response.bodyBytes.isEmpty) return null;
    // Decode as UTF-8 ourselves: `response.body` would guess the charset.
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  /// FastAPI errors look like {"detail": "Document not found."}, or for invalid
  /// input (422) {"detail": [{"msg": "...", ...}]}.
  static String _errorMessage(http.Response response) {
    try {
      final detail = (jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>)['detail'];
      if (detail is String) return detail;
      if (detail is List && detail.isNotEmpty) return 'Invalid request: ${(detail.first as Map)['msg']}';
    } on FormatException {
      // Not JSON (e.g. a proxy's HTML error page): fall through.
    }
    return 'The server returned an error (${response.statusCode}).';
  }
}

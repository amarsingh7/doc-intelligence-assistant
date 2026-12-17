import 'package:doc_assistant/api/models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('Document reads the backend JSON, ignoring fields it does not use', () {
    final doc = Document.fromJson({
      'id': '0b6f6c2e-1111-4c1e-9d2a-000000000001',
      'filename': 'handbook.pdf',
      'size_bytes': 52000,
      'page_count': 3,
      'status': 'ready',
      'chunk_count': 12,
      'created_at': '2026-12-17T12:00:00.123456Z',
      'something_new': true,
    });

    expect(doc.filename, 'handbook.pdf');
    expect(doc.pageCount, 3);
    expect(doc.chunkCount, 12);
    expect(doc.hasText, isTrue);
    expect(doc.createdAt, DateTime.utc(2026, 12, 17, 12, 0, 0, 123, 456));
  });

  test('a scanned PDF has no text', () {
    final doc = Document.fromJson({
      'id': 'x',
      'filename': 'scan.pdf',
      'size_bytes': 1,
      'page_count': 1,
      'status': 'no_text',
      'chunk_count': 0,
      'created_at': '2026-12-17T12:00:00Z',
    });

    expect(doc.hasText, isFalse);
  });

  test('ChatMessage reads the answer and its citations', () {
    final message = ChatMessage.fromJson({
      'id': 'm1',
      'document_id': 'd1',
      'question': 'How many leave days?',
      'answer': 'Employees get 25 days of paid leave [1].',
      'found': true,
      'citations': [
        {
          'number': 1,
          'document_id': 'd1',
          'filename': 'handbook.pdf',
          'page_number': 2,
          'chunk_index': 4,
          'text': 'Employees get 25 days of paid leave per year.',
          'score': 1, // JSON has no float/int distinction: 1 must still read as a double
        },
      ],
      'created_at': '2026-12-17T12:00:00+00:00',
    });

    expect(message.found, isTrue);
    expect(message.citations, [
      const Citation(
        number: 1,
        filename: 'handbook.pdf',
        pageNumber: 2,
        text: 'Employees get 25 days of paid leave per year.',
        score: 1.0,
      ),
    ]);
  });
}

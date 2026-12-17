import 'package:doc_assistant/api/api_client.dart';
import 'package:doc_assistant/api/models.dart';
import 'package:mocktail/mocktail.dart';

/// A fake backend: each test says what it answers with `when(...)`.
class MockDocumentApi extends Mock implements DocumentApi {}

final createdAt = DateTime.utc(2026, 12, 17, 12);

Document document({
  String id = 'doc-1',
  String filename = 'handbook.pdf',
  String status = 'ready',
  int pageCount = 3,
  int chunkCount = 12,
}) => Document(
  id: id,
  filename: filename,
  sizeBytes: 52_000,
  pageCount: pageCount,
  status: status,
  chunkCount: chunkCount,
  createdAt: createdAt,
);

const citation = Citation(
  number: 1,
  filename: 'handbook.pdf',
  pageNumber: 2,
  text: 'Employees get 25 days of paid leave per year.',
  score: 0.71,
);

ChatMessage answer({
  String id = 'msg-1',
  String question = 'How many leave days?',
  String text = 'Employees get 25 days of paid leave [1].',
  List<Citation> citations = const [citation],
}) => ChatMessage(
  id: id,
  question: question,
  answer: text,
  found: true,
  citations: citations,
  createdAt: createdAt,
);

ChatMessage notFound({String id = 'msg-2', String question = 'Who is the CEO?'}) => ChatMessage(
  id: id,
  question: question,
  answer: 'I could not find this in the document.',
  found: false,
  citations: const [],
  createdAt: createdAt,
);

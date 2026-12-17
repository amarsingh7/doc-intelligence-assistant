import 'package:equatable/equatable.dart';

/// An uploaded PDF, as returned by `GET /documents`.
class Document extends Equatable {
  const Document({
    required this.id,
    required this.filename,
    required this.sizeBytes,
    required this.pageCount,
    required this.status,
    required this.chunkCount,
    required this.createdAt,
  });

  factory Document.fromJson(Map<String, dynamic> json) => Document(
    id: json['id'] as String,
    filename: json['filename'] as String,
    sizeBytes: json['size_bytes'] as int,
    pageCount: json['page_count'] as int,
    status: json['status'] as String,
    chunkCount: json['chunk_count'] as int,
    createdAt: DateTime.parse(json['created_at'] as String),
  );

  final String id;
  final String filename;
  final int sizeBytes;
  final int pageCount;
  final String status; // "ready", or "no_text" for scanned PDFs
  final int chunkCount; // passages the backend can search
  final DateTime createdAt;

  /// False for scanned PDFs: no text was extracted, so nothing can be answered.
  bool get hasText => status != 'no_text';

  @override
  List<Object?> get props => [id, filename, sizeBytes, pageCount, status, chunkCount, createdAt];
}

/// A passage an answer cites: the `[number]` in the answer points to it.
class Citation extends Equatable {
  const Citation({
    required this.number,
    required this.filename,
    required this.pageNumber,
    required this.text,
    required this.score,
  });

  factory Citation.fromJson(Map<String, dynamic> json) => Citation(
    number: json['number'] as int,
    filename: json['filename'] as String,
    pageNumber: json['page_number'] as int,
    text: json['text'] as String,
    score: (json['score'] as num).toDouble(),
  );

  final int number;
  final String filename;
  final int pageNumber;
  final String text;
  final double score; // similarity of the passage to the question (max 1)

  @override
  List<Object?> get props => [number, filename, pageNumber, text, score];
}

/// One question and its answer: returned by `POST /ask` and stored as chat history.
class ChatMessage extends Equatable {
  const ChatMessage({
    required this.id,
    required this.question,
    required this.answer,
    required this.found,
    required this.citations,
    required this.createdAt,
  });

  factory ChatMessage.fromJson(Map<String, dynamic> json) => ChatMessage(
    id: json['id'] as String,
    question: json['question'] as String,
    answer: json['answer'] as String,
    found: json['found'] as bool,
    citations: [
      for (final c in json['citations'] as List<dynamic>) Citation.fromJson(c as Map<String, dynamic>),
    ],
    createdAt: DateTime.parse(json['created_at'] as String),
  );

  final String id;
  final String question;
  final String answer;
  final bool found; // false: the document doesn't contain the answer
  final List<Citation> citations;
  final DateTime createdAt;

  @override
  List<Object?> get props => [id, question, answer, found, citations, createdAt];
}

import 'dart:async';

import 'package:bloc_test/bloc_test.dart';
import 'package:doc_assistant/api/api_client.dart';
import 'package:doc_assistant/documents/documents_bloc.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

import '../helpers.dart';

void main() {
  late MockDocumentApi api;
  final pdf = Uint8List.fromList([37, 80, 68, 70]); // "%PDF"
  final old = document(id: 'old', filename: 'old.pdf');
  final fresh = document(id: 'new', filename: 'new.pdf');

  setUpAll(() => registerFallbackValue(Uint8List(0)));
  setUp(() => api = MockDocumentApi());

  group('loading the list', () {
    blocTest<DocumentsBloc, DocumentsState>(
      'shows a spinner, then the documents',
      setUp: () => when(() => api.listDocuments()).thenAnswer((_) async => [old]),
      build: () => DocumentsBloc(api),
      act: (bloc) => bloc.add(const DocumentsRequested()),
      expect: () => [
        const DocumentsState(status: LoadStatus.loading),
        DocumentsState(status: LoadStatus.success, documents: [old]),
      ],
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'a failed first load shows the error instead of the list',
      setUp: () => when(() => api.listDocuments()).thenThrow(const ApiException('Server down.')),
      build: () => DocumentsBloc(api),
      act: (bloc) => bloc.add(const DocumentsRequested()),
      expect: () => [
        const DocumentsState(status: LoadStatus.loading),
        const DocumentsState(status: LoadStatus.failure, error: 'Server down.'),
      ],
    );

    late Completer<void> done;
    blocTest<DocumentsBloc, DocumentsState>(
      'a failed refresh keeps the list, says why, and stops the refresh spinner',
      setUp: () => when(() => api.listDocuments()).thenThrow(const ApiException('Server down.')),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [old]),
      act: (bloc) {
        done = Completer();
        bloc.add(DocumentsRequested(done: done));
      },
      expect: () => [
        DocumentsState(status: LoadStatus.success, documents: [old], notice: 'Server down.', noticeCount: 1),
      ],
      verify: (_) => expect(done.isCompleted, isTrue),
    );
  });

  group('upload', () {
    blocTest<DocumentsBloc, DocumentsState>(
      'puts the new document first and reports its size',
      setUp: () => when(() => api.uploadDocument('new.pdf', any())).thenAnswer((_) async => fresh),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [old]),
      act: (bloc) => bloc.add(DocumentUploadRequested('new.pdf', pdf)),
      expect: () => [
        DocumentsState(status: LoadStatus.success, documents: [old], uploadingFilename: 'new.pdf'),
        DocumentsState(
          status: LoadStatus.success,
          documents: [fresh, old],
          notice: 'Uploaded new.pdf: 3 pages, 12 passages.',
          noticeCount: 1,
        ),
      ],
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'warns when the PDF has no text',
      setUp: () => when(() => api.uploadDocument(any(), any())).thenAnswer(
        (_) async => document(id: 'scan', filename: 'scan.pdf', status: 'no_text', pageCount: 1, chunkCount: 0),
      ),
      build: () => DocumentsBloc(api),
      seed: () => const DocumentsState(status: LoadStatus.success),
      act: (bloc) => bloc.add(DocumentUploadRequested('scan.pdf', pdf)),
      skip: 1,
      expect: () => [
        isA<DocumentsState>().having(
          (s) => s.notice,
          'notice',
          "Uploaded scan.pdf, but no text was found (scanned PDF?), so it can't be searched.",
        ),
      ],
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'does not list the document twice if a refresh during the upload already listed it',
      setUp: () => when(() => api.uploadDocument(any(), any())).thenAnswer((_) async => fresh),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [fresh, old]),
      act: (bloc) => bloc.add(DocumentUploadRequested('new.pdf', pdf)),
      verify: (bloc) => expect(bloc.state.documents, [fresh, old]),
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'after a failed first load, loads the rest of the list too',
      setUp: () {
        when(() => api.uploadDocument(any(), any())).thenAnswer((_) async => fresh);
        when(() => api.listDocuments()).thenAnswer((_) async => [fresh, old]);
      },
      build: () => DocumentsBloc(api),
      seed: () => const DocumentsState(status: LoadStatus.failure, error: 'Server down.'),
      act: (bloc) => bloc.add(DocumentUploadRequested('new.pdf', pdf)),
      verify: (bloc) {
        expect(bloc.state.status, LoadStatus.success);
        expect(bloc.state.documents, [fresh, old]);
      },
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'ignores a second upload while one is running',
      build: () => DocumentsBloc(api),
      seed: () => const DocumentsState(status: LoadStatus.success, uploadingFilename: 'other.pdf'),
      act: (bloc) => bloc.add(DocumentUploadRequested('new.pdf', pdf)),
      expect: () => <DocumentsState>[],
      verify: (_) => verifyNever(() => api.uploadDocument(any(), any())),
    );

    blocTest<DocumentsBloc, DocumentsState>(
      "a failed upload keeps the list and shows the server's reason",
      setUp: () => when(
        () => api.uploadDocument(any(), any()),
      ).thenThrow(const ApiException('File is larger than 20 MB.')),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [old]),
      act: (bloc) => bloc.add(DocumentUploadRequested('big.pdf', pdf)),
      expect: () => [
        DocumentsState(status: LoadStatus.success, documents: [old], uploadingFilename: 'big.pdf'),
        DocumentsState(
          status: LoadStatus.success,
          documents: [old],
          notice: 'Upload failed: File is larger than 20 MB.',
          noticeCount: 1,
        ),
      ],
    );
  });

  group('delete', () {
    blocTest<DocumentsBloc, DocumentsState>(
      'removes the document',
      setUp: () => when(() => api.deleteDocument('old')).thenAnswer((_) async {}),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [fresh, old]),
      act: (bloc) => bloc.add(DocumentDeleteRequested(old)),
      expect: () => [
        DocumentsState(status: LoadStatus.success, documents: [fresh], notice: 'Deleted old.pdf.', noticeCount: 1),
      ],
    );

    blocTest<DocumentsBloc, DocumentsState>(
      'keeps the document if the server could not delete it',
      setUp: () => when(() => api.deleteDocument('old')).thenThrow(const ApiException('Server down.')),
      build: () => DocumentsBloc(api),
      seed: () => DocumentsState(status: LoadStatus.success, documents: [old]),
      act: (bloc) => bloc.add(DocumentDeleteRequested(old)),
      expect: () => [
        DocumentsState(
          status: LoadStatus.success,
          documents: [old],
          notice: "Couldn't delete old.pdf: Server down.",
          noticeCount: 1,
        ),
      ],
    );
  });
}

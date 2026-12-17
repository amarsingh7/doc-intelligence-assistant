import 'dart:async';

import 'package:equatable/equatable.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../format.dart';

// Events: what the user did.

sealed class DocumentsEvent extends Equatable {
  const DocumentsEvent();

  @override
  List<Object?> get props => [];
}

/// Load the list, or reload it (pull to refresh). [done] completes when the
/// reload has finished, so the refresh spinner knows when to stop.
final class DocumentsRequested extends DocumentsEvent {
  const DocumentsRequested({this.done});

  final Completer<void>? done;
}

final class DocumentUploadRequested extends DocumentsEvent {
  const DocumentUploadRequested(this.filename, this.bytes);

  final String filename;
  final Uint8List bytes;

  @override
  List<Object?> get props => [filename, bytes.length];
}

final class DocumentDeleteRequested extends DocumentsEvent {
  const DocumentDeleteRequested(this.document);

  final Document document;

  @override
  List<Object?> get props => [document];
}

// State: everything the documents screen shows.

enum LoadStatus { initial, loading, success, failure }

final class DocumentsState extends Equatable {
  const DocumentsState({
    this.status = LoadStatus.initial,
    this.documents = const [],
    this.error,
    this.uploadingFilename,
    this.notice,
    this.noticeCount = 0,
  });

  final LoadStatus status;
  final List<Document> documents; // newest first, like the backend returns them
  final String? error; // why the list couldn't be loaded (shown instead of the list)

  /// The file being uploaded, shown with a progress bar; null when no upload is running.
  final String? uploadingFilename;
  bool get uploading => uploadingFilename != null;

  /// A one-off message for a snackbar ("Uploaded …", "Couldn't delete …").
  /// [noticeCount] goes up with every notice, so the same text twice still shows twice.
  final String? notice;
  final int noticeCount;

  /// [uploadingFilename] is a function so it can be set back to null:
  /// `copyWith(uploadingFilename: () => null)`.
  DocumentsState copyWith({
    LoadStatus? status,
    List<Document>? documents,
    String? error,
    String? Function()? uploadingFilename,
  }) => DocumentsState(
    status: status ?? this.status,
    documents: documents ?? this.documents,
    error: error ?? this.error,
    uploadingFilename: uploadingFilename != null ? uploadingFilename() : this.uploadingFilename,
    notice: notice,
    noticeCount: noticeCount,
  );

  DocumentsState withNotice(String message) => DocumentsState(
    status: status,
    documents: documents,
    error: error,
    uploadingFilename: uploadingFilename,
    notice: message,
    noticeCount: noticeCount + 1,
  );

  @override
  List<Object?> get props => [status, documents, error, uploadingFilename, notice, noticeCount];
}

class DocumentsBloc extends Bloc<DocumentsEvent, DocumentsState> {
  DocumentsBloc(this._api) : super(const DocumentsState()) {
    on<DocumentsRequested>(_onRequested);
    on<DocumentUploadRequested>(_onUploadRequested);
    on<DocumentDeleteRequested>(_onDeleteRequested);
  }

  final DocumentApi _api;

  Future<void> _onRequested(DocumentsRequested event, Emitter<DocumentsState> emit) async {
    final hadList = state.status == LoadStatus.success;
    if (!hadList) emit(state.copyWith(status: LoadStatus.loading));
    try {
      final documents = await _api.listDocuments();
      emit(state.copyWith(status: LoadStatus.success, documents: documents));
    } on ApiException catch (e) {
      // A failed refresh keeps the list on screen and says why; a failed first load shows the error.
      emit(hadList ? state.withNotice(e.message) : state.copyWith(status: LoadStatus.failure, error: e.message));
    } finally {
      event.done?.complete();
    }
  }

  Future<void> _onUploadRequested(DocumentUploadRequested event, Emitter<DocumentsState> emit) async {
    if (state.uploading) return; // one upload at a time
    emit(state.copyWith(uploadingFilename: () => event.filename));
    try {
      final doc = await _api.uploadDocument(event.filename, event.bytes);
      // If the list never loaded, it holds only this document: load the rest.
      if (state.status != LoadStatus.success) add(const DocumentsRequested());
      emit(
        state
            .copyWith(
              status: LoadStatus.success,
              // A refresh during the upload may already have listed it.
              documents: [doc, for (final d in state.documents) if (d.id != doc.id) d],
              uploadingFilename: () => null,
            )
            .withNotice(
              doc.hasText
                  ? 'Uploaded ${doc.filename}: ${plural(doc.pageCount, 'page')}, ${plural(doc.chunkCount, 'passage')}.'
                  : 'Uploaded ${doc.filename}, but no text was found (scanned PDF?), so it can\'t be searched.',
            ),
      );
    } on ApiException catch (e) {
      emit(state.copyWith(uploadingFilename: () => null).withNotice('Upload failed: ${e.message}'));
    }
  }

  Future<void> _onDeleteRequested(DocumentDeleteRequested event, Emitter<DocumentsState> emit) async {
    try {
      await _api.deleteDocument(event.document.id);
      emit(
        state
            .copyWith(documents: [for (final d in state.documents) if (d.id != event.document.id) d])
            .withNotice('Deleted ${event.document.filename}.'),
      );
    } on ApiException catch (e) {
      emit(state.withNotice('Couldn\'t delete ${event.document.filename}: ${e.message}'));
    }
  }
}

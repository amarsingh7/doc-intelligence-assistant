import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../documents/documents_bloc.dart' show LoadStatus;

// Events

sealed class ChatEvent extends Equatable {
  const ChatEvent();

  @override
  List<Object?> get props => [];
}

/// The chat screen opened: load the document's earlier questions and answers.
final class ChatStarted extends ChatEvent {
  const ChatStarted();
}

final class QuestionAsked extends ChatEvent {
  const QuestionAsked(this.question);

  final String question;

  @override
  List<Object?> get props => [question];
}

/// Ask a failed question again (the entry at [index] in the chat).
final class QuestionRetried extends ChatEvent {
  const QuestionRetried(this.index);

  final int index;

  @override
  List<Object?> get props => [index];
}

// State

/// One row of the chat: a question and, once it arrives, its answer.
final class ChatEntry extends Equatable {
  const ChatEntry.pending(this.question) : message = null, error = null;

  ChatEntry.answered(ChatMessage this.message) : question = message.question, error = null;

  const ChatEntry.failed(this.question, String this.error) : message = null;

  final String question;
  final ChatMessage? message; // null until answered
  final String? error; // why asking failed

  bool get isPending => message == null && error == null;

  @override
  List<Object?> get props => [question, message, error];
}

final class ChatState extends Equatable {
  const ChatState({this.historyStatus = LoadStatus.initial, this.entries = const [], this.historyError});

  final LoadStatus historyStatus;
  final List<ChatEntry> entries; // oldest first
  final String? historyError;

  /// True while an answer is on its way: the input is disabled until it arrives.
  bool get asking => entries.any((e) => e.isPending);

  ChatState copyWith({LoadStatus? historyStatus, List<ChatEntry>? entries, String? historyError}) => ChatState(
    historyStatus: historyStatus ?? this.historyStatus,
    entries: entries ?? this.entries,
    historyError: historyError ?? this.historyError,
  );

  @override
  List<Object?> get props => [historyStatus, entries, historyError];
}

class ChatBloc extends Bloc<ChatEvent, ChatState> {
  ChatBloc(this._api, this.documentId) : super(const ChatState()) {
    on<ChatStarted>(_onStarted);
    on<QuestionAsked>((event, emit) => _ask(event.question.trim(), emit));
    on<QuestionRetried>(_onRetried);
  }

  final DocumentApi _api;
  final String documentId;

  Future<void> _onStarted(ChatStarted event, Emitter<ChatState> emit) async {
    emit(state.copyWith(historyStatus: LoadStatus.loading));
    try {
      final messages = await _api.listMessages(documentId);
      emit(
        state.copyWith(
          historyStatus: LoadStatus.success,
          // Keep a question asked while the history was loading.
          entries: [...messages.map(ChatEntry.answered), ...state.entries],
        ),
      );
    } on ApiException catch (e) {
      emit(state.copyWith(historyStatus: LoadStatus.failure, historyError: e.message));
    }
  }

  Future<void> _onRetried(QuestionRetried event, Emitter<ChatState> emit) async {
    final entry = state.entries[event.index];
    // While another answer is on its way, _ask would ignore the question,
    // so removing the failed entry first would lose it.
    if (entry.error == null || state.asking) return;
    emit(state.copyWith(entries: [...state.entries]..removeAt(event.index)));
    await _ask(entry.question, emit);
  }

  Future<void> _ask(String question, Emitter<ChatState> emit) async {
    // One question at a time: the LLM answers one by one anyway (20-30 s each).
    if (question.isEmpty || state.asking) return;
    emit(state.copyWith(entries: [...state.entries, ChatEntry.pending(question)]));
    ChatEntry result;
    try {
      result = ChatEntry.answered(await _api.ask(documentId, question));
    } on ApiException catch (e) {
      result = ChatEntry.failed(question, e.message);
    }
    // Replace the pending entry (always the last one) with the answer or the error.
    emit(state.copyWith(entries: [...state.entries]..last = result));
  }
}

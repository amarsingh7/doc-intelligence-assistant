import 'dart:async';

import 'package:bloc_test/bloc_test.dart';
import 'package:doc_assistant/api/api_client.dart';
import 'package:doc_assistant/api/models.dart';
import 'package:doc_assistant/chat/chat_bloc.dart';
import 'package:doc_assistant/documents/documents_bloc.dart' show LoadStatus;
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

import '../helpers.dart';

/// Lets the bloc handle the events added so far.
Future<void> _settle() => Future<void>.delayed(Duration.zero);

void main() {
  late MockDocumentApi api;
  const question = 'How many leave days?';
  const ready = ChatState(historyStatus: LoadStatus.success);

  setUp(() => api = MockDocumentApi());

  group('history', () {
    blocTest<ChatBloc, ChatState>(
      'loads earlier questions and answers',
      setUp: () => when(() => api.listMessages('doc-1')).thenAnswer((_) async => [answer(), notFound()]),
      build: () => ChatBloc(api, 'doc-1'),
      act: (bloc) => bloc.add(const ChatStarted()),
      expect: () => [
        const ChatState(historyStatus: LoadStatus.loading),
        ChatState(
          historyStatus: LoadStatus.success,
          entries: [ChatEntry.answered(answer()), ChatEntry.answered(notFound())],
        ),
      ],
    );

    blocTest<ChatBloc, ChatState>(
      'says why the history could not be loaded',
      setUp: () => when(() => api.listMessages(any())).thenThrow(const ApiException('Server down.')),
      build: () => ChatBloc(api, 'doc-1'),
      act: (bloc) => bloc.add(const ChatStarted()),
      expect: () => [
        const ChatState(historyStatus: LoadStatus.loading),
        const ChatState(historyStatus: LoadStatus.failure, historyError: 'Server down.'),
      ],
    );

    late Completer<List<ChatMessage>> history;
    blocTest<ChatBloc, ChatState>(
      'keeps a question asked while the history was still loading',
      setUp: () {
        history = Completer();
        when(() => api.listMessages(any())).thenAnswer((_) => history.future);
        when(() => api.ask(any(), any())).thenAnswer((_) async => answer(id: 'new', question: 'New?'));
      },
      build: () => ChatBloc(api, 'doc-1'),
      act: (bloc) async {
        bloc.add(const ChatStarted());
        bloc.add(const QuestionAsked('New?'));
        await _settle();
        history.complete([answer()]);
      },
      verify: (bloc) => expect(bloc.state.entries, [
        ChatEntry.answered(answer()),
        ChatEntry.answered(answer(id: 'new', question: 'New?')),
      ]),
    );
  });

  group('asking', () {
    blocTest<ChatBloc, ChatState>(
      'shows the question at once, then the answer',
      setUp: () => when(() => api.ask('doc-1', question)).thenAnswer((_) async => answer()),
      build: () => ChatBloc(api, 'doc-1'),
      seed: () => ready,
      act: (bloc) => bloc.add(const QuestionAsked('  $question \n')),
      expect: () => [
        const ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.pending(question)]),
        ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.answered(answer())]),
      ],
      verify: (_) => verify(() => api.ask('doc-1', question)).called(1), // trimmed
    );

    blocTest<ChatBloc, ChatState>(
      'ignores an empty question',
      build: () => ChatBloc(api, 'doc-1'),
      seed: () => ready,
      act: (bloc) => bloc.add(const QuestionAsked('   ')),
      expect: () => <ChatState>[],
      verify: (_) => verifyNever(() => api.ask(any(), any())),
    );

    late Completer<ChatMessage> reply;
    blocTest<ChatBloc, ChatState>(
      'ignores a second question while the first is being answered',
      setUp: () {
        reply = Completer();
        when(() => api.ask(any(), any())).thenAnswer((_) => reply.future);
      },
      build: () => ChatBloc(api, 'doc-1'),
      seed: () => ready,
      act: (bloc) async {
        bloc.add(const QuestionAsked(question));
        await _settle();
        bloc.add(const QuestionAsked('Another one?'));
        await _settle();
        reply.complete(answer());
      },
      expect: () => [
        const ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.pending(question)]),
        ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.answered(answer())]),
      ],
      verify: (_) => verify(() => api.ask(any(), any())).called(1),
    );
  });

  group('retry', () {
    blocTest<ChatBloc, ChatState>(
      'a failed question can be asked again',
      setUp: () {
        var calls = 0;
        when(() => api.ask(any(), any())).thenAnswer((_) async {
          if (calls++ == 0) throw const ApiException('The server took too long to answer. Please try again.');
          return answer();
        });
      },
      build: () => ChatBloc(api, 'doc-1'),
      seed: () => ready,
      act: (bloc) async {
        bloc.add(const QuestionAsked(question));
        await _settle();
        bloc.add(const QuestionRetried(0));
      },
      expect: () => [
        const ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.pending(question)]),
        const ChatState(
          historyStatus: LoadStatus.success,
          entries: [ChatEntry.failed(question, 'The server took too long to answer. Please try again.')],
        ),
        ready, // the failed entry is removed...
        const ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.pending(question)]), // ...and asked again
        ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.answered(answer())]),
      ],
    );

    late Completer<ChatMessage> reply;
    blocTest<ChatBloc, ChatState>(
      'a retry while another question is pending keeps the failed question',
      setUp: () {
        reply = Completer();
        when(() => api.ask(any(), any())).thenAnswer((_) => reply.future);
      },
      build: () => ChatBloc(api, 'doc-1'),
      seed: () => const ChatState(historyStatus: LoadStatus.success, entries: [ChatEntry.failed('Old?', 'Timeout.')]),
      act: (bloc) async {
        bloc.add(const QuestionAsked(question));
        await _settle();
        bloc.add(const QuestionRetried(0));
        await _settle();
        reply.complete(answer());
      },
      verify: (bloc) => expect(bloc.state.entries, [
        const ChatEntry.failed('Old?', 'Timeout.'),
        ChatEntry.answered(answer()),
      ]),
    );
  });
}

import 'dart:async';

import 'package:doc_assistant/api/api_client.dart';
import 'package:doc_assistant/api/models.dart';
import 'package:doc_assistant/chat/chat_entry_view.dart';
import 'package:doc_assistant/chat/chat_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

import '../helpers.dart';

void main() {
  late MockDocumentApi api;

  setUp(() => api = MockDocumentApi());

  Future<void> pumpChat(WidgetTester tester, {Document? doc}) async {
    await tester.pumpWidget(
      RepositoryProvider<DocumentApi>.value(
        value: api,
        child: MaterialApp(home: ChatPage(document: doc ?? document())),
      ),
    );
    await tester.pumpAndSettle();
  }

  TextField input(WidgetTester tester) => tester.widget<TextField>(find.byType(TextField));
  IconButton askButton(WidgetTester tester) =>
      tester.widget<IconButton>(find.widgetWithIcon(IconButton, Icons.arrow_upward_rounded));

  Future<void> ask(WidgetTester tester, String question) async {
    await tester.enterText(find.byType(TextField), question);
    await tester.pump(); // the Ask button turns on once there's text
    await tester.tap(find.byTooltip('Ask'));
  }

  testWidgets('shows earlier answers with their pages, and opens a cited passage', (tester) async {
    when(() => api.listMessages('doc-1')).thenAnswer((_) async => [answer()]);

    await pumpChat(tester);

    expect(find.text('How many leave days?'), findsOneWidget);
    expect(find.text('Employees get 25 days of paid leave [1].'), findsOneWidget);

    await tester.tap(find.text('Page 2'));
    await tester.pumpAndSettle();

    expect(find.text('Passage [1] · handbook.pdf'), findsOneWidget);
    expect(find.text('Employees get 25 days of paid leave per year.'), findsOneWidget);
    expect(find.text('Similarity to the question: 0.71'), findsOneWidget);
  });

  testWidgets('a "not found" answer has no citations', (tester) async {
    when(() => api.listMessages(any())).thenAnswer((_) async => [notFound()]);

    await pumpChat(tester);

    expect(find.text('I could not find this in the document.'), findsOneWidget);
    expect(find.byIcon(Icons.search_off), findsOneWidget);
    expect(find.byType(ActionChip), findsNothing);
  });

  testWidgets('Ask is off until a question is typed', (tester) async {
    when(() => api.listMessages(any())).thenAnswer((_) async => []);

    await pumpChat(tester);
    expect(askButton(tester).onPressed, isNull);

    await tester.enterText(find.byType(TextField), '   ');
    await tester.pump();
    expect(askButton(tester).onPressed, isNull); // spaces only

    await tester.enterText(find.byType(TextField), 'How many leave days?');
    await tester.pump();
    expect(askButton(tester).onPressed, isNotNull);
  });

  testWidgets('asking: the question shows at once, the input waits for the answer', (tester) async {
    final reply = Completer<ChatMessage>();
    when(() => api.listMessages(any())).thenAnswer((_) async => []);
    when(() => api.ask('doc-1', 'How many leave days?')).thenAnswer((_) => reply.future);

    await pumpChat(tester);
    await ask(tester, 'How many leave days?');
    await tester.pump(); // not pumpAndSettle: the dots never settle

    expect(find.text('How many leave days?'), findsOneWidget);
    expect(find.textContaining('Reading the document'), findsOneWidget);
    expect(input(tester).enabled, isFalse);
    expect(input(tester).controller!.text, isEmpty);

    reply.complete(answer());
    await tester.pumpAndSettle();

    expect(find.textContaining('Reading the document'), findsNothing);
    expect(find.text('Employees get 25 days of paid leave [1].'), findsOneWidget);
    expect(input(tester).enabled, isTrue);
  });

  testWidgets('while waiting, counts the seconds', (tester) async {
    final reply = Completer<ChatMessage>();
    when(() => api.listMessages(any())).thenAnswer((_) async => []);
    when(() => api.ask(any(), any())).thenAnswer((_) => reply.future);

    await pumpChat(tester);
    await ask(tester, 'How many leave days?');
    await tester.pump();
    expect(find.text('Answers take about 20–30 seconds'), findsOneWidget);

    // The counter uses a Stopwatch (real time) and redraws once a second (fake time).
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 1100)));
    await tester.pump(const Duration(seconds: 1));
    expect(find.textContaining(RegExp(r'^\d+ s · answers take')), findsOneWidget);

    reply.complete(answer());
    await tester.pumpAndSettle(); // the timer stops with the bubble: no pending timers at the end
  });

  testWidgets('a failed question shows why and can be retried', (tester) async {
    var calls = 0;
    when(() => api.listMessages(any())).thenAnswer((_) async => []);
    when(() => api.ask(any(), any())).thenAnswer((_) async {
      if (calls++ == 0) throw const ApiException('The local LLM is not available. Is Ollama running?');
      return answer();
    });

    await pumpChat(tester);
    await ask(tester, 'How many leave days?');
    await tester.pumpAndSettle();

    expect(find.text('The local LLM is not available. Is Ollama running?'), findsOneWidget);

    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(find.text('Employees get 25 days of paid leave [1].'), findsOneWidget);
    expect(find.text('Retry'), findsNothing);
  });

  testWidgets('copies an answer', (tester) async {
    String? copied;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String;
      return null;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
    when(() => api.listMessages(any())).thenAnswer((_) async => [answer()]);

    await pumpChat(tester);
    await tester.tap(find.byTooltip('Copy answer'));
    await tester.pump();

    expect(copied, 'Employees get 25 days of paid leave [1].');
    expect(find.text('Answer copied'), findsOneWidget);
  });

  testWidgets('a PDF without text explains why it cannot be asked about', (tester) async {
    when(() => api.listMessages(any())).thenAnswer((_) async => []);

    await pumpChat(tester, doc: document(status: 'no_text', chunkCount: 0));

    expect(find.textContaining('No text could be extracted'), findsOneWidget);
    expect(input(tester).enabled, isFalse);
    expect(askButton(tester).onPressed, isNull);
  });

  testWidgets('the history can be reloaded after a failure', (tester) async {
    var calls = 0;
    when(() => api.listMessages(any())).thenAnswer((_) async {
      if (calls++ == 0) throw const ApiException('Server down.');
      return [answer()];
    });

    await pumpChat(tester);
    expect(find.text("Couldn't load earlier questions"), findsOneWidget);
    expect(find.text('Server down.'), findsOneWidget);

    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(find.text('Employees get 25 days of paid leave [1].'), findsOneWidget);
  });

  testWidgets('a long answer with many citations fits a small phone screen', (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final citations = [
      for (var n = 1; n <= 5; n++)
        Citation(number: n, filename: 'handbook.pdf', pageNumber: 100 + n, text: 'Passage $n.', score: 0.5),
    ];
    when(() => api.listMessages(any())).thenAnswer(
      (_) async => [answer(text: 'A long answer. ' * 40, citations: citations)],
    );

    await pumpChat(tester); // an overflow would fail the test here

    expect(find.byType(ActionChip), findsNWidgets(5));
    expect(tester.getRect(find.byTooltip('Ask')).right, lessThanOrEqualTo(360));
  });

  testWidgets('large system text still fits a small phone screen', (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.6;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    when(() => api.listMessages(any())).thenAnswer((_) async => [answer(), notFound()]);

    await pumpChat(tester, doc: document(filename: 'a long file name for a quarterly report.pdf'));
    await tester.tap(find.byTooltip('Document details'));
    await tester.pumpAndSettle(); // an overflow in the chat or the sheet would fail here

    expect(find.text('Searchable passages'), findsOneWidget);
  });

  testWidgets('the details sheet shows what the backend knows about the PDF', (tester) async {
    when(() => api.listMessages(any())).thenAnswer((_) async => []);

    await pumpChat(tester);
    await tester.tap(find.byTooltip('Document details'));
    await tester.pumpAndSettle();

    expect(find.text('Searchable passages'), findsOneWidget);
    expect(find.text('12'), findsOneWidget);
    expect(find.text('51 KB'), findsOneWidget); // 52 000 bytes / 1024
    expect(find.text('Ready'), findsOneWidget);
  });

  testWidgets('the details sheet keeps its last row above the navigation bar', (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    // The app draws behind the system bars, so the sheet must leave room for this one.
    tester.view.padding = const FakeViewPadding(bottom: 48);
    addTearDown(tester.view.reset);
    when(() => api.listMessages(any())).thenAnswer((_) async => []);

    await pumpChat(tester);
    await tester.tap(find.byTooltip('Document details'));
    await tester.pumpAndSettle();

    // The whole row: its date can wrap onto a second line below the label.
    final lastRow = find.ancestor(of: find.text('Uploaded'), matching: find.byType(Row)).first;
    expect(tester.getRect(lastRow).bottom, lessThanOrEqualTo(640 - 48));
  });

  test('citation markers are picked out of the answer', () {
    const marker = TextStyle(fontWeight: FontWeight.w700);
    final span = withCitationMarkers('Leave is 25 days [1], or 30 [2, 3]. See section [3.2].', marker);

    final marked = [
      for (final s in span.children!.cast<TextSpan>())
        if (s.style == marker) s.text,
    ];
    expect(marked, ['[1]', '[2, 3]']); // [3.2] is a section number, not a citation
    expect(span.toPlainText(), 'Leave is 25 days [1], or 30 [2, 3]. See section [3.2].');
  });
}

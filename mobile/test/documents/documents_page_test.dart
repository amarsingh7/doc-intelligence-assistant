import 'package:doc_assistant/api/api_client.dart';
import 'package:doc_assistant/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

import '../helpers.dart';

void main() {
  late MockDocumentApi api;

  setUp(() => api = MockDocumentApi());

  Future<void> pumpApp(WidgetTester tester) async {
    await tester.pumpWidget(DocAssistantApp(api: api));
    await tester.pumpAndSettle();
  }

  testWidgets('with no documents, says how to start', (tester) async {
    when(() => api.listDocuments()).thenAnswer((_) async => []);

    await pumpApp(tester);

    expect(find.textContaining('No documents yet'), findsOneWidget);
    expect(find.text('Upload PDF'), findsOneWidget);
  });

  testWidgets('lists documents, and marks one without text', (tester) async {
    when(() => api.listDocuments()).thenAnswer(
      (_) async => [
        document(),
        document(id: 'scan', filename: 'scan.pdf', status: 'no_text', pageCount: 1, chunkCount: 0),
      ],
    );

    await pumpApp(tester);

    expect(find.text('handbook.pdf'), findsOneWidget);
    expect(find.textContaining('3 pages · 12 passages · '), findsOneWidget);
    expect(find.text('No text found (scanned?) · 1 page'), findsOneWidget);
  });

  testWidgets('shows the app name, and how many documents there are', (tester) async {
    when(() => api.listDocuments()).thenAnswer(
      (_) async => [document(), document(id: 'doc-2', filename: 'report.pdf')],
    );

    await pumpApp(tester);

    expect(find.text('Doc Assistant'), findsOneWidget);
    expect(find.text('Documents'), findsOneWidget);
    expect(find.bySemanticsLabel('2 documents'), findsOneWidget); // the count next to it
  });

  testWidgets('a long list scrolls, and its last document clears the upload button', (tester) async {
    when(() => api.listDocuments()).thenAnswer(
      (_) async => [for (var i = 1; i <= 25; i++) document(id: 'doc-$i', filename: 'file $i.pdf')],
    );

    await pumpApp(tester);
    expect(find.text('file 25.pdf'), findsNothing); // cards are built only when scrolled to

    await tester.drag(find.byType(CustomScrollView), const Offset(0, -5000)); // to the end
    await tester.pumpAndSettle();

    expect(find.text('Doc Assistant'), findsOneWidget); // the app bar stays at the top
    final lastCard = find.ancestor(of: find.text('file 25.pdf'), matching: find.byType(Card));
    expect(
      tester.getRect(lastCard).bottom,
      lessThan(tester.getRect(find.byType(FloatingActionButton)).top),
    );
  });

  testWidgets('when the server is down, says so and can retry', (tester) async {
    var calls = 0;
    when(() => api.listDocuments()).thenAnswer((_) async {
      if (calls++ == 0) throw const ApiException("Can't reach the server at http://127.0.0.1:8000. Is the backend running?");
      return [document()];
    });

    await pumpApp(tester);
    expect(find.textContaining("Can't reach the server"), findsOneWidget);

    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(find.text('handbook.pdf'), findsOneWidget);
  });

  testWidgets('deletes a document after asking first', (tester) async {
    when(() => api.listDocuments()).thenAnswer((_) async => [document()]);
    when(() => api.deleteDocument('doc-1')).thenAnswer((_) async {});

    await pumpApp(tester);
    await tester.tap(find.byTooltip('Delete'));
    await tester.pumpAndSettle();

    expect(find.text('handbook.pdf and its chat history will be deleted.'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'Delete'));
    await tester.pumpAndSettle();

    verify(() => api.deleteDocument('doc-1')).called(1);
    expect(find.text('Deleted handbook.pdf.'), findsOneWidget); // the snackbar
    expect(find.textContaining('No documents yet'), findsOneWidget);
  });

  testWidgets('cancelling the delete keeps the document', (tester) async {
    when(() => api.listDocuments()).thenAnswer((_) async => [document()]);

    await pumpApp(tester);
    await tester.tap(find.byTooltip('Delete'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    verifyNever(() => api.deleteDocument(any()));
    expect(find.text('handbook.pdf'), findsOneWidget);
  });

  testWidgets('fits a small phone screen', (tester) async {
    tester.view.physicalSize = const Size(360, 640); // logical pixels, with the ratio below
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    when(() => api.listDocuments()).thenAnswer(
      (_) async => [document(filename: 'a very long file name that will not fit on one line of a phone.pdf')],
    );

    await pumpApp(tester); // an overflow would fail the test here

    expect(tester.getRect(find.text('Upload PDF')).right, lessThanOrEqualTo(360));
    expect(tester.getRect(find.byTooltip('Delete')).right, lessThanOrEqualTo(360));
  });

  testWidgets('large system text still fits a small phone screen', (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.6;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    when(() => api.listDocuments()).thenAnswer(
      (_) async => [
        document(filename: 'a long file name for a quarterly report.pdf'),
        document(id: 'scan', filename: 'scan.pdf', status: 'no_text', pageCount: 1, chunkCount: 0),
      ],
    );

    await pumpApp(tester); // an overflow would fail the test here

    expect(find.text('scan.pdf'), findsOneWidget);
  });

  testWidgets('the dark theme shows the same list', (tester) async {
    when(() => api.listDocuments()).thenAnswer((_) async => [document()]);

    await tester.pumpWidget(DocAssistantApp(api: api, themeMode: ThemeMode.dark));
    await tester.pumpAndSettle();

    expect(Theme.of(tester.element(find.text('handbook.pdf'))).brightness, Brightness.dark);
    expect(find.textContaining('3 pages · 12 passages · '), findsOneWidget);
  });

  testWidgets('tapping a document opens its chat', (tester) async {
    when(() => api.listDocuments()).thenAnswer((_) async => [document()]);
    when(() => api.listMessages('doc-1')).thenAnswer((_) async => []);

    await pumpApp(tester);
    await tester.tap(find.text('handbook.pdf'));
    await tester.pumpAndSettle();

    expect(find.text('Ask a question about this document'), findsOneWidget);
    expect(find.widgetWithText(AppBar, 'handbook.pdf'), findsOneWidget);
  });
}

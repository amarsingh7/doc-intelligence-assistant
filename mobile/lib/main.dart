import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import 'api/api_client.dart';
import 'documents/documents_page.dart';

void main() {
  runApp(DocAssistantApp(api: ApiClient(baseUrl: defaultBaseUrl())));
}

class DocAssistantApp extends StatelessWidget {
  const DocAssistantApp({super.key, required this.api});

  /// The backend. Tests pass a fake.
  final DocumentApi api;

  @override
  Widget build(BuildContext context) {
    // Every screen below can get the API with context.read<DocumentApi>().
    return RepositoryProvider<DocumentApi>.value(
      value: api,
      child: MaterialApp(
        title: 'Document Assistant',
        theme: ThemeData(colorSchemeSeed: Colors.indigo),
        home: const DocumentsPage(),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import 'api/api_client.dart';
import 'documents/documents_page.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  // Draw behind the status and navigation bars; screens keep their content
  // clear of them with SafeArea and MediaQuery padding.
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(systemNavigationBarColor: Colors.transparent));
  runApp(DocAssistantApp(api: ApiClient(baseUrl: defaultBaseUrl())));
}

class DocAssistantApp extends StatelessWidget {
  const DocAssistantApp({super.key, required this.api, this.themeMode = ThemeMode.system});

  /// The backend. Tests pass a fake.
  final DocumentApi api;

  /// Light or dark: the phone's setting unless a test picks one.
  final ThemeMode themeMode;

  @override
  Widget build(BuildContext context) {
    // Every screen below can get the API with context.read<DocumentApi>().
    return RepositoryProvider<DocumentApi>.value(
      value: api,
      child: MaterialApp(
        title: 'Doc Assistant',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.light,
        darkTheme: AppTheme.dark,
        themeMode: themeMode,
        home: const DocumentsPage(),
      ),
    );
  }
}

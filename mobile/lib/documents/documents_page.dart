import 'dart:async';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../chat/chat_page.dart';
import '../format.dart';
import 'documents_bloc.dart';

class DocumentsPage extends StatelessWidget {
  const DocumentsPage({super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => DocumentsBloc(context.read<DocumentApi>())..add(const DocumentsRequested()),
      child: const DocumentsView(),
    );
  }
}

class DocumentsView extends StatelessWidget {
  const DocumentsView({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Documents')),
      body: BlocConsumer<DocumentsBloc, DocumentsState>(
        listenWhen: (previous, current) => previous.noticeCount != current.noticeCount,
        listener: (context, state) => ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(state.notice!))),
        builder: (context, state) => switch (state.status) {
          LoadStatus.initial || LoadStatus.loading => const Center(child: CircularProgressIndicator()),
          LoadStatus.failure => _MessageView(
            icon: Icons.cloud_off,
            message: state.error!,
            action: FilledButton(
              onPressed: () => context.read<DocumentsBloc>().add(const DocumentsRequested()),
              child: const Text('Retry'),
            ),
          ),
          LoadStatus.success when state.documents.isEmpty => const _MessageView(
            icon: Icons.picture_as_pdf_outlined,
            message: 'No documents yet.\nUpload a PDF to ask questions about it.',
          ),
          LoadStatus.success => RefreshIndicator(
            onRefresh: () {
              final done = Completer<void>();
              context.read<DocumentsBloc>().add(DocumentsRequested(done: done));
              return done.future;
            },
            child: ListView.separated(
              padding: const EdgeInsets.only(bottom: 88), // room for the upload button
              itemCount: state.documents.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (context, index) => _DocumentTile(state.documents[index]),
            ),
          ),
        },
      ),
      floatingActionButton: BlocSelector<DocumentsBloc, DocumentsState, bool>(
        selector: (state) => state.uploading,
        builder: (context, uploading) => FloatingActionButton.extended(
          onPressed: uploading ? null : () => _pickAndUpload(context),
          icon: uploading
              ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.upload_file),
          label: Text(uploading ? 'Uploading…' : 'Upload PDF'),
        ),
      ),
    );
  }

  Future<void> _pickAndUpload(BuildContext context) async {
    final bloc = context.read<DocumentsBloc>();
    final file = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: ['pdf']);
    if (file == null) return; // the user cancelled
    bloc.add(DocumentUploadRequested(file.name, await file.readAsBytes()));
  }
}

class _DocumentTile extends StatelessWidget {
  const _DocumentTile(this.document);

  final Document document;

  @override
  Widget build(BuildContext context) {
    final pages = plural(document.pageCount, 'page');
    final details = document.hasText
        ? '$pages · ${plural(document.chunkCount, 'passage')} · ${formatDate(document.createdAt)}'
        : 'No text found (scanned?) · $pages';
    return ListTile(
      leading: Icon(document.hasText ? Icons.picture_as_pdf : Icons.image_not_supported_outlined),
      title: Text(document.filename, maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(details),
      onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => ChatPage(document: document))),
      trailing: IconButton(
        icon: const Icon(Icons.delete_outline),
        tooltip: 'Delete',
        onPressed: () => _confirmDelete(context),
      ),
    );
  }

  Future<void> _confirmDelete(BuildContext context) async {
    final bloc = context.read<DocumentsBloc>();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete document?'),
        content: Text('${document.filename} and its chat history will be deleted.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed ?? false) bloc.add(DocumentDeleteRequested(document));
  }
}

/// A centred icon and message, used for the empty and error states.
class _MessageView extends StatelessWidget {
  const _MessageView({required this.icon, required this.message, this.action});

  final IconData icon;
  final String message;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 48, color: Theme.of(context).colorScheme.outline),
            const SizedBox(height: 16),
            Text(message, textAlign: TextAlign.center),
            if (action != null) ...[const SizedBox(height: 16), action!],
          ],
        ),
      ),
    );
  }
}

import 'dart:async';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../chat/chat_page.dart';
import '../format.dart';
import '../widgets.dart';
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
    final padding = MediaQuery.paddingOf(context);
    return Scaffold(
      body: BlocConsumer<DocumentsBloc, DocumentsState>(
        listenWhen: (previous, current) => previous.noticeCount != current.noticeCount,
        listener: (context, state) => _showSnackBar(context, state.notice!),
        builder: (context, state) => RefreshIndicator(
          // Pull to refresh works in every state, so a failed first load can be retried too.
          onRefresh: () => _refresh(context),
          edgeOffset: padding.top + kToolbarHeight, // the spinner appears below the app bar
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(), // pullable even when the content is short
            slivers: [
              const SliverAppBar(pinned: true, title: AppTitle()),
              SliverToBoxAdapter(
                child: _ListHeader(count: state.status == LoadStatus.success ? state.documents.length : null),
              ),
              if (state.uploadingFilename case final filename?)
                SliverPadding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                  sliver: SliverToBoxAdapter(child: _UploadCard(filename)),
                ),
              switch (state.status) {
                LoadStatus.initial || LoadStatus.loading => const _FillRest(
                  child: Center(child: CircularProgressIndicator()),
                ),
                LoadStatus.failure => _FillRest(
                  child: StatusMessage(
                    icon: Icons.cloud_off_rounded,
                    title: "Couldn't load your documents",
                    message: state.error,
                    error: true,
                    action: FilledButton.tonalIcon(
                      onPressed: () => context.read<DocumentsBloc>().add(const DocumentsRequested()),
                      icon: const Icon(Icons.refresh_rounded),
                      label: const Text('Retry'),
                    ),
                  ),
                ),
                LoadStatus.success when state.documents.isEmpty => _FillRest(
                  child: state.uploading
                      ? const SizedBox.shrink() // the upload card says what's happening
                      : const StatusMessage(
                          icon: Icons.picture_as_pdf_outlined,
                          title: 'No documents yet',
                          message: 'Upload a PDF, then ask questions about it. '
                              'Every answer shows the pages it comes from.',
                        ),
                ),
                LoadStatus.success => SliverPadding(
                  // Room at the bottom for the upload button and the navigation bar.
                  padding: EdgeInsets.fromLTRB(16, 0, 16, 96 + padding.bottom),
                  // Builds only the cards on screen, so a long list scrolls as smoothly as a short one.
                  sliver: SliverList.separated(
                    itemCount: state.documents.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 12),
                    itemBuilder: (context, index) {
                      final document = state.documents[index];
                      return _DocumentCard(document, key: ValueKey(document.id));
                    },
                  ),
                ),
              },
            ],
          ),
        ),
      ),
      floatingActionButton: BlocSelector<DocumentsBloc, DocumentsState, bool>(
        selector: (state) => state.uploading,
        builder: (context, uploading) {
          final colors = Theme.of(context).colorScheme;
          // A FAB doesn't look disabled on its own: grey it out while an upload runs.
          return FloatingActionButton.extended(
            onPressed: uploading ? null : () => _pickAndUpload(context),
            backgroundColor: uploading ? colors.surfaceContainerHighest : null,
            foregroundColor: uploading ? colors.onSurfaceVariant : null,
            icon: uploading
                ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.add_rounded),
            label: Text(uploading ? 'Uploading…' : 'Upload PDF'),
          );
        },
      ),
    );
  }

  Future<void> _refresh(BuildContext context) {
    final done = Completer<void>();
    context.read<DocumentsBloc>().add(DocumentsRequested(done: done));
    return done.future;
  }

  Future<void> _pickAndUpload(BuildContext context) async {
    final bloc = context.read<DocumentsBloc>();
    final PlatformFile? file;
    try {
      file = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: ['pdf']);
    } on Exception {
      // For example, the phone refused access to its files.
      if (context.mounted) _showSnackBar(context, "Couldn't open the file picker.");
      return;
    }
    if (file == null) return; // the user cancelled

    // Check the size before reading the file: a huge file would only be refused.
    final size = file.lengthSync() ?? await file.length();
    if (size != null && size > maxUploadBytes) {
      if (context.mounted) {
        _showSnackBar(context, '${file.name} is ${formatSize(size)}. The limit is ${formatSize(maxUploadBytes)}.');
      }
      return;
    }
    try {
      bloc.add(DocumentUploadRequested(file.name, await file.readAsBytes()));
    } on Exception {
      if (context.mounted) _showSnackBar(context, "Couldn't read ${file.name}.");
    }
  }

  static void _showSnackBar(BuildContext context, String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }
}

/// The app's name with its mark, for the top bar.
class AppTitle extends StatelessWidget {
  const AppTitle({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        DecoratedBox(
          decoration: BoxDecoration(
            color: colors.primary,
            borderRadius: const BorderRadius.all(Radius.circular(10)),
          ),
          child: SizedBox.square(
            dimension: 34,
            child: Icon(Icons.auto_stories_rounded, size: 20, color: colors.onPrimary),
          ),
        ),
        const SizedBox(width: 12),
        const Flexible(child: Text('Doc Assistant', maxLines: 1, overflow: TextOverflow.ellipsis)),
      ],
    );
  }
}

/// "Documents" above the list, with how many there are once they have loaded.
class _ListHeader extends StatelessWidget {
  const _ListHeader({required this.count});

  final int? count; // null while loading, or when loading failed

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final count = this.count ?? 0;
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Flexible(child: Text('Documents', style: text.titleLarge)),
              if (count > 0) ...[
                const SizedBox(width: 8),
                Semantics(
                  container: true,
                  label: plural(count, 'document'),
                  excludeSemantics: true,
                  child: DecoratedBox(
                    decoration: ShapeDecoration(color: colors.secondaryContainer, shape: const StadiumBorder()),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                      child: Text(
                        '$count',
                        style: text.labelLarge?.copyWith(color: colors.onSecondaryContainer),
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
          if (count > 0) ...[
            const SizedBox(height: 2),
            Text(
              'Tap one to ask questions about it.',
              style: text.bodyMedium?.copyWith(color: colors.onSurfaceVariant),
            ),
          ],
        ],
      ),
    );
  }
}

/// The rest of the screen below the heading, for a spinner or a message,
/// centred in the part the upload button doesn't cover.
class _FillRest extends StatelessWidget {
  const _FillRest({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return SliverFillRemaining(
      hasScrollBody: false, // grows to fit the message when the text is large
      child: Padding(padding: const EdgeInsets.only(bottom: 96), child: child),
    );
  }
}

/// One uploaded PDF: tap to ask questions about it.
class _DocumentCard extends StatelessWidget {
  const _DocumentCard(this.document, {super.key});

  final Document document;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final pages = plural(document.pageCount, 'page');
    final details = document.hasText
        ? '$pages · ${plural(document.chunkCount, 'passage')} · ${formatDay(document.createdAt)}'
        : 'No text found (scanned?) · $pages';
    return Card(
      child: InkWell(
        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => ChatPage(document: document))),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 4, 14),
          child: Row(
            children: [
              FileBadge(hasText: document.hasText),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(document.filename, style: text.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 2),
                    Text(
                      details,
                      style: text.bodyMedium?.copyWith(color: document.hasText ? colors.onSurfaceVariant : colors.error),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
              IconButton(
                icon: const Icon(Icons.delete_outline_rounded),
                color: colors.onSurfaceVariant,
                tooltip: 'Delete',
                onPressed: () => _confirmDelete(context),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _confirmDelete(BuildContext context) async {
    final bloc = context.read<DocumentsBloc>();
    final colors = Theme.of(context).colorScheme;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        icon: const Icon(Icons.delete_outline_rounded),
        title: const Text('Delete document?'),
        content: Text('${document.filename} and its chat history will be deleted.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: colors.error, foregroundColor: colors.onError),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed ?? false) bloc.add(DocumentDeleteRequested(document));
  }
}

/// The file being uploaded, with a progress bar. The server extracts, chunks
/// and embeds it before answering, so this takes a second or two.
class _UploadCard extends StatelessWidget {
  const _UploadCard(this.filename);

  final String filename;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    return Card(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                const FileBadge(hasText: true, uploading: true),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(filename, style: text.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                      const SizedBox(height: 2),
                      Text(
                        'Reading and indexing…',
                        style: text.bodyMedium?.copyWith(color: colors.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          // Its own layer: the bar repaints every frame without repainting the list.
          const RepaintBoundary(child: LinearProgressIndicator()),
        ],
      ),
    );
  }
}

/// A rounded square with a PDF icon; red for a PDF without text.
class FileBadge extends StatelessWidget {
  const FileBadge({super.key, required this.hasText, this.uploading = false});

  final bool hasText;
  final bool uploading;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: hasText ? colors.primaryContainer : colors.errorContainer,
        borderRadius: const BorderRadius.all(Radius.circular(12)),
      ),
      child: SizedBox.square(
        dimension: 44,
        child: Icon(
          uploading
              ? Icons.upload_file_rounded
              : hasText
              ? Icons.picture_as_pdf_rounded
              : Icons.image_not_supported_outlined,
          color: hasText ? colors.onPrimaryContainer : colors.onErrorContainer,
        ),
      ),
    );
  }
}

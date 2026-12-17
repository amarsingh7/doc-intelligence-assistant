import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../documents/documents_bloc.dart' show LoadStatus;
import '../format.dart';
import 'chat_bloc.dart';

/// Ask questions about one document. Earlier questions and answers load from the backend.
class ChatPage extends StatelessWidget {
  const ChatPage({super.key, required this.document});

  final Document document;

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (context) => ChatBloc(context.read<DocumentApi>(), document.id)..add(const ChatStarted()),
      child: ChatView(document: document),
    );
  }
}

class ChatView extends StatefulWidget {
  const ChatView({super.key, required this.document});

  final Document document;

  @override
  State<ChatView> createState() => _ChatViewState();
}

class _ChatViewState extends State<ChatView> {
  final _question = TextEditingController();

  @override
  void dispose() {
    _question.dispose();
    super.dispose();
  }

  void _send() {
    if (_question.text.trim().isEmpty) return;
    context.read<ChatBloc>().add(QuestionAsked(_question.text));
    _question.clear();
  }

  @override
  Widget build(BuildContext context) {
    final document = widget.document;
    return Scaffold(
      appBar: AppBar(
        title: Text(document.filename, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            icon: const Icon(Icons.info_outline),
            tooltip: 'Document details',
            onPressed: () => showModalBottomSheet<void>(
              context: context,
              builder: (_) => _DocumentDetails(document),
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          if (!document.hasText)
            Container(
              width: double.infinity,
              color: Theme.of(context).colorScheme.errorContainer,
              padding: const EdgeInsets.all(12),
              child: const Text(
                'No text could be extracted from this PDF (it may be a scanned image), '
                'so questions about it can\'t be answered.',
              ),
            ),
          Expanded(
            child: BlocBuilder<ChatBloc, ChatState>(
              builder: (context, state) => switch (state.historyStatus) {
                LoadStatus.initial || LoadStatus.loading => const Center(child: CircularProgressIndicator()),
                LoadStatus.failure when state.entries.isEmpty => _CenteredMessage(
                  'Couldn\'t load earlier questions: ${state.historyError}',
                  action: TextButton(
                    onPressed: () => context.read<ChatBloc>().add(const ChatStarted()),
                    child: const Text('Retry'),
                  ),
                ),
                _ when state.entries.isEmpty => const _CenteredMessage(
                  'Ask a question about this document.\n'
                  'Answers come only from the document and show the pages they are based on.',
                ),
                _ => ListView.builder(
                  // Reversed, so the newest entry sits at the bottom and stays in view.
                  reverse: true,
                  padding: const EdgeInsets.all(12),
                  itemCount: state.entries.length,
                  itemBuilder: (context, i) {
                    final index = state.entries.length - 1 - i;
                    return _EntryView(entry: state.entries[index], index: index);
                  },
                ),
              },
            ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 8, 8),
              child: BlocSelector<ChatBloc, ChatState, bool>(
                selector: (state) => state.asking,
                builder: (context, asking) {
                  final enabled = document.hasText && !asking;
                  return Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _question,
                          enabled: enabled,
                          minLines: 1,
                          maxLines: 4,
                          maxLength: 1000, // the backend's limit
                          textInputAction: TextInputAction.send,
                          onSubmitted: (_) => _send(),
                          decoration: InputDecoration(
                            hintText: asking ? 'Waiting for the answer…' : 'Ask a question',
                            border: const OutlineInputBorder(),
                            counterText: '',
                          ),
                        ),
                      ),
                      const SizedBox(width: 4),
                      IconButton.filled(
                        icon: const Icon(Icons.send),
                        tooltip: 'Ask',
                        onPressed: enabled ? _send : null,
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// A question bubble on the right, and below it the answer, a "thinking" card, or an error.
class _EntryView extends StatelessWidget {
  const _EntryView({required this.entry, required this.index});

  final ChatEntry entry;
  final int index;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final message = entry.message;
    final asking = context.select((ChatBloc bloc) => bloc.state.asking);
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: _Bubble(color: colors.primaryContainer, child: Text(entry.question)),
          ),
          const SizedBox(height: 8),
          if (entry.isPending)
            const _Bubble(
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2)),
                  SizedBox(width: 12),
                  Flexible(child: Text('Reading the document… answers take about 20–30 seconds.')),
                ],
              ),
            )
          else if (entry.error != null)
            _Bubble(
              color: colors.errorContainer,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(entry.error!),
                  TextButton(
                    // One question at a time: wait for the pending answer first.
                    onPressed: asking ? null : () => context.read<ChatBloc>().add(QuestionRetried(index)),
                    child: const Text('Retry'),
                  ),
                ],
              ),
            )
          else if (message!.found)
            _Bubble(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SelectableText(message.answer),
                  if (message.citations.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      children: [for (final c in message.citations) _CitationChip(c)],
                    ),
                  ],
                ],
              ),
            )
          else
            _Bubble(
              color: colors.surfaceContainerHighest,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.search_off, size: 20, color: colors.onSurfaceVariant),
                  const SizedBox(width: 8),
                  Flexible(child: Text(message.answer)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// "[1] Page 3": opens the cited passage, so the reader can check the answer.
class _CitationChip extends StatelessWidget {
  const _CitationChip(this.citation);

  final Citation citation;

  @override
  Widget build(BuildContext context) {
    return ActionChip(
      avatar: const Icon(Icons.description_outlined, size: 18),
      label: Text('[${citation.number}] Page ${citation.pageNumber}'),
      tooltip: 'Show the passage',
      onPressed: () => showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (context) => DraggableScrollableSheet(
          expand: false,
          initialChildSize: 0.5,
          builder: (context, scrollController) => ListView(
            controller: scrollController,
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                'Passage [${citation.number}] · page ${citation.pageNumber}',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              Text(citation.filename, style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 12),
              SelectableText(citation.text),
              const SizedBox(height: 12),
              Text(
                'Similarity to the question: ${citation.score.toStringAsFixed(2)}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.child, this.color});

  final Widget child;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 600),
        child: Card(
          margin: EdgeInsets.zero,
          color: color,
          child: Padding(padding: const EdgeInsets.all(12), child: child),
        ),
      ),
    );
  }
}

class _CenteredMessage extends StatelessWidget {
  const _CenteredMessage(this.message, {this.action});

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
            Text(message, textAlign: TextAlign.center),
            ?action,
          ],
        ),
      ),
    );
  }
}

class _DocumentDetails extends StatelessWidget {
  const _DocumentDetails(this.document);

  final Document document;

  @override
  Widget build(BuildContext context) {
    final rows = {
      'File': document.filename,
      'Pages': '${document.pageCount}',
      'Searchable passages': '${document.chunkCount}',
      'Size': '${(document.sizeBytes / 1024).toStringAsFixed(0)} KB',
      'Status': document.hasText ? 'Ready' : 'No text found (scanned?)',
      'Uploaded': formatDate(document.createdAt),
    };
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Document details', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 12),
            for (final MapEntry(:key, :value) in rows.entries)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(width: 160, child: Text(key, style: Theme.of(context).textTheme.bodySmall)),
                    Expanded(child: Text(value)),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../documents/documents_bloc.dart' show LoadStatus;
import '../format.dart';
import '../widgets.dart';
import 'chat_bloc.dart';
import 'chat_entry_view.dart';
import 'sheets.dart';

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
  final _scroll = ScrollController();

  @override
  void dispose() {
    _question.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _send() {
    if (_question.text.trim().isEmpty) return;
    context.read<ChatBloc>().add(QuestionAsked(_question.text));
    _question.clear();
    // The list is reversed: offset 0 is the bottom, where the new question appears.
    if (_scroll.hasClients && _scroll.offset > 0) {
      _scroll.animateTo(0, duration: const Duration(milliseconds: 300), curve: Curves.easeOutCubic);
    }
  }

  @override
  Widget build(BuildContext context) {
    final document = widget.document;
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 0,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(document.filename, style: text.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
            Text(
              document.hasText
                  ? '${plural(document.pageCount, 'page')} · ${plural(document.chunkCount, 'passage')}'
                  : 'No text found',
              style: text.bodySmall?.copyWith(color: colors.onSurfaceVariant),
              maxLines: 1,
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.info_outline_rounded),
            tooltip: 'Document details',
            onPressed: () => showDocumentDetails(context, document),
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: BlocBuilder<ChatBloc, ChatState>(
              builder: (context, state) => switch (state.historyStatus) {
                LoadStatus.initial || LoadStatus.loading => const Center(child: CircularProgressIndicator()),
                LoadStatus.failure when state.entries.isEmpty => StatusMessage(
                  icon: Icons.cloud_off_rounded,
                  title: "Couldn't load earlier questions",
                  message: state.historyError,
                  error: true,
                  action: FilledButton.tonalIcon(
                    onPressed: () => context.read<ChatBloc>().add(const ChatStarted()),
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('Retry'),
                  ),
                ),
                _ when state.entries.isEmpty && !document.hasText => const StatusMessage(
                  icon: Icons.image_not_supported_outlined,
                  title: 'Nothing to search in this PDF',
                  message: 'No text could be extracted from it (it may be a scanned image), '
                      'so questions about it can\'t be answered.',
                  error: true,
                ),
                _ when state.entries.isEmpty => const StatusMessage(
                  icon: Icons.forum_outlined,
                  title: 'Ask a question about this document',
                  message: 'Answers come only from this PDF, and show the pages they are based on.',
                ),
                _ => ListView.builder(
                  controller: _scroll,
                  // Reversed, so the newest entry sits at the bottom and stays in view.
                  reverse: true,
                  keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                  itemCount: state.entries.length,
                  itemBuilder: (context, i) {
                    final index = state.entries.length - 1 - i; // oldest first in the state
                    // Keyed by its place in the conversation, so an entry keeps its
                    // animations when a new question pushes it up the list.
                    return ChatEntryView(key: ValueKey(index), entry: state.entries[index], index: index);
                  },
                  findChildIndexCallback: (key) {
                    final index = (key as ValueKey<int>).value;
                    final count = state.entries.length;
                    return index < count ? count - 1 - index : null;
                  },
                ),
              },
            ),
          ),
          BlocSelector<ChatBloc, ChatState, bool>(
            selector: (state) => state.asking,
            builder: (context, asking) => _InputBar(
              controller: _question,
              hasText: document.hasText,
              asking: asking,
              onSend: _send,
            ),
          ),
        ],
      ),
    );
  }
}

class _InputBar extends StatelessWidget {
  const _InputBar({required this.controller, required this.hasText, required this.asking, required this.onSend});

  final TextEditingController controller;
  final bool hasText; // false for a scanned PDF: nothing to ask about
  final bool asking; // an answer is on its way: one question at a time
  final VoidCallback onSend;

  static const _maxLength = 1000; // the backend's limit

  @override
  Widget build(BuildContext context) {
    final enabled = hasText && !asking;
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: TextField(
                controller: controller,
                enabled: enabled,
                minLines: 1,
                maxLines: 5,
                maxLength: _maxLength,
                textCapitalization: TextCapitalization.sentences,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => onSend(),
                // Show the count only near the limit.
                buildCounter: (_, {required currentLength, required isFocused, maxLength}) =>
                    currentLength > _maxLength - 100 ? Text('$currentLength / $_maxLength') : null,
                decoration: InputDecoration(
                  hintText: !hasText
                      ? 'This PDF has no text to search'
                      : asking
                      ? 'Waiting for the answer…'
                      : 'Ask about this document',
                ),
              ),
            ),
            const SizedBox(width: 8),
            // Enabled only when there's something to send.
            ValueListenableBuilder<TextEditingValue>(
              valueListenable: controller,
              builder: (context, value, _) => IconButton.filled(
                icon: const Icon(Icons.arrow_upward_rounded),
                tooltip: 'Ask',
                iconSize: 24,
                style: IconButton.styleFrom(minimumSize: const Size.square(52)),
                onPressed: enabled && value.text.trim().isNotEmpty ? onSend : null,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

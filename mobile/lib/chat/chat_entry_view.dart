import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../api/models.dart';
import 'chat_bloc.dart';
import 'sheets.dart';

/// One question and, below it, its answer, a "reading" bubble, or an error.
class ChatEntryView extends StatelessWidget {
  const ChatEntryView({super.key, required this.entry, required this.index});

  final ChatEntry entry;
  final int index; // its place in the conversation, for Retry

  static const _duration = Duration(milliseconds: 250);

  @override
  Widget build(BuildContext context) {
    final message = entry.message;
    final Widget reply = entry.isPending
        ? const _PendingAnswer(key: ValueKey('pending'))
        : entry.error != null
        ? _FailedAnswer(key: const ValueKey('error'), error: entry.error!, index: index)
        : message!.found
        ? _Answer(key: const ValueKey('answer'), message: message)
        : _NotFoundAnswer(key: const ValueKey('not found'), answer: message.answer);

    return Padding(
      padding: const EdgeInsets.only(bottom: 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // A question just asked slides in; questions from the history don't.
          entry.isPending ? _AppearIn(child: _QuestionBubble(entry.question)) : _QuestionBubble(entry.question),
          const SizedBox(height: 12),
          // The reply cross-fades from "reading" to the answer while its height animates.
          AnimatedSize(
            duration: _duration,
            curve: Curves.easeOutCubic,
            alignment: Alignment.topCenter,
            child: AnimatedSwitcher(
              duration: _duration,
              layoutBuilder: (current, previous) =>
                  Stack(alignment: Alignment.topLeft, children: [...previous, ?current]),
              child: reply,
            ),
          ),
        ],
      ),
    );
  }
}

class _QuestionBubble extends StatelessWidget {
  const _QuestionBubble(this.question);

  final String question;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Align(
      alignment: Alignment.centerRight,
      child: Padding(
        padding: const EdgeInsets.only(left: 48),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: colors.primary,
              borderRadius: const BorderRadius.only(
                topLeft: Radius.circular(20),
                topRight: Radius.circular(20),
                bottomLeft: Radius.circular(20),
                bottomRight: Radius.circular(6),
              ),
            ),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              child: Text(
                question,
                style: Theme.of(context).textTheme.bodyLarge?.copyWith(color: colors.onPrimary),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The left-hand bubble every kind of reply sits in.
class _ReplyBubble extends StatelessWidget {
  const _ReplyBubble({required this.child, this.color, this.border = false});

  final Widget child;
  final Color? color;
  final bool border;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 640),
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: color ?? colors.surfaceContainerLow,
            border: border ? Border.all(color: colors.outlineVariant.withValues(alpha: 0.6)) : null,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(6),
              topRight: Radius.circular(20),
              bottomLeft: Radius.circular(20),
              bottomRight: Radius.circular(20),
            ),
          ),
          child: Padding(padding: const EdgeInsets.fromLTRB(16, 14, 16, 14), child: child),
        ),
      ),
    );
  }
}

/// An answer, its sources, and a copy button. Long-press selects part of it.
class _Answer extends StatelessWidget {
  const _Answer({super.key, required this.message});

  final ChatMessage message;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    return _ReplyBubble(
      border: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SelectionArea(
            child: Text.rich(
              withCitationMarkers(
                message.answer,
                TextStyle(color: colors.primary, fontWeight: FontWeight.w700),
              ),
              style: text.bodyLarge,
            ),
          ),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Expanded(
                child: Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [for (final c in message.citations) _CitationChip(c)],
                ),
              ),
              IconButton(
                icon: const Icon(Icons.copy_rounded, size: 20),
                color: colors.onSurfaceVariant,
                tooltip: 'Copy answer',
                visualDensity: VisualDensity.compact,
                onPressed: () async {
                  final messenger = ScaffoldMessenger.of(context);
                  await Clipboard.setData(ClipboardData(text: message.answer));
                  messenger
                    ..hideCurrentSnackBar()
                    ..showSnackBar(const SnackBar(content: Text('Answer copied')));
                },
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// The answer's text, with citation markers like "[1]" or "[1, 3]" in [markerStyle].
TextSpan withCitationMarkers(String answer, TextStyle markerStyle) {
  final spans = <TextSpan>[];
  var start = 0;
  for (final match in RegExp(r'\[\d+(?:\s*,\s*\d+)*\]').allMatches(answer)) {
    if (match.start > start) spans.add(TextSpan(text: answer.substring(start, match.start)));
    spans.add(TextSpan(text: match.group(0), style: markerStyle));
    start = match.end;
  }
  if (start < answer.length) spans.add(TextSpan(text: answer.substring(start)));
  return TextSpan(children: spans);
}

/// "(1) Page 2": opens the cited passage, so the reader can check the answer.
class _CitationChip extends StatelessWidget {
  const _CitationChip(this.citation);

  final Citation citation;

  @override
  Widget build(BuildContext context) {
    return ActionChip(
      avatar: NumberBadge(citation.number),
      label: Text('Page ${citation.pageNumber}'),
      tooltip: 'Show passage [${citation.number}]',
      onPressed: () => showCitation(context, citation),
    );
  }
}

class _NotFoundAnswer extends StatelessWidget {
  const _NotFoundAnswer({super.key, required this.answer});

  final String answer;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    return _ReplyBubble(
      color: colors.surfaceContainerHighest,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.search_off, color: colors.onSurfaceVariant),
          const SizedBox(width: 12),
          Flexible(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(answer, style: text.bodyLarge),
                const SizedBox(height: 4),
                Text(
                  'Try other words, or ask about something this document covers.',
                  style: text.bodySmall?.copyWith(color: colors.onSurfaceVariant),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _FailedAnswer extends StatelessWidget {
  const _FailedAnswer({super.key, required this.error, required this.index});

  final String error;
  final int index;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    // One question at a time: Retry waits while another answer is on its way.
    final asking = context.select((ChatBloc bloc) => bloc.state.asking);
    return _ReplyBubble(
      color: colors.errorContainer,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.error_outline_rounded, color: colors.onErrorContainer),
              const SizedBox(width: 12),
              Flexible(child: Text(error, style: TextStyle(color: colors.onErrorContainer))),
            ],
          ),
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              style: TextButton.styleFrom(foregroundColor: colors.onErrorContainer),
              onPressed: asking ? null : () => context.read<ChatBloc>().add(QuestionRetried(index)),
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Retry'),
            ),
          ),
        ],
      ),
    );
  }
}

/// Shown while the model answers (about 20 s on a laptop CPU): moving dots and
/// a seconds counter, so a long wait doesn't look like a frozen app.
class _PendingAnswer extends StatefulWidget {
  const _PendingAnswer({super.key});

  @override
  State<_PendingAnswer> createState() => _PendingAnswerState();
}

class _PendingAnswerState extends State<_PendingAnswer> with SingleTickerProviderStateMixin {
  late final _dots = AnimationController(vsync: this, duration: const Duration(milliseconds: 1200))..repeat();
  late final Timer _ticker;
  final _elapsed = Stopwatch()..start();

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => setState(() {}));
  }

  @override
  void dispose() {
    _ticker.cancel();
    _dots.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final seconds = _elapsed.elapsed.inSeconds;
    return _ReplyBubble(
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          RepaintBoundary(child: _TypingDots(_dots, color: colors.primary)),
          const SizedBox(width: 14),
          Flexible(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Reading the document…', style: text.bodyLarge),
                Text(
                  seconds < 1 ? 'Answers take about 20–30 seconds' : '$seconds s · answers take about 20–30 seconds',
                  style: text.bodySmall?.copyWith(color: colors.onSurfaceVariant),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Three dots that pulse one after another.
class _TypingDots extends AnimatedWidget {
  const _TypingDots(Animation<double> animation, {required this.color}) : super(listenable: animation);

  final Color color;

  @override
  Widget build(BuildContext context) {
    final t = (listenable as Animation<double>).value;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (var i = 0; i < 3; i++)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 2.5),
            child: DecoratedBox(
              decoration: BoxDecoration(
                // Each dot peaks a third of a cycle after the previous one.
                color: color.withValues(alpha: 0.25 + 0.75 * (0.5 + 0.5 * math.sin(2 * math.pi * (t - i / 3)))),
                shape: BoxShape.circle,
              ),
              child: const SizedBox.square(dimension: 8),
            ),
          ),
      ],
    );
  }
}

/// Fades and slides its child in once, when it's first built.
class _AppearIn extends StatelessWidget {
  const _AppearIn({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 220),
      curve: Curves.easeOutCubic,
      child: child,
      builder: (context, value, child) => Opacity(
        opacity: value,
        child: Transform.translate(offset: Offset(0, 12 * (1 - value)), child: child),
      ),
    );
  }
}

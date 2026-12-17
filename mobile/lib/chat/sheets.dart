import 'package:flutter/material.dart';

import '../api/models.dart';
import '../format.dart';

/// The cited passage, so the reader can check the answer against the document.
Future<void> showCitation(BuildContext context, Citation citation) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (context) {
      final colors = Theme.of(context).colorScheme;
      final text = Theme.of(context).textTheme;
      return DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.55,
        minChildSize: 0.3,
        maxChildSize: 0.95,
        builder: (context, scrollController) => ListView(
          controller: scrollController,
          padding: EdgeInsets.fromLTRB(24, 0, 24, 24 + _navigationBarHeight(context)),
          children: [
            Row(
              children: [
                NumberBadge(citation.number, size: 32),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Page ${citation.pageNumber}', style: text.titleMedium),
                      Text(
                        'Passage [${citation.number}] · ${citation.filename}',
                        style: text.bodySmall?.copyWith(color: colors.onSurfaceVariant),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            DecoratedBox(
              decoration: BoxDecoration(
                color: colors.surfaceContainerHighest,
                borderRadius: const BorderRadius.all(Radius.circular(16)),
              ),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: SelectableText(citation.text, style: text.bodyLarge),
              ),
            ),
            const SizedBox(height: 12),
            Text(
              'Similarity to the question: ${citation.score.toStringAsFixed(2)}',
              style: text.bodySmall?.copyWith(color: colors.onSurfaceVariant),
            ),
          ],
        ),
      );
    },
  );
}

/// What the backend knows about the PDF.
Future<void> showDocumentDetails(BuildContext context, Document document) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true, // as tall as its rows need, even with large system text
    useSafeArea: true,
    builder: (context) {
      final colors = Theme.of(context).colorScheme;
      final text = Theme.of(context).textTheme;
      final rows = [
        (Icons.description_outlined, 'File', document.filename),
        (Icons.menu_book_outlined, 'Pages', '${document.pageCount}'),
        (Icons.segment_rounded, 'Searchable passages', '${document.chunkCount}'),
        (Icons.sd_storage_outlined, 'Size', formatSize(document.sizeBytes)),
        (
          document.hasText ? Icons.check_circle_outline_rounded : Icons.error_outline_rounded,
          'Status',
          document.hasText ? 'Ready' : 'No text found (scanned?)',
        ),
        (Icons.schedule_rounded, 'Uploaded', formatDate(document.createdAt)),
      ];
      return SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(24, 0, 24, 24 + _navigationBarHeight(context)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Document details', style: text.titleMedium),
            const SizedBox(height: 8),
            for (final (icon, label, value) in rows)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 10),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(icon, size: 20, color: colors.onSurfaceVariant),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Text(label, style: text.bodyMedium?.copyWith(color: colors.onSurfaceVariant)),
                    ),
                    Expanded(child: Text(value, style: text.bodyMedium)),
                  ],
                ),
              ),
          ],
        ),
      );
    },
  );
}

/// The app draws behind the system navigation bar (see main.dart), and
/// `useSafeArea` keeps a sheet clear of the top of the screen only. Without
/// this space the last row sits under the bar; MIUI's bar is opaque black.
double _navigationBarHeight(BuildContext context) => MediaQuery.paddingOf(context).bottom;

/// A citation's number in a filled circle.
class NumberBadge extends StatelessWidget {
  const NumberBadge(this.number, {super.key, this.size = 20});

  final int number;
  final double size;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(color: colors.primary, shape: BoxShape.circle),
      child: SizedBox.square(
        dimension: size,
        child: Center(
          child: Text(
            '$number',
            style: TextStyle(
              color: colors.onPrimary,
              fontSize: size * 0.55,
              fontWeight: FontWeight.w700,
              height: 1,
            ),
          ),
        ),
      ),
    );
  }
}

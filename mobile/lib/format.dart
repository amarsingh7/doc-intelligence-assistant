/// Small text helpers shared by the screens and the blocs.
library;

/// "1 page", "3 pages".
String plural(int count, String word) => '$count $word${count == 1 ? '' : 's'}';

/// 2026-12-17, in the device's time zone.
String formatDate(DateTime date) {
  final local = date.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${local.year}-${two(local.month)}-${two(local.day)}';
}

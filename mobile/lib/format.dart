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

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "Today", "Yesterday", "3 Dec", or "3 Dec 2025" for another year; in the device's time zone.
String formatDay(DateTime date, {DateTime? now}) {
  final local = date.toLocal();
  final today = (now ?? DateTime.now()).toLocal();
  final days = DateTime(today.year, today.month, today.day).difference(DateTime(local.year, local.month, local.day)).inDays;
  if (days == 0) return 'Today';
  if (days == 1) return 'Yesterday';
  final day = '${local.day} ${_months[local.month - 1]}';
  return local.year == today.year ? day : '$day ${local.year}';
}

/// "820 bytes", "51 KB", "4.2 MB".
String formatSize(int bytes) {
  if (bytes < 1024) return '$bytes bytes';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(0)} KB';
  return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
}

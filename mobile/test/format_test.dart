import 'package:doc_assistant/format.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('plural', () {
    expect(plural(1, 'page'), '1 page');
    expect(plural(3, 'page'), '3 pages');
    expect(plural(0, 'passage'), '0 passages');
  });

  test('formatDay says today and yesterday, and the year only when it differs', () {
    final now = DateTime(2026, 12, 17, 9);
    expect(formatDay(DateTime(2026, 12, 17, 0, 5), now: now), 'Today');
    expect(formatDay(DateTime(2026, 12, 16, 23, 59), now: now), 'Yesterday');
    expect(formatDay(DateTime(2026, 12, 3), now: now), '3 Dec');
    expect(formatDay(DateTime(2025, 1, 30), now: now), '30 Jan 2025');
  });

  test('formatSize', () {
    expect(formatSize(820), '820 bytes');
    expect(formatSize(52000), '51 KB');
    expect(formatSize(4400000), '4.2 MB');
  });
}

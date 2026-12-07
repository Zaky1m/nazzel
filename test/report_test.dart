import 'package:flutter_test/flutter_test.dart';
import 'package:nazzel/ui/report.dart';

void main() {
  test('only the site name of a link is kept', () {
    expect(reportHost('https://www.instagram.com/reel/DeoFWsgytsW/?exln=abc'), 'instagram.com');
    expect(reportHost('not a link'), '');
  });

  test('links and post ids are removed from engine notes', () {
    const note =
        "DownloadError: ERROR: [Instagram] DeoFWsgytsW: This content isn't available https://www.instagram.com/reel/DeoFWsgytsW/";
    final out = scrubNote(note);
    expect(out, isNot(contains('DeoFWsgytsW')));
    expect(out, isNot(contains('http')));
    expect(out, contains('[Instagram]:'));
  });

  test('the report lists what the developer needs and nothing else', () {
    final text = buildReport(
      host: 'instagram.com',
      code: 'private',
      note: '',
      info: {'app': '1.3.1 (7)', 'engine': 'engine 1.3.1', 'ytdlp': '2026.10.21', 'android': '15 (API 35)'},
    );
    expect(text.split('\n').first, 'Nazzel problem report');
    expect(text, contains('Site: instagram.com'));
    expect(text, contains('Error: private'));
    expect(text, isNot(contains('Note:')));
  });
}

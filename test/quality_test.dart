import 'package:flutter_test/flutter_test.dart';
import 'package:nazzel/engine/models.dart';
import 'package:nazzel/ui/quality.dart';

QualityOption video(String id, int q) => QualityOption(id: id, kind: 'video', quality: q, label: '${q}p');
const audio = QualityOption(id: 'audio', kind: 'audio', quality: 0, label: 'audio');

void main() {
  group('extractUrl', () {
    test('finds the first link inside shared text', () {
      expect(extractUrl('Watch this https://www.facebook.com/share/r/1M abc'), 'https://www.facebook.com/share/r/1M');
    });
    test('drops trailing punctuation', () {
      expect(extractUrl('(https://youtu.be/x).'), 'https://youtu.be/x');
    });
    test('returns null without a link', () {
      expect(extractUrl('no link here'), isNull);
    });
  });

  group('qualityDetail', () {
    test('shows the size of a video option', () {
      const o = QualityOption(id: 'q720', kind: 'video', quality: 720, label: '720p', size: 52428800);
      expect(qualityDetail(o), '50.0 ᴍʙ');
    });
    test('shows bitrate and size of an audio option', () {
      const o = QualityOption(id: 'a1', kind: 'audio', quality: 0, label: 'audio', size: 3145728, bitrate: 128);
      expect(qualityDetail(o), '128 ᴋʙᴘѕ · 3.0 ᴍʙ');
    });
    test('is empty when nothing is known', () => expect(qualityDetail(audio), ''));
  });

  group('pickQuality', () {
    final options = [video('q1080', 1080), video('q720', 720), video('q480', 480), audio];
    test('defaults to the best video', () => expect(pickQuality(options, null).id, 'q1080'));
    test('respects the saved limit', () => expect(pickQuality(options, '720').id, 'q720'));
    test('never goes above the limit', () => expect(pickQuality(options, '600').id, 'q480'));
    test('falls back to audio when there is no video', () => expect(pickQuality([audio], '720').id, 'audio'));
  });

  test('qualityLabel names ranked options without a size', () {
    expect(qualityLabel(const QualityOption(id: 'f2', kind: 'video', quality: 0, label: 'tier1')), 'الأعلى');
    expect(qualityLabel(const QualityOption(id: 'f1', kind: 'video', quality: 0, label: 'tier2')), 'متوسطة');
    expect(qualityLabel(const QualityOption(id: 'f3', kind: 'video', quality: 0, label: 'tier3')), 'أقل');
  });

  test('qualityLabel names options for people', () {
    expect(qualityLabel(audio), 'صوت فقط');
    expect(qualityLabel(const QualityOption(id: 'best', kind: 'video', quality: 0, label: 'best')), 'الأعلى');
    expect(qualityLabel(video('q720', 720)), '720ᴘ');
  });
}

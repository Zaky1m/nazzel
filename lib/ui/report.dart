import 'package:flutter/material.dart';

import '../core/strings.dart';
import '../core/theme.dart';
import '../engine/engine_api.dart';

/// Site name only: the path, the query and the video id of a link are never part of a report.
String reportHost(String url) {
  final host = Uri.tryParse(url)?.host.toLowerCase() ?? '';
  return host.startsWith('www.') ? host.substring(4) : host;
}

/// Engine notes can carry the link and the post id ("[Instagram] DeoFWsgytsW: ..."); both are removed.
String scrubNote(String note) {
  final text = note
      .replaceAll(RegExp(r'https?://\S+'), '')
      .replaceAllMapped(RegExp(r'(\[[^\]]+\])\s+[\w-]{5,}:'), (m) => '${m[1]}:')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
  return text.length > 200 ? '${text.substring(0, 200)}...' : text;
}

String buildReport({
  required String host,
  required String code,
  required String note,
  required Map<String, dynamic> info,
}) => [
  'Nazzel problem report',
  'Site: ${host.isEmpty ? '-' : host}',
  'Error: ${code.isEmpty ? 'unknown' : code}',
  if (note.isNotEmpty) 'Note: $note',
  'App: ${info['app'] ?? '-'}',
  'Engine: ${info['engine'] ?? '-'}',
  'yt-dlp: ${info['ytdlp'] ?? '-'}',
  'Android: ${info['android'] ?? '-'}',
].join('\n');

/// Shows exactly what would be sent and hands it to the system share sheet only when the user agrees.
Future<void> showReport(BuildContext context, {required String url, required String code, String note = ''}) async {
  final api = EngineApi.instance;
  final text = buildReport(host: reportHost(url), code: code, note: scrubNote(note), info: await api.reportInfo());
  if (!context.mounted) return;
  final p = context.nz;
  final send = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text(S.reportTitle),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(S.reportBody, style: TextStyle(color: p.mute, fontSize: 13, height: 1.5)),
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: p.surface, borderRadius: BorderRadius.circular(12)),
              child: SelectableText(
                text,
                textDirection: TextDirection.ltr,
                style: TextStyle(color: p.text, fontSize: 12, height: 1.45),
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text(S.cancel)),
        TextButton(onPressed: () => Navigator.pop(c, true), child: const Text(S.reportSend)),
      ],
    ),
  );
  if (send == true) await api.shareText(text);
}

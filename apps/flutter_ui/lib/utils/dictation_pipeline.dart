/// Dart mirror of `DictationPipeline.kt` & `shared/dictation-tests/core_cases.json`.
class DictationResult {
  const DictationResult({required this.cleaned, required this.formatted});
  final String cleaned;
  final String formatted;
}

class DictationPipeline {
  DictationPipeline._();

  static final RegExp _fillerRe =
      RegExp(r'\b(umm+|uhh+|err+|ah+|matlab|yaar)\b', caseSensitive: false);
  static final RegExp _selfCorrectionRe = RegExp(
      r'\b[^,.!?\s]+(?:,\s*|\s+)(?:sorry|no|nahi|actually),?\s+',
      caseSensitive: false);
  static final RegExp _snakeCaseRe =
      RegExp(r'^snake\s+case\s+(.+)$', caseSensitive: false);
  static final RegExp _whitespaceRe = RegExp(r'\s+');
  static final RegExp _newLineRe =
      RegExp(r'\s+new\s+line\s+', caseSensitive: false);

  static String cleanLight(String raw) {
    var s = raw.trim();
    s = s.replaceAll(_fillerRe, '');
    s = s.replaceAll(_whitespaceRe, ' ').trim();
    s = s.replaceAll(_selfCorrectionRe, '');
    s = s.replaceAll(_whitespaceRe, ' ').trim();
    return s.replaceFirst(RegExp(r'^[, ]+'), '').trim();
  }

  static String formatForApp(String cleaned, {String appCategory = 'chat'}) {
    final raw = cleaned.trim();
    if (raw.isEmpty) return '';

    if (appCategory.toLowerCase() == 'code') {
      final m = _snakeCaseRe.firstMatch(raw);
      if (m != null) {
        return (m.group(1) ?? '')
            .trim()
            .toLowerCase()
            .replaceAll(_whitespaceRe, '_');
      }
      return raw;
    }

    final lines = raw
        .split(_newLineRe)
        .map((seg) {
          final t = seg.trim();
          if (t.isEmpty) return '';
          return t[0].toUpperCase() + t.substring(1);
        })
        .where((s) => s.isNotEmpty)
        .toList();

    final joined = lines.join('\n');
    if (joined.isNotEmpty && !'.!?'.contains(joined[joined.length - 1])) {
      return '$joined.';
    }
    return joined;
  }

  static DictationResult process(
    String raw, {
    String level = 'light',
    String appCategory = 'chat',
  }) {
    final cleaned = level.toLowerCase() == 'none' ? raw.trim() : cleanLight(raw);
    final formatted = formatForApp(cleaned, appCategory: appCategory);
    return DictationResult(cleaned: cleaned, formatted: formatted);
  }
}

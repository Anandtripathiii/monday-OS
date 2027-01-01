import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../theme/coral_tokens.dart';
import '../../utils/dictation_pipeline.dart';
import '../../widgets/coral_components.dart';

class DictationPage extends StatefulWidget {
  const DictationPage({
    super.key,
    required this.defaultLevel,
    required this.defaultLang,
    required this.onSaveDefaults,
    required this.onSaveToHistory,
  });

  final String defaultLevel;
  final String defaultLang;
  final void Function(String level, String lang) onSaveDefaults;
  final void Function(String raw, String cleaned, String finalText)
      onSaveToHistory;

  @override
  State<DictationPage> createState() => _DictationPageState();
}

class _DictationPageState extends State<DictationPage> {
  final _ctrl = TextEditingController(
    text: 'umm Tuesday, sorry, Friday send my link pls',
  );
  final _fromCtrl = TextEditingController();
  final _toCtrl = TextEditingController();
  late String _level;
  late String _lang;
  String _appCategory = 'chat';
  final Map<String, String> _customReplacements = {
    'pls': 'please',
  };

  static const _presets = [
    (
      'EN Correction',
      'chat',
      'umm Tuesday, sorry, Friday send my link pls',
    ),
    (
      'Hinglish',
      'chat',
      'yaar kal nahi, parso 3 baje meeting rakhna',
    ),
    (
      'Hindi Fillers',
      'chat',
      'matlab aaj shaam ko report bhej dena',
    ),
    (
      'List Note',
      'notes',
      'buy milk new line call mom new line pay rent',
    ),
    (
      'Snake Case',
      'code',
      'snake case user auth token',
    ),
  ];

  @override
  void initState() {
    super.initState();
    _level = widget.defaultLevel;
    _lang = widget.defaultLang;
  }

  @override
  void dispose() {
    _ctrl.dispose();
    _fromCtrl.dispose();
    _toCtrl.dispose();
    super.dispose();
  }

  String _applyReplacements(String text) {
    var out = text;
    _customReplacements.forEach((from, to) {
      if (from.trim().isEmpty) return;
      out = out.replaceAll(
        RegExp('\\b${RegExp.escape(from.trim())}\\b', caseSensitive: false),
        to.trim(),
      );
    });
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final res = DictationPipeline.process(
      _ctrl.text,
      level: _level == 'none' ? 'none' : 'light',
      appCategory: _appCategory,
    );
    final finalText =
        _level == 'polished' ? _applyReplacements(res.formatted) : res.formatted;
    final rawWords =
        _ctrl.text.trim().isEmpty ? 0 : _ctrl.text.trim().split(RegExp(r'\s+')).length;
    final finalWords =
        finalText.trim().isEmpty ? 0 : finalText.trim().split(RegExp(r'\s+')).length;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        const DesktopPageHeading(
          title: 'Dictation',
          subtitle:
              '3-step cleanup pipeline, language bias, and custom replacements.',
        ),
        const SectionHeader(title: 'Cleanup Level & Language'),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final lvl in ['none', 'light', 'polished'])
              ChoiceChip(
                label: Text(lvl[0].toUpperCase() + lvl.substring(1)),
                selected: _level == lvl,
                onSelected: (_) {
                  setState(() => _level = lvl);
                  widget.onSaveDefaults(_level, _lang);
                },
              ),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final cat in ['chat', 'notes', 'email', 'code'])
              ChoiceChip(
                label: Text('App: ${cat[0].toUpperCase()}${cat.substring(1)}'),
                selected: _appCategory == cat,
                onSelected: (_) => setState(() => _appCategory = cat),
              ),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final lg in ['en', 'hinglish', 'hi'])
              ChoiceChip(
                label: Text(lg.toUpperCase()),
                selected: _lang == lg,
                onSelected: (_) {
                  setState(() => _lang = lg);
                  widget.onSaveDefaults(_level, _lang);
                },
              ),
          ],
        ),
        const SizedBox(height: 16),

        const SectionHeader(title: 'Shared Core Test Presets'),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: _presets
              .map(
                (p) => ActionChip(
                  label: Text(p.$1, style: const TextStyle(fontSize: 12)),
                  onPressed: () {
                    setState(() {
                      _appCategory = p.$2;
                      _ctrl.text = p.$3;
                    });
                  },
                ),
              )
              .toList(),
        ),
        const SizedBox(height: 16),

        TextField(
          controller: _ctrl,
          maxLines: 3,
          onChanged: (_) => setState(() {}),
          decoration: const InputDecoration(
            labelText: 'Raw Dictation Input',
            hintText: 'Speak or type raw text...',
          ),
        ),
        const SizedBox(height: 12),

        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Text(
                      'Output Preview',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const Spacer(),
                    StatusPill(
                      label: '$rawWords → $finalWords words',
                      ok: true,
                      neutral: true,
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  'Cleaned: ${res.cleaned}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 8),
                SelectableText(
                  finalText,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                    color: CoralTokens.coralRed,
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton.icon(
                      onPressed: finalText.isEmpty
                          ? null
                          : () {
                              Clipboard.setData(ClipboardData(text: finalText));
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('Copied final dictation.'),
                                ),
                              );
                            },
                      icon: const Icon(Icons.copy, size: 16),
                      label: const Text('Copy Final'),
                    ),
                    OutlinedButton.icon(
                      onPressed: finalText.isEmpty
                          ? null
                          : () {
                              widget.onSaveToHistory(
                                _ctrl.text.trim(),
                                res.cleaned,
                                finalText,
                              );
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('Saved to History.'),
                                ),
                              );
                            },
                      icon: const Icon(Icons.history, size: 16),
                      label: const Text('Save to History'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 18),

        const SectionHeader(title: 'Polished Custom Replacements'),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              children: [
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _fromCtrl,
                        decoration: const InputDecoration(labelText: 'Replace'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: _toCtrl,
                        decoration: const InputDecoration(labelText: 'With'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    IconButton.filled(
                      onPressed: () {
                        final f = _fromCtrl.text.trim();
                        final t = _toCtrl.text.trim();
                        if (f.isEmpty || t.isEmpty) return;
                        setState(() {
                          _customReplacements[f] = t;
                          _fromCtrl.clear();
                          _toCtrl.clear();
                        });
                      },
                      icon: const Icon(Icons.add),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: _customReplacements.entries
                      .map(
                        (e) => InputChip(
                          label: Text('${e.key} → ${e.value}'),
                          onDeleted: () => setState(
                            () => _customReplacements.remove(e.key),
                          ),
                        ),
                      )
                      .toList(),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

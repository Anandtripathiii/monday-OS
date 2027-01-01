import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';

class HistoryPage extends StatefulWidget {
  const HistoryPage({
    super.key,
    required this.items,
    required this.onRetryInAgent,
    required this.onToggleFlag,
    required this.onDelete,
  });

  final List<HistoryItem> items;
  final void Function(String command) onRetryInAgent;
  final void Function(HistoryItem item) onToggleFlag;
  final void Function(HistoryItem item) onDelete;

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  String _query = '';
  String _modeFilter = 'all'; // all | agent | dictation | flagged

  @override
  Widget build(BuildContext context) {
    final q = _query.trim().toLowerCase();
    final filtered = widget.items.where((h) {
      if (_modeFilter == 'agent' && h.mode != 'agent') return false;
      if (_modeFilter == 'dictation' && h.mode != 'dictation') return false;
      if (_modeFilter == 'flagged' && !h.flaggedWrong) return false;
      if (q.isNotEmpty &&
          !h.title.toLowerCase().contains(q) &&
          !h.subtitle.toLowerCase().contains(q)) {
        return false;
      }
      return true;
    }).toList();

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        DesktopPageHeading(
          title: 'History',
          subtitle:
              'Showing ${filtered.length} of ${widget.items.length} item(s) across Dictation and Agent.',
        ),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  onChanged: (v) => setState(() => _query = v),
                  decoration: const InputDecoration(
                    prefixIcon: Icon(Icons.search, size: 18),
                    hintText: 'Search history...',
                  ),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final f in [
                      ('all', 'All (${widget.items.length})'),
                      ('agent', 'Agent'),
                      ('dictation', 'Dictation'),
                      ('flagged', 'Flagged'),
                    ])
                      ChoiceChip(
                        label: Text(f.$2, style: const TextStyle(fontSize: 12)),
                        selected: _modeFilter == f.$1,
                        onSelected: (_) => setState(() => _modeFilter = f.$1),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        if (filtered.isEmpty)
          const EmptyStateCard(
            icon: Icons.history,
            title: 'No matching history',
            subtitle: 'Agent commands and saved dictations appear here.',
          )
        else
          ...filtered.map(
            (h) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(13),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 6,
                        runSpacing: 4,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          StatusPill(
                            label: h.mode == 'dictation' ? 'Dictation' : 'Agent',
                            ok: true,
                            neutral: true,
                          ),
                          Text(
                            h.appName,
                            style: TextStyle(
                              fontSize: 11.5,
                              color: context.accentColor,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          Text(
                            formatEpochTime(h.updatedAt),
                            style: TextStyle(
                              fontSize: 11,
                              color: context.textMutedColor,
                            ),
                          ),
                          if (h.flaggedWrong)
                            const StatusPill(label: 'Flagged', ok: false),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        h.title,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                      if (h.subtitle.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(
                          h.subtitle,
                          style: TextStyle(
                            fontSize: 12.5,
                            color: context.textMutedColor,
                          ),
                        ),
                      ],
                      const SizedBox(height: 6),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          IconButton(
                            visualDensity: VisualDensity.compact,
                            tooltip: 'Copy',
                            icon: const Icon(Icons.copy, size: 17),
                            onPressed: () {
                              Clipboard.setData(
                                ClipboardData(
                                  text: h.subtitle.isNotEmpty
                                      ? h.subtitle
                                      : h.title,
                                ),
                              );
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Copied.')),
                              );
                            },
                          ),
                          if (h.mode == 'agent')
                            IconButton(
                              visualDensity: VisualDensity.compact,
                              tooltip: 'Retry in Agent',
                              icon: const Icon(Icons.replay, size: 17),
                              onPressed: () => widget.onRetryInAgent(h.title),
                            ),
                          IconButton(
                            visualDensity: VisualDensity.compact,
                            tooltip: h.flaggedWrong
                                ? 'Unflag entry'
                                : 'Flag as wrong',
                            icon: Icon(
                              h.flaggedWrong ? Icons.flag : Icons.outlined_flag,
                              size: 17,
                              color: h.flaggedWrong ? context.dangerColor : null,
                            ),
                            onPressed: () => widget.onToggleFlag(h),
                          ),
                          IconButton(
                            visualDensity: VisualDensity.compact,
                            tooltip: 'Delete entry',
                            icon: const Icon(Icons.delete_outline, size: 17),
                            onPressed: () => widget.onDelete(h),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

/// Matches desktop `InsightsView` (`MainSuiteTabs.tsx`) with tabular metrics & 100-session lock card.
class InsightsPage extends StatelessWidget {
  const InsightsPage({
    super.key,
    required this.snapshot,
    required this.onRefresh,
  });

  final AppSnapshot snapshot;
  final Future<void> Function() onRefresh;

  @override
  Widget build(BuildContext context) {
    final sessions = snapshot.history.length;
    final agentCount =
        snapshot.history.where((h) => h.mode == 'agent').length;
    final dictCount =
        snapshot.history.where((h) => h.mode == 'dictation').length;
    final threshold = 100;
    final unlocked = sessions >= threshold;
    final pct = ((sessions / threshold) * 100).round().clamp(0, 100);
    final totalTasks = snapshot.tasks.length;
    final doneTasks = snapshot.tasks.where((t) => t.isDone).length;
    final estWords = snapshot.history.fold<int>(
      0,
      (sum, h) =>
          sum +
          (h.title.trim().isEmpty
              ? 0
              : h.title.trim().split(RegExp(r'\s+')).length),
    );
    final estMinSaved = ((estWords / 42.0) - (estWords / 138.0)).clamp(0, 9999);

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          DesktopPageHeading(
            title: 'Insights',
            subtitle:
                'Your voice throughput, time saved, and app usage breakdown.',
            trailing: OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              ),
              onPressed: onRefresh,
              icon: const Icon(Icons.refresh, size: 15),
              label: const Text('Refresh', style: TextStyle(fontSize: 12)),
            ),
          ),

          Row(
            children: [
              Expanded(
                child: MetricTile(
                  icon: Icons.text_fields,
                  label: 'Words Processed',
                  value: '$estWords',
                  caption: '$sessions total session(s)',
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: MetricTile(
                  icon: Icons.timer_outlined,
                  label: 'Time Saved',
                  value: '${estMinSaved.toStringAsFixed(0)} min',
                  caption: '138 vs 42 WPM',
                  accentIcon: true,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'WEEKLY ALLOWANCE',
                    style: TextStyle(
                      fontSize: 10.5,
                      fontWeight: FontWeight.w600,
                      letterSpacing: 0.6,
                      color: context.textMutedColor,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Dictation Unlimited',
                    style: context.monoStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Agent runs: $agentCount • Dictation runs: $dictCount • Done tasks: $doneTasks/$totalTasks',
                    style: TextStyle(
                      fontSize: 12,
                      color: context.textMutedColor,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),

          // Desktop lock-overlay milestone card
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  Icon(
                    unlocked ? Icons.lock_open : Icons.lock_outline,
                    size: 22,
                    color: context.accentColor,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    unlocked
                        ? 'Detailed App Analytics Unlocked'
                        : 'Unlock Detailed App Analytics at $threshold Sessions',
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '$sessions of $threshold sessions completed ($pct%)',
                    style: TextStyle(
                      fontSize: 12,
                      color: context.textMutedColor,
                    ),
                  ),
                  const SizedBox(height: 10),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(99),
                    child: LinearProgressIndicator(
                      value: (sessions / threshold).clamp(0.0, 1.0),
                      minHeight: 6,
                      color: context.accentColor,
                      backgroundColor: context.trackMutedColor,
                    ),
                  ),
                  const SizedBox(height: 14),
                  SubTile(
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Encrypted Notes', style: TextStyle(fontSize: 13)),
                        Text(
                          '${snapshot.notes.length}',
                          style: context.monoStyle(fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 6),
                  SubTile(
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Pending Sync Items', style: TextStyle(fontSize: 13)),
                        Text(
                          '${snapshot.sync.outboxCount}',
                          style: context.monoStyle(fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

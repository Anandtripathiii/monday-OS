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
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          onChanged: (v) => setState(() => _query = v),
          decoration: const InputDecoration(
            prefixIcon: Icon(Icons.search),
            hintText: 'Search history...',
          ),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final f in [
              ('all', 'All (${widget.items.length})'),
              ('agent', 'Agent'),
              ('dictation', 'Dictation'),
              ('flagged', 'Flagged'),
            ])
              ChoiceChip(
                label: Text(f.$2),
                selected: _modeFilter == f.$1,
                onSelected: (_) => setState(() => _modeFilter = f.$1),
              ),
          ],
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
              padding: const EdgeInsets.only(bottom: 10),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            h.mode == 'dictation'
                                ? Icons.mic
                                : Icons.auto_awesome,
                            size: 18,
                            color: CoralTokens.coralRed,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              h.title,
                              style: Theme.of(context)
                                  .textTheme
                                  .titleSmall
                                  ?.copyWith(fontWeight: FontWeight.w600),
                            ),
                          ),
                          if (h.flaggedWrong)
                            const StatusPill(
                              label: 'Flagged',
                              ok: false,
                            )
                          else
                            StatusPill(
                              label: h.mode,
                              ok: true,
                              neutral: true,
                            ),
                        ],
                      ),
                      if (h.subtitle.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(
                          h.subtitle,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Text(
                            formatEpochTime(h.updatedAt),
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                          const Spacer(),
                          IconButton(
                            tooltip: 'Copy',
                            icon: const Icon(Icons.copy, size: 18),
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
                              tooltip: 'Retry in Agent',
                              icon: const Icon(Icons.replay, size: 18),
                              onPressed: () => widget.onRetryInAgent(h.title),
                            ),
                          IconButton(
                            tooltip: h.flaggedWrong
                                ? 'Unflag entry'
                                : 'Flag as wrong',
                            icon: Icon(
                              h.flaggedWrong
                                  ? Icons.flag
                                  : Icons.outlined_flag,
                              size: 18,
                              color: h.flaggedWrong ? CoralTokens.danger : null,
                            ),
                            onPressed: () => widget.onToggleFlag(h),
                          ),
                          IconButton(
                            tooltip: 'Delete entry',
                            icon: const Icon(Icons.delete_outline, size: 18),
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

class InsightsPage extends StatelessWidget {
  const InsightsPage({super.key, required this.snapshot});
  final AppSnapshot snapshot;

  @override
  Widget build(BuildContext context) {
    final sessions = snapshot.history.length;
    final agentCount =
        snapshot.history.where((h) => h.mode == 'agent').length;
    final dictCount =
        snapshot.history.where((h) => h.mode == 'dictation').length;
    final flaggedCount =
        snapshot.history.where((h) => h.flaggedWrong).length;
    final totalTasks = snapshot.tasks.length;
    final doneTasks = snapshot.tasks.where((t) => t.isDone).length;
    final taskRatio = totalTasks == 0 ? 0.0 : doneTasks / totalTasks;
    final agentRatio = sessions == 0 ? 0.0 : agentCount / sessions;
    final totalExpense =
        snapshot.expenses.fold<double>(0, (sum, e) => sum + e.amount);
    final milestoneRatio = (sessions / 100.0).clamp(0.0, 1.0);

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(
                      'Usage Milestone',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const Spacer(),
                    StatusPill(
                      label: '$sessions / 100 sessions',
                      ok: sessions >= 100,
                      warn: sessions < 100,
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                ClipRRect(
                  borderRadius: BorderRadius.circular(99),
                  child: LinearProgressIndicator(
                    value: milestoneRatio,
                    minHeight: 8,
                    color: CoralTokens.coralRed,
                    backgroundColor: CoralTokens.coralSoft,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  sessions >= 100
                      ? 'Full insights unlocked!'
                      : '${100 - sessions} more sessions to unlock deep trend insights.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                icon: Icons.auto_awesome,
                label: 'Agent Sessions',
                value: '$agentCount',
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                icon: Icons.mic_none,
                label: 'Dictation Runs',
                value: '$dictCount',
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                icon: Icons.note_outlined,
                label: 'Encrypted Notes',
                value: '${snapshot.notes.length}',
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                icon: Icons.payments_outlined,
                label: 'Tracked Spend',
                value:
                    '${snapshot.appPrefs.currencySymbol}${totalExpense.toStringAsFixed(0)}',
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Breakdown',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 12),
                _BarRow(
                  label: 'Task Completion ($doneTasks / $totalTasks)',
                  value: taskRatio,
                ),
                const SizedBox(height: 12),
                _BarRow(
                  label: 'Agent vs Dictation Share ($agentCount / $sessions)',
                  value: agentRatio,
                ),
                const SizedBox(height: 12),
                Text(
                  'Flagged for review: $flaggedCount · Pending outbox: ${snapshot.sync.outboxCount}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _BarRow extends StatelessWidget {
  const _BarRow({required this.label, required this.value});
  final String label;
  final double value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Expanded(
              child: Text(label, style: Theme.of(context).textTheme.bodySmall),
            ),
            Text(
              '${(value * 100).round()}%',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(99),
          child: LinearProgressIndicator(
            value: value.clamp(0.0, 1.0),
            minHeight: 7,
            color: CoralTokens.coralRed,
            backgroundColor: CoralTokens.coralSoft,
          ),
        ),
      ],
    );
  }
}

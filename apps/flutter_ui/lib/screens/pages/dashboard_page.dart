import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';
import '../../widgets/monday_orb.dart';

class DashboardPage extends StatelessWidget {
  const DashboardPage({
    super.key,
    required this.snapshot,
    required this.onNavigate,
    required this.onSyncNow,
    required this.onQuickCommand,
  });

  final AppSnapshot snapshot;
  final void Function(MondayPage page) onNavigate;
  final VoidCallback onSyncNow;
  final void Function(String command) onQuickCommand;

  String _greeting() {
    final hour = DateTime.now().hour;
    final prefix = hour < 12
        ? 'Good morning'
        : (hour < 17 ? 'Good afternoon' : 'Good evening');
    final name = snapshot.appPrefs.userName.trim();
    return name.isEmpty ? prefix : '$prefix, $name';
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final openTasks = snapshot.tasks.where((t) => !t.isDone).length;
    final pendingReminders =
        snapshot.reminders.where((r) => !r.completed).toList();
    final totalExpense =
        snapshot.expenses.fold<double>(0, (sum, e) => sum + e.amount);
    final currency = snapshot.appPrefs.currencySymbol;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        // Hero Greeting Card
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                MondayOrb(
                  state: snapshot.sync.hasError
                      ? OrbVisualState.error
                      : OrbVisualState.standby,
                  size: 62,
                  onTap: () => onNavigate(MondayPage.agent),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _greeting(),
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const SizedBox(height: 4),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [
                          StatusPill(
                            label: snapshot.devConfig.isSupabaseConfigured
                                ? (snapshot.sync.hasError
                                    ? 'Sync Error'
                                    : 'Synced')
                                : 'Local Mode',
                            ok: snapshot.devConfig.isSupabaseConfigured &&
                                !snapshot.sync.hasError,
                            warn: !snapshot.devConfig.isSupabaseConfigured,
                          ),
                          if (snapshot.appPrefs.privateMode)
                            const StatusPill(
                              label: 'Private Mode',
                              ok: false,
                              warn: true,
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),

        // Quick Actions
        const SectionHeader(title: 'Quick Actions'),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            ActionChip(
              avatar: const Icon(Icons.auto_awesome, size: 16),
              label: const Text('Ask Agent'),
              onPressed: () => onNavigate(MondayPage.agent),
            ),
            ActionChip(
              avatar: const Icon(Icons.mic_none, size: 16),
              label: const Text('Dictation'),
              onPressed: () => onNavigate(MondayPage.dictation),
            ),
            ActionChip(
              avatar: const Icon(Icons.add_task, size: 16),
              label: const Text('Tasks'),
              onPressed: () => onNavigate(MondayPage.tasks),
            ),
            ActionChip(
              avatar: const Icon(Icons.note_add_outlined, size: 16),
              label: const Text('Notes'),
              onPressed: () => onNavigate(MondayPage.notes),
            ),
            ActionChip(
              avatar: const Icon(Icons.battery_std, size: 16),
              label: const Text('Battery'),
              onPressed: () => onQuickCommand('Check battery'),
            ),
            ActionChip(
              avatar: const Icon(Icons.sync, size: 16),
              label: Text(
                snapshot.sync.outboxCount > 0
                    ? 'Sync (${snapshot.sync.outboxCount})'
                    : 'Sync',
              ),
              onPressed: onSyncNow,
            ),
          ],
        ),
        const SizedBox(height: 18),

        // 2x2 Summary Grid
        const SectionHeader(title: 'Overview'),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                icon: Icons.check_circle_outline,
                label: 'Open Tasks',
                value: '$openTasks',
                caption: '${snapshot.tasks.length} total',
                onTap: () => onNavigate(MondayPage.tasks),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                icon: Icons.note_outlined,
                label: 'Encrypted Notes',
                value: '${snapshot.notes.length}',
                caption: 'AES-256-GCM',
                onTap: () => onNavigate(MondayPage.notes),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: MetricTile(
                icon: Icons.calendar_today_outlined,
                label: 'Events',
                value: '${snapshot.events.length}',
                caption: snapshot.events.isNotEmpty
                    ? snapshot.events.first.title
                    : 'None scheduled',
                onTap: () => onNavigate(MondayPage.calendar),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: MetricTile(
                icon: Icons.payments_outlined,
                label: 'Expenses',
                value: '$currency${totalExpense.toStringAsFixed(0)}',
                caption: '${snapshot.expenses.length} entries',
                onTap: () => onNavigate(MondayPage.expenses),
              ),
            ),
          ],
        ),
        const SizedBox(height: 18),

        // Upcoming Reminders
        if (pendingReminders.isNotEmpty) ...[
          SectionHeader(
            title: 'Reminders',
            trailing: TextButton(
              onPressed: () => onNavigate(MondayPage.calendar),
              child: const Text('See all'),
            ),
          ),
          ...pendingReminders.take(3).map(
                (r) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      dense: true,
                      leading: const Icon(
                        Icons.alarm,
                        size: 20,
                        color: CoralTokens.coralRed,
                      ),
                      title: Text(r.title),
                    ),
                  ),
                ),
              ),
          const SizedBox(height: 10),
        ],

        // Recent Activity
        SectionHeader(
          title: 'Recent Activity',
          trailing: TextButton(
            onPressed: () => onNavigate(MondayPage.history),
            child: const Text('History'),
          ),
        ),
        if (snapshot.history.isEmpty)
          EmptyStateCard(
            icon: Icons.history,
            title: 'No activity yet',
            subtitle: 'Ask MONDAY or run a dictation cleanup to get started.',
            actionLabel: 'Open Agent',
            onAction: () => onNavigate(MondayPage.agent),
          )
        else
          ...snapshot.history.take(4).map(
                (h) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      leading: Icon(
                        h.mode == 'dictation' ? Icons.mic : Icons.auto_awesome,
                        color: CoralTokens.coralRed,
                        size: 20,
                      ),
                      title: Text(
                        h.title,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      subtitle: h.subtitle.isNotEmpty
                          ? Text(
                              h.subtitle,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(color: cs.onSurfaceVariant),
                            )
                          : null,
                      trailing: Text(
                        formatEpochTime(h.updatedAt),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                  ),
                ),
              ),
      ],
    );
  }
}

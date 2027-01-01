import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';
import '../../widgets/monday_orb.dart';

/// Matches desktop `DashboardView` (`PersonalSuiteViews.tsx`), sized cleanly for phones.
class DashboardPage extends StatelessWidget {
  const DashboardPage({
    super.key,
    required this.snapshot,
    required this.onNavigate,
    required this.onRefresh,
    required this.onSyncNow,
    required this.onQuickCommand,
    required this.onToggleTask,
  });

  final AppSnapshot snapshot;
  final void Function(MondayPage page) onNavigate;
  final Future<void> Function() onRefresh;
  final VoidCallback onSyncNow;
  final void Function(String command) onQuickCommand;
  final void Function(TaskItem task) onToggleTask;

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
    final openTasks = snapshot.tasks.where((t) => !t.isDone).toList();
    final completedTasks = snapshot.tasks.length - openTasks.length;
    final pendingReminders =
        snapshot.reminders.where((r) => !r.completed).toList();
    final totalExpense =
        snapshot.expenses.fold<double>(0, (sum, e) => sum + e.amount);
    final currency = snapshot.appPrefs.currencySymbol;

    final byCategory = <String, double>{};
    for (final e in snapshot.expenses) {
      byCategory[e.category] = (byCategory[e.category] ?? 0) + e.amount;
    }
    final sortedCats = byCategory.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    final topAmt = sortedCats.isNotEmpty ? sortedCats.first.value : 1.0;

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          DesktopPageHeading(
            title: 'Dashboard',
            subtitle: 'Your day, spending, schedule, and assistant at a glance.',
            trailing: OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              ),
              onPressed: onRefresh,
              icon: const Icon(Icons.refresh, size: 15),
              label: const Text('Refresh', style: TextStyle(fontSize: 12)),
            ),
          ),

          // Compact Voice Orb & Greeting Card (matches desktop identity)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Row(
                children: [
                  MondayOrb(
                    state: OrbVisualState.standby,
                    size: 56,
                    onTap: () => onNavigate(MondayPage.agent),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _greeting(),
                          style: const TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            letterSpacing: -0.2,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        const SizedBox(height: 5),
                        Wrap(
                          spacing: 6,
                          runSpacing: 4,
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
          const SizedBox(height: 12),

          // Quick action strip sized for phone thumb reach
          SizedBox(
            height: 38,
            child: ListView(
              scrollDirection: Axis.horizontal,
              children: [
                ActionChip(
                  avatar: const Icon(Icons.smart_toy_outlined, size: 15),
                  label: const Text('Ask Agent'),
                  onPressed: () => onNavigate(MondayPage.agent),
                ),
                const SizedBox(width: 8),
                ActionChip(
                  avatar: const Icon(Icons.auto_fix_high_outlined, size: 15),
                  label: const Text('Dictation'),
                  onPressed: () => onNavigate(MondayPage.dictation),
                ),
                const SizedBox(width: 8),
                ActionChip(
                  avatar: const Icon(Icons.add_task, size: 15),
                  label: const Text('Tasks'),
                  onPressed: () => onNavigate(MondayPage.tasks),
                ),
                const SizedBox(width: 8),
                ActionChip(
                  avatar: const Icon(Icons.battery_std, size: 15),
                  label: const Text('Battery'),
                  onPressed: () => onQuickCommand('Check battery'),
                ),
                const SizedBox(width: 8),
                ActionChip(
                  avatar: const Icon(Icons.sync, size: 15),
                  label: Text(
                    snapshot.sync.outboxCount > 0
                        ? 'Sync (${snapshot.sync.outboxCount})'
                        : 'Sync',
                  ),
                  onPressed: onSyncNow,
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // Desktop KPI Cards (2-col + full-width Next on Calendar for phone legibility)
          Row(
            children: [
              Expanded(
                child: MetricTile(
                  icon: Icons.account_balance_wallet_outlined,
                  label: 'Month Spend',
                  value: '$currency${totalExpense.toStringAsFixed(0)}',
                  caption: '${snapshot.expenses.length} entries tracked',
                  accentIcon: true,
                  onTap: () => onNavigate(MondayPage.expenses),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: MetricTile(
                  icon: Icons.check_box_outlined,
                  label: 'Open To-Do',
                  value: '${openTasks.length + pendingReminders.length}',
                  caption: '${openTasks.length} tasks · $completedTasks done',
                  onTap: () => onNavigate(MondayPage.tasks),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Card(
            clipBehavior: Clip.antiAlias,
            child: InkWell(
              onTap: () => onNavigate(MondayPage.calendar),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          'NEXT ON CALENDAR',
                          style: TextStyle(
                            fontSize: 10.5,
                            fontWeight: FontWeight.w600,
                            letterSpacing: 0.6,
                            color: context.textMutedColor,
                          ),
                        ),
                        const Spacer(),
                        Icon(
                          Icons.calendar_today_outlined,
                          size: 14,
                          color: snapshot.events.isNotEmpty
                              ? context.successColor
                              : context.textMutedColor,
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      snapshot.events.isNotEmpty
                          ? snapshot.events.first.title
                          : 'No upcoming events',
                      style: const TextStyle(
                        fontSize: 15.5,
                        fontWeight: FontWeight.w600,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 3),
                    Text(
                      snapshot.events.isNotEmpty
                          ? '${snapshot.events.first.startAtIso} • ${snapshot.events.first.source}'
                          : 'Tap to add an event • Local Calendar',
                      style: context.monoStyle(
                        fontSize: 11.5,
                        color: context.textMutedColor,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),

          // Desktop "Upcoming Schedule & To-Do" Bento Card
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Expanded(
                        child: Text(
                          'Upcoming Schedule & To-Do',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      OutlinedButton(
                        style: OutlinedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 6,
                          ),
                        ),
                        onPressed: () => onNavigate(MondayPage.calendar),
                        child: const Text(
                          'Calendar',
                          style: TextStyle(fontSize: 11.5),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (snapshot.events.isEmpty && openTasks.isEmpty)
                    Text(
                      'Nothing scheduled or open right now.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: context.textMutedColor,
                      ),
                    )
                  else ...[
                    ...snapshot.events.take(3).map(
                          (ev) => Padding(
                            padding: const EdgeInsets.only(bottom: 7),
                            child: SubTile(
                              child: Row(
                                children: [
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          ev.title,
                                          style: const TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w500,
                                          ),
                                        ),
                                        Text(
                                          ev.startAtIso,
                                          style: context.monoStyle(
                                            fontSize: 11,
                                            color: context.textMutedColor,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                  StatusPill(
                                    label: ev.source,
                                    ok: ev.source == 'synced',
                                    neutral: ev.source != 'synced',
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                    ...openTasks.take(3).map(
                          (t) => Padding(
                            padding: const EdgeInsets.only(bottom: 7),
                            child: SubTile(
                              onTap: () => onToggleTask(t),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 8,
                                vertical: 6,
                              ),
                              child: Row(
                                children: [
                                  Checkbox(
                                    visualDensity: VisualDensity.compact,
                                    value: t.isDone,
                                    onChanged: (_) => onToggleTask(t),
                                  ),
                                  Expanded(
                                    child: Text(
                                      t.title,
                                      style: const TextStyle(fontSize: 13),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  StatusPill(
                                    label: t.priority,
                                    ok: false,
                                    neutral: t.priority != 'high',
                                    warn: t.priority == 'high',
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),

          // Desktop "Spending Breakdown" Bento Card (1st bar Coral, rest primary ink)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Expanded(
                        child: Text(
                          'Spending Breakdown',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      OutlinedButton(
                        style: OutlinedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 6,
                          ),
                        ),
                        onPressed: () => onNavigate(MondayPage.expenses),
                        child: const Text(
                          'Open Expenses',
                          style: TextStyle(fontSize: 11.5),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (sortedCats.isEmpty)
                    Text(
                      'No expenses recorded yet. Add entries in Expenses to track spending by category.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: context.textMutedColor,
                      ),
                    )
                  else
                    ...sortedCats.asMap().entries.map((entry) {
                      final idx = entry.key;
                      final cat = entry.value;
                      final ratio =
                          (cat.value / (topAmt <= 0 ? 1 : topAmt)).clamp(0.06, 1.0);
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Column(
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  cat.key,
                                  style: const TextStyle(fontSize: 12.5),
                                ),
                                Text(
                                  '$currency${cat.value.toStringAsFixed(0)}',
                                  style: context.monoStyle(
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 5),
                            ClipRRect(
                              borderRadius: BorderRadius.circular(99),
                              child: LinearProgressIndicator(
                                value: ratio,
                                minHeight: 5,
                                color: idx == 0
                                    ? context.accentColor
                                    : cs.onSurface,
                                backgroundColor: context.trackMutedColor,
                              ),
                            ),
                          ],
                        ),
                      );
                    }),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

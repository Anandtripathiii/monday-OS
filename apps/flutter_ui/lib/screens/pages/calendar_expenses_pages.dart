import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';

class CalendarPage extends StatefulWidget {
  const CalendarPage({
    super.key,
    required this.events,
    required this.reminders,
    required this.onSaveEvent,
    required this.onDeleteEvent,
    required this.onSaveReminder,
    required this.onToggleReminder,
    required this.onDeleteReminder,
  });

  final List<CalendarEventItem> events;
  final List<ReminderItem> reminders;
  final void Function({
    String? id,
    required String title,
    required String startAtIso,
  }) onSaveEvent;
  final void Function(CalendarEventItem event) onDeleteEvent;
  final void Function({String? id, required String title}) onSaveReminder;
  final void Function(ReminderItem reminder) onToggleReminder;
  final void Function(ReminderItem reminder) onDeleteReminder;

  @override
  State<CalendarPage> createState() => _CalendarPageState();
}

class _CalendarPageState extends State<CalendarPage> {
  int _selectedDayOffset = 0;

  String _dayLabel(int offset) {
    final dt = DateTime.now().add(Duration(days: offset));
    const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    return '${names[dt.weekday - 1]} ${dt.day}';
  }

  String _isoDate(int offset) {
    final dt = DateTime.now().add(Duration(days: offset));
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
  }

  void _openEventEditor({CalendarEventItem? existing}) {
    final titleCtrl = TextEditingController(text: existing?.title ?? '');
    final whenCtrl = TextEditingController(
      text: existing?.startAtIso ?? _isoDate(_selectedDayOffset),
    );
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          0,
          16,
          MediaQuery.of(ctx).viewInsets.bottom + 20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              existing == null ? 'New Event' : 'Edit Event',
              style: Theme.of(ctx).textTheme.titleLarge,
            ),
            const SizedBox(height: 12),
            TextField(
              controller: titleCtrl,
              autofocus: true,
              decoration: const InputDecoration(labelText: 'Event title'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: whenCtrl,
              decoration: const InputDecoration(
                labelText: 'Date / Time',
                hintText: '2026-12-30 15:00',
              ),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: () {
                  final t = titleCtrl.text.trim();
                  if (t.isEmpty) return;
                  widget.onSaveEvent(
                    id: existing?.id,
                    title: t,
                    startAtIso: whenCtrl.text.trim().isEmpty
                        ? 'Today'
                        : whenCtrl.text.trim(),
                  );
                  Navigator.of(ctx).pop();
                },
                child: Text(existing == null ? 'Add Event' : 'Save Event'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _openReminderEditor() {
    final titleCtrl = TextEditingController();
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          0,
          16,
          MediaQuery.of(ctx).viewInsets.bottom + 20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('New Reminder', style: Theme.of(ctx).textTheme.titleLarge),
            const SizedBox(height: 12),
            TextField(
              controller: titleCtrl,
              autofocus: true,
              decoration: const InputDecoration(labelText: 'Remind me to...'),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: () {
                  final t = titleCtrl.text.trim();
                  if (t.isEmpty) return;
                  widget.onSaveReminder(title: t);
                  Navigator.of(ctx).pop();
                },
                child: const Text('Save Reminder'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: cs.primary,
        foregroundColor: cs.onPrimary,
        elevation: 0,
        onPressed: () => _openEventEditor(),
        icon: const Icon(Icons.add),
        label: const Text('Event'),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
        children: [
          const DesktopPageHeading(
            title: 'Calendar',
            subtitle: 'Local agenda, reminders, and synced schedule.',
          ),
          // 7-day strip
          SizedBox(
            height: 46,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: 7,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (ctx, i) => ChoiceChip(
                label: Text(i == 0 ? 'Today' : _dayLabel(i)),
                selected: _selectedDayOffset == i,
                onSelected: (_) => setState(() => _selectedDayOffset = i),
              ),
            ),
          ),
          const SizedBox(height: 16),

          SectionHeader(
            title: 'Agenda (${widget.events.length})',
            trailing: TextButton.icon(
              onPressed: () => _openReminderEditor(),
              icon: const Icon(Icons.alarm_add, size: 18),
              label: const Text('Reminder'),
            ),
          ),
          if (widget.events.isEmpty)
            EmptyStateCard(
              icon: Icons.event_outlined,
              title: 'No events scheduled',
              subtitle: 'Add a local event now or connect Google Calendar.',
              actionLabel: 'Add Event',
              onAction: () => _openEventEditor(),
            )
          else
            ...widget.events.map(
              (e) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  child: ListTile(
                    leading: const Icon(
                      Icons.event,
                      color: CoralTokens.coralRed,
                    ),
                    title: Text(e.title),
                    subtitle: Text('${e.startAtIso} · ${e.source}'),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          tooltip: 'Edit event',
                          icon: const Icon(Icons.edit_outlined, size: 19),
                          onPressed: () => _openEventEditor(existing: e),
                        ),
                        IconButton(
                          tooltip: 'Delete event',
                          icon: const Icon(Icons.delete_outline, size: 19),
                          onPressed: () async {
                            final ok = await showConfirmDeleteDialog(
                              context,
                              title: 'Delete event?',
                              message: 'Remove "${e.title}"?',
                            );
                            if (ok) widget.onDeleteEvent(e);
                          },
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),

          const SizedBox(height: 16),
          SectionHeader(title: 'Reminders (${widget.reminders.length})'),
          if (widget.reminders.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(14),
                child: Text('No reminders yet.'),
              ),
            )
          else
            ...widget.reminders.map(
              (r) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  child: ListTile(
                    leading: Checkbox(
                      value: r.completed,
                      onChanged: (_) => widget.onToggleReminder(r),
                    ),
                    title: Text(
                      r.title,
                      style: TextStyle(
                        decoration:
                            r.completed ? TextDecoration.lineThrough : null,
                      ),
                    ),
                    trailing: IconButton(
                      tooltip: 'Delete reminder',
                      icon: const Icon(Icons.delete_outline, size: 19),
                      onPressed: () => widget.onDeleteReminder(r),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class ExpensesPage extends StatefulWidget {
  const ExpensesPage({
    super.key,
    required this.expenses,
    required this.currencySymbol,
    required this.onSave,
    required this.onDelete,
  });

  final List<ExpenseItem> expenses;
  final String currencySymbol;
  final void Function({
    String? id,
    required String title,
    required double amount,
    required String category,
    required String spentAtIso,
  }) onSave;
  final void Function(ExpenseItem expense) onDelete;

  @override
  State<ExpensesPage> createState() => _ExpensesPageState();
}

class _ExpensesPageState extends State<ExpensesPage> {
  String _selectedCategory = 'All';

  static const _categories = [
    'All',
    'Food',
    'Travel',
    'Bills',
    'Shopping',
    'Tech',
    'General',
  ];

  void _openEditor({ExpenseItem? existing}) {
    final titleCtrl = TextEditingController(text: existing?.title ?? '');
    final amtCtrl = TextEditingController(
      text: existing != null ? existing.amount.toString() : '',
    );
    var cat = existing?.category ?? 'General';

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) => Padding(
          padding: EdgeInsets.fromLTRB(
            16,
            0,
            16,
            MediaQuery.of(ctx).viewInsets.bottom + 20,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                existing == null ? 'Add Expense' : 'Edit Expense',
                style: Theme.of(ctx).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: titleCtrl,
                autofocus: true,
                decoration: const InputDecoration(labelText: 'Item'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: amtCtrl,
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: 'Amount (${widget.currencySymbol})',
                ),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                children: _categories
                    .where((c) => c != 'All')
                    .map(
                      (c) => ChoiceChip(
                        label: Text(c),
                        selected: cat == c,
                        onSelected: (_) => setSheetState(() => cat = c),
                      ),
                    )
                    .toList(),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () {
                    final title = titleCtrl.text.trim();
                    if (title.isEmpty) return;
                    final amt = double.tryParse(amtCtrl.text.trim()) ?? 0.0;
                    widget.onSave(
                      id: existing?.id,
                      title: title,
                      amount: amt,
                      category: cat,
                      spentAtIso: existing?.spentAtIso ?? 'Today',
                    );
                    Navigator.of(ctx).pop();
                  },
                  child: Text(
                    existing == null ? 'Save Expense' : 'Update Expense',
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final total = widget.expenses.fold<double>(0, (s, e) => s + e.amount);
    final byCategory = <String, double>{};
    for (final e in widget.expenses) {
      byCategory[e.category] = (byCategory[e.category] ?? 0) + e.amount;
    }

    final filtered = _selectedCategory == 'All'
        ? widget.expenses
        : widget.expenses
            .where((e) => e.category == _selectedCategory)
            .toList();

    final cs = Theme.of(context).colorScheme;
    final sortedEntries = byCategory.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));

    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: cs.primary,
        foregroundColor: cs.onPrimary,
        elevation: 0,
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add),
        label: const Text('Expense'),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
        children: [
          const DesktopPageHeading(
            title: 'Expenses',
            subtitle: 'Track spending by category with tabular totals & E2E sync.',
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        'TOTAL TRACKED',
                        style: TextStyle(
                          fontSize: 10.5,
                          fontWeight: FontWeight.w600,
                          letterSpacing: 0.6,
                          color: context.textMutedColor,
                        ),
                      ),
                      Text(
                        '${widget.currencySymbol}${total.toStringAsFixed(2)}',
                        style: context.monoStyle(
                          fontSize: 22,
                          fontWeight: FontWeight.w700,
                          color: context.accentColor,
                        ),
                      ),
                    ],
                  ),
                  if (sortedEntries.isNotEmpty && total > 0) ...[
                    const SizedBox(height: 12),
                    ...sortedEntries.asMap().entries.map((mapped) {
                      final idx = mapped.key;
                      final entry = mapped.value;
                      final ratio = (entry.value / total).clamp(0.06, 1.0);
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Column(
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text(
                                  entry.key,
                                  style: const TextStyle(fontSize: 12.5),
                                ),
                                Text(
                                  '${widget.currencySymbol}${entry.value.toStringAsFixed(0)}',
                                  style: context.monoStyle(
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            ClipRRect(
                              borderRadius: BorderRadius.circular(99),
                              child: LinearProgressIndicator(
                                value: ratio,
                                minHeight: 5,
                                color: idx == 0 ? context.accentColor : cs.onSurface,
                                backgroundColor: context.trackMutedColor,
                              ),
                            ),
                          ],
                        ),
                      );
                    }),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            height: 42,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: _categories.length,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (ctx, i) => ChoiceChip(
                label: Text(_categories[i]),
                selected: _selectedCategory == _categories[i],
                onSelected: (_) =>
                    setState(() => _selectedCategory = _categories[i]),
              ),
            ),
          ),
          const SizedBox(height: 12),
          if (filtered.isEmpty)
            EmptyStateCard(
              icon: Icons.payments_outlined,
              title: 'No expenses yet',
              subtitle: 'Track expenses locally with automatic E2E sync.',
              actionLabel: 'Add Expense',
              onAction: () => _openEditor(),
            )
          else
            ...filtered.map(
              (ex) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  child: ListTile(
                    title: Text(ex.title),
                    subtitle: Text('${ex.category} · ${ex.spentAtIso}'),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          '${widget.currencySymbol}${ex.amount.toStringAsFixed(2)}',
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                        IconButton(
                          tooltip: 'Delete expense',
                          icon: const Icon(Icons.delete_outline, size: 18),
                          onPressed: () async {
                            final ok = await showConfirmDeleteDialog(
                              context,
                              title: 'Delete expense?',
                              message: 'Remove "${ex.title}"?',
                            );
                            if (ok) widget.onDelete(ex);
                          },
                        ),
                      ],
                    ),
                    onTap: () => _openEditor(existing: ex),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../utils/dictation_pipeline.dart';
import '../../widgets/monday_orb.dart';

class DashboardPage extends StatelessWidget {
  const DashboardPage({
    super.key,
    required this.snapshot,
    required this.onNavigate,
  });

  final AppSnapshot snapshot;
  final void Function(MondayPage page) onNavigate;

  @override
  Widget build(BuildContext context) {
    final openTasks = snapshot.tasks.where((t) => !t.isDone).length;
    final totalExpense =
        snapshot.expenses.fold<double>(0, (sum, e) => sum + e.amount);

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        _StatCard(
          icon: Icons.check_circle_outline,
          title: 'Tasks',
          subtitle: '$openTasks open',
          onTap: () => onNavigate(MondayPage.tasks),
        ),
        const SizedBox(height: 12),
        _StatCard(
          icon: Icons.calendar_today_outlined,
          title: 'Calendar',
          subtitle: snapshot.events.isNotEmpty
              ? snapshot.events.first.title
              : 'No upcoming events',
          onTap: () => onNavigate(MondayPage.calendar),
        ),
        const SizedBox(height: 12),
        _StatCard(
          icon: Icons.note_outlined,
          title: 'Notes (E2E Encrypted)',
          subtitle: '${snapshot.notes.length} notes saved locally',
          onTap: () => onNavigate(MondayPage.notes),
        ),
        const SizedBox(height: 12),
        _StatCard(
          icon: Icons.payments_outlined,
          title: 'Expenses',
          subtitle: 'Total: ${totalExpense.toStringAsFixed(2)}',
          onTap: () => onNavigate(MondayPage.expenses),
        ),
        const SizedBox(height: 12),
        _StatCard(
          icon: Icons.sync,
          title: 'Sync & Devices',
          subtitle: snapshot.sync.hasError
              ? 'Attention: ${snapshot.sync.lastError}'
              : 'Outbox: ${snapshot.sync.outboxCount} pending',
          onTap: () => onNavigate(MondayPage.devices),
        ),
      ],
    );
  }
}

class _StatCard extends StatelessWidget {
  const _StatCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        leading: Icon(icon, color: CoralTokens.coralRed),
        title: Text(title, style: Theme.of(context).textTheme.titleMedium),
        subtitle: Text(
          subtitle,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        trailing: const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    );
  }
}

class AgentPage extends StatefulWidget {
  const AgentPage({
    super.key,
    required this.initialCommand,
    required this.lastReply,
    required this.pendingConfirm,
    required this.onSend,
    required this.onConfirm,
    required this.onCancel,
    required this.onStartOverlay,
  });

  final String initialCommand;
  final String lastReply;
  final String? pendingConfirm;
  final void Function(String command) onSend;
  final VoidCallback onConfirm;
  final VoidCallback onCancel;
  final VoidCallback onStartOverlay;

  @override
  State<AgentPage> createState() => _AgentPageState();
}

class _AgentPageState extends State<AgentPage> {
  late final TextEditingController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = TextEditingController(text: widget.initialCommand);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  void _submit() {
    final txt = _ctrl.text.trim();
    if (txt.isEmpty) return;
    _ctrl.clear();
    widget.onSend(txt);
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const SizedBox(height: 12),
        Center(
          child: MondayOrb(
            state: widget.pendingConfirm != null
                ? OrbVisualState.listening
                : OrbVisualState.standby,
            size: 120,
          ),
        ),
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              widget.lastReply,
              style: Theme.of(context).textTheme.bodyMedium,
              textAlign: TextAlign.center,
            ),
          ),
        ),
        if (widget.pendingConfirm != null) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Confirm action: ${widget.pendingConfirm}'),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      FilledButton(
                        onPressed: widget.onConfirm,
                        child: const Text('Confirm'),
                      ),
                      const SizedBox(width: 8),
                      OutlinedButton(
                        onPressed: widget.onCancel,
                        child: const Text('Cancel'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _ctrl,
                onSubmitted: (_) => _submit(),
                decoration: const InputDecoration(
                  hintText: 'Ask MONDAY or control phone/PC...',
                ),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(onPressed: _submit, child: const Text('Send')),
          ],
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: widget.onStartOverlay,
          icon: const Icon(Icons.layers_outlined, size: 18),
          label: const Text('Enable Camera Dynamic Island & Bubble'),
        ),
      ],
    );
  }
}

class NotesPage extends StatefulWidget {
  const NotesPage({super.key, required this.notes, required this.onAdd});

  final List<NoteItem> notes;
  final void Function(String title, String content) onAdd;

  @override
  State<NotesPage> createState() => _NotesPageState();
}

class _NotesPageState extends State<NotesPage> {
  final _titleCtrl = TextEditingController();
  final _bodyCtrl = TextEditingController();

  @override
  void dispose() {
    _titleCtrl.dispose();
    _bodyCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          controller: _titleCtrl,
          decoration: const InputDecoration(labelText: 'Title'),
        ),
        const SizedBox(height: 8),
        TextField(
          controller: _bodyCtrl,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'Note'),
        ),
        const SizedBox(height: 10),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton.icon(
            onPressed: () {
              if (_titleCtrl.text.trim().isEmpty &&
                  _bodyCtrl.text.trim().isEmpty) {
                return;
              }
              widget.onAdd(
                _titleCtrl.text.trim().isEmpty
                    ? 'Note'
                    : _titleCtrl.text.trim(),
                _bodyCtrl.text.trim(),
              );
              _titleCtrl.clear();
              _bodyCtrl.clear();
            },
            icon: const Icon(Icons.lock_outline, size: 18),
            label: const Text('Save Encrypted Note'),
          ),
        ),
        const SizedBox(height: 16),
        ...widget.notes.map(
          (n) => Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                title: Text(n.title),
                subtitle: Text(n.content),
                trailing: Text(
                  'v${n.version}',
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

class TasksPage extends StatefulWidget {
  const TasksPage({
    super.key,
    required this.tasks,
    required this.onAdd,
    required this.onToggle,
    required this.onDelete,
  });

  final List<TaskItem> tasks;
  final void Function(String title) onAdd;
  final void Function(TaskItem task) onToggle;
  final void Function(TaskItem task) onDelete;

  @override
  State<TasksPage> createState() => _TasksPageState();
}

class _TasksPageState extends State<TasksPage> {
  final _ctrl = TextEditingController();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _ctrl,
                decoration: const InputDecoration(labelText: 'New task'),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(
              onPressed: () {
                final t = _ctrl.text.trim();
                if (t.isEmpty) return;
                widget.onAdd(t);
                _ctrl.clear();
              },
              child: const Text('Add'),
            ),
          ],
        ),
        const SizedBox(height: 12),
        ...widget.tasks.map(
          (t) => Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                leading: Checkbox(
                  value: t.isDone,
                  onChanged: (_) => widget.onToggle(t),
                ),
                title: Text(
                  t.title,
                  style: TextStyle(
                    decoration: t.isDone ? TextDecoration.lineThrough : null,
                  ),
                ),
                trailing: IconButton(
                  icon: const Icon(Icons.delete_outline, size: 20),
                  onPressed: () => widget.onDelete(t),
                ),
                onTap: () => widget.onToggle(t),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class CalendarPage extends StatefulWidget {
  const CalendarPage({
    super.key,
    required this.events,
    required this.onAdd,
  });

  final List<CalendarEventItem> events;
  final void Function(String title, String startAt) onAdd;

  @override
  State<CalendarPage> createState() => _CalendarPageState();
}

class _CalendarPageState extends State<CalendarPage> {
  final _ctrl = TextEditingController();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _ctrl,
                decoration: const InputDecoration(labelText: 'Event title'),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(
              onPressed: () {
                final t = _ctrl.text.trim();
                if (t.isEmpty) return;
                widget.onAdd(t, 'Today');
                _ctrl.clear();
              },
              child: const Text('Add'),
            ),
          ],
        ),
        const SizedBox(height: 12),
        ...widget.events.map(
          (e) => Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                leading: const Icon(Icons.event, color: CoralTokens.coralRed),
                title: Text(e.title),
                subtitle: Text('${e.startAtIso} · ${e.source}'),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class ExpensesPage extends StatefulWidget {
  const ExpensesPage({
    super.key,
    required this.expenses,
    required this.onAdd,
  });

  final List<ExpenseItem> expenses;
  final void Function(String title, double amount) onAdd;

  @override
  State<ExpensesPage> createState() => _ExpensesPageState();
}

class _ExpensesPageState extends State<ExpensesPage> {
  final _titleCtrl = TextEditingController();
  final _amtCtrl = TextEditingController();

  @override
  void dispose() {
    _titleCtrl.dispose();
    _amtCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final total = widget.expenses.fold<double>(0, (s, e) => s + e.amount);
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Total Tracked'),
                Text(
                  total.toStringAsFixed(2),
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(color: CoralTokens.coralRed),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _titleCtrl,
          decoration: const InputDecoration(labelText: 'Item'),
        ),
        const SizedBox(height: 8),
        TextField(
          controller: _amtCtrl,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(labelText: 'Amount'),
        ),
        const SizedBox(height: 10),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton(
            onPressed: () {
              final title = _titleCtrl.text.trim();
              if (title.isEmpty) return;
              final amt = double.tryParse(_amtCtrl.text.trim()) ?? 0.0;
              widget.onAdd(title, amt);
              _titleCtrl.clear();
              _amtCtrl.clear();
            },
            child: const Text('Add Expense'),
          ),
        ),
        const SizedBox(height: 12),
        ...widget.expenses.map(
          (ex) => Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                title: Text(ex.title),
                subtitle: Text('${ex.category} · ${ex.spentAtIso}'),
                trailing: Text(
                  ex.amount.toStringAsFixed(2),
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key, required this.items});
  final List<HistoryItem> items;

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final q = _query.trim().toLowerCase();
    final filtered = q.isEmpty
        ? widget.items
        : widget.items
            .where((h) =>
                h.title.toLowerCase().contains(q) ||
                h.subtitle.toLowerCase().contains(q))
            .toList();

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
        const SizedBox(height: 12),
        if (filtered.isEmpty)
          const Card(
            child: Padding(
              padding: EdgeInsets.all(16),
              child: Text('No history entries yet.'),
            ),
          )
        else
          ...filtered.map(
            (h) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Card(
                child: ListTile(
                  title: Text(h.title),
                  subtitle: h.subtitle.isNotEmpty ? Text(h.subtitle) : null,
                  trailing: Text(
                    h.mode,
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

class DictationPage extends StatefulWidget {
  const DictationPage({super.key});

  @override
  State<DictationPage> createState() => _DictationPageState();
}

class _DictationPageState extends State<DictationPage> {
  final _ctrl = TextEditingController(
    text: 'umm Tuesday, sorry, Friday send my link pls',
  );
  String _level = 'light';
  String _appCategory = 'chat';

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final result = DictationPipeline.process(
      _ctrl.text,
      level: _level,
      appCategory: _appCategory,
    );
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          '3-Step Dictation Cleanup (Shared PC + Android Spec)',
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          children: [
            ChoiceChip(
              label: const Text('Light'),
              selected: _level == 'light',
              onSelected: (_) => setState(() => _level = 'light'),
            ),
            ChoiceChip(
              label: const Text('None'),
              selected: _level == 'none',
              onSelected: (_) => setState(() => _level = 'none'),
            ),
            ChoiceChip(
              label: const Text('Chat'),
              selected: _appCategory == 'chat',
              onSelected: (_) => setState(() => _appCategory = 'chat'),
            ),
            ChoiceChip(
              label: const Text('Code'),
              selected: _appCategory == 'code',
              onSelected: (_) => setState(() => _appCategory = 'code'),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _ctrl,
          maxLines: 3,
          onChanged: (_) => setState(() {}),
          decoration: const InputDecoration(labelText: 'Sample raw dictation'),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Cleaned: ${result.cleaned}'),
                const SizedBox(height: 8),
                Text(
                  'Final: ${result.formatted}',
                  style: const TextStyle(
                    color: CoralTokens.coralRed,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class SimpleRowsPage extends StatelessWidget {
  const SimpleRowsPage({super.key, required this.rows});
  final List<String> rows;

  @override
  Widget build(BuildContext context) {
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: rows.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Text(rows[i]),
        ),
      ),
    );
  }
}

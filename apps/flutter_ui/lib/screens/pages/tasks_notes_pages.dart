import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../widgets/coral_components.dart';

class TasksPage extends StatefulWidget {
  const TasksPage({
    super.key,
    required this.tasks,
    required this.onSave,
    required this.onToggle,
    required this.onDelete,
  });

  final List<TaskItem> tasks;
  final void Function({
    String? id,
    required String title,
    required String status,
    required String priority,
    required String dueAt,
  }) onSave;
  final void Function(TaskItem task) onToggle;
  final void Function(TaskItem task) onDelete;

  @override
  State<TasksPage> createState() => _TasksPageState();
}

class _TasksPageState extends State<TasksPage> {
  String _query = '';
  String _filter = 'all'; // all | open | done | high

  void _openEditor({TaskItem? existing}) {
    final titleCtrl = TextEditingController(text: existing?.title ?? '');
    final dueCtrl = TextEditingController(text: existing?.dueAt ?? '');
    var priority = existing?.priority ?? 'medium';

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
                existing == null ? 'New Task' : 'Edit Task',
                style: Theme.of(ctx).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: titleCtrl,
                autofocus: true,
                decoration: const InputDecoration(labelText: 'Task title'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: dueCtrl,
                decoration: const InputDecoration(
                  labelText: 'Due (optional)',
                  hintText: 'Today, Tomorrow, Friday 5 PM...',
                ),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                children: ['high', 'medium', 'low']
                    .map(
                      (p) => ChoiceChip(
                        label: Text(p[0].toUpperCase() + p.substring(1)),
                        selected: priority == p,
                        onSelected: (_) => setSheetState(() => priority = p),
                      ),
                    )
                    .toList(),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () {
                    final t = titleCtrl.text.trim();
                    if (t.isEmpty) return;
                    widget.onSave(
                      id: existing?.id,
                      title: t,
                      status: existing?.status ?? 'todo',
                      priority: priority,
                      dueAt: dueCtrl.text.trim(),
                    );
                    Navigator.of(ctx).pop();
                  },
                  child: Text(existing == null ? 'Add Task' : 'Save Changes'),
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
    final q = _query.trim().toLowerCase();
    final filtered = widget.tasks.where((t) {
      if (_filter == 'open' && t.isDone) return false;
      if (_filter == 'done' && !t.isDone) return false;
      if (_filter == 'high' && t.priority != 'high') return false;
      if (q.isNotEmpty && !t.title.toLowerCase().contains(q)) return false;
      return true;
    }).toList();

    final openCount = widget.tasks.where((t) => !t.isDone).length;

    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: cs.primary,
        foregroundColor: cs.onPrimary,
        elevation: 0,
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add),
        label: const Text('New Task'),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
        children: [
          const DesktopPageHeading(
            title: 'Tasks',
            subtitle: 'Manage priorities and due dates with E2E sync.',
          ),
          TextField(
            onChanged: (v) => setState(() => _query = v),
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search tasks...',
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              for (final f in [
                ('all', 'All (${widget.tasks.length})'),
                ('open', 'Open ($openCount)'),
                ('done', 'Done (${widget.tasks.length - openCount})'),
                ('high', 'High Priority'),
              ])
                ChoiceChip(
                  label: Text(f.$2),
                  selected: _filter == f.$1,
                  onSelected: (_) => setState(() => _filter = f.$1),
                ),
            ],
          ),
          const SizedBox(height: 12),
          if (filtered.isEmpty)
            EmptyStateCard(
              icon: Icons.check_circle_outline,
              title: 'No matching tasks',
              subtitle: 'Add a task to queue it locally and for E2E sync.',
              actionLabel: 'Add Task',
              onAction: () => _openEditor(),
            )
          else
            ...filtered.map(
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
                        decoration:
                            t.isDone ? TextDecoration.lineThrough : null,
                      ),
                    ),
                    subtitle: Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        StatusPill(
                          label: t.priority.toUpperCase(),
                          ok: t.priority == 'low',
                          warn: t.priority == 'medium',
                        ),
                        if (t.dueAt.isNotEmpty)
                          Text(
                            t.dueAt,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                      ],
                    ),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          tooltip: 'Edit task',
                          icon: const Icon(Icons.edit_outlined, size: 19),
                          onPressed: () => _openEditor(existing: t),
                        ),
                        IconButton(
                          tooltip: 'Delete task',
                          icon: const Icon(Icons.delete_outline, size: 19),
                          onPressed: () async {
                            final ok = await showConfirmDeleteDialog(
                              context,
                              title: 'Delete task?',
                              message: 'Remove "${t.title}"?',
                            );
                            if (ok) widget.onDelete(t);
                          },
                        ),
                      ],
                    ),
                    onTap: () => widget.onToggle(t),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class NotesPage extends StatefulWidget {
  const NotesPage({
    super.key,
    required this.notes,
    required this.onSave,
    required this.onDelete,
  });

  final List<NoteItem> notes;
  final void Function({
    String? id,
    required String title,
    required String content,
  }) onSave;
  final void Function(NoteItem note) onDelete;

  @override
  State<NotesPage> createState() => _NotesPageState();
}

class _NotesPageState extends State<NotesPage> {
  String _query = '';

  void _openEditor({NoteItem? existing}) {
    final titleCtrl = TextEditingController(text: existing?.title ?? '');
    final bodyCtrl = TextEditingController(text: existing?.content ?? '');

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
            Row(
              children: [
                Text(
                  existing == null ? 'New Encrypted Note' : 'Edit Note',
                  style: Theme.of(ctx).textTheme.titleLarge,
                ),
                const Spacer(),
                const StatusPill(label: 'E2E', ok: true),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              controller: titleCtrl,
              decoration: const InputDecoration(labelText: 'Title'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: bodyCtrl,
              maxLines: 5,
              decoration: const InputDecoration(labelText: 'Content'),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: () {
                  if (titleCtrl.text.trim().isEmpty &&
                      bodyCtrl.text.trim().isEmpty) {
                    return;
                  }
                  widget.onSave(
                    id: existing?.id,
                    title: titleCtrl.text.trim().isEmpty
                        ? 'Note'
                        : titleCtrl.text.trim(),
                    content: bodyCtrl.text.trim(),
                  );
                  Navigator.of(ctx).pop();
                },
                icon: const Icon(Icons.lock_outline, size: 18),
                label: const Text('Save Encrypted Note'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final q = _query.trim().toLowerCase();
    final filtered = q.isEmpty
        ? widget.notes
        : widget.notes
            .where(
              (n) =>
                  n.title.toLowerCase().contains(q) ||
                  n.content.toLowerCase().contains(q),
            )
            .toList();

    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: cs.primary,
        foregroundColor: cs.onPrimary,
        elevation: 0,
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add),
        label: const Text('New Note'),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
        children: [
          const DesktopPageHeading(
            title: 'Notes & Files',
            subtitle: 'Encrypted on-device with AES-256-GCM before syncing.',
          ),
          TextField(
            onChanged: (v) => setState(() => _query = v),
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search encrypted notes...',
            ),
          ),
          const SizedBox(height: 12),
          if (filtered.isEmpty)
            EmptyStateCard(
              icon: Icons.note_outlined,
              title: 'No notes yet',
              subtitle:
                  'Notes are encrypted on-device with AES-256-GCM before syncing.',
              actionLabel: 'Create Note',
              onAction: () => _openEditor(),
            )
          else
            ...filtered.map(
              (n) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Card(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () => _openEditor(existing: n),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  n.title,
                                  style: Theme.of(context)
                                      .textTheme
                                      .titleMedium
                                      ?.copyWith(fontWeight: FontWeight.w600),
                                ),
                              ),
                              StatusPill(
                                label: 'v${n.version}',
                                ok: true,
                                neutral: true,
                              ),
                            ],
                          ),
                          if (n.content.isNotEmpty) ...[
                            const SizedBox(height: 6),
                            Text(
                              n.content,
                              maxLines: 4,
                              overflow: TextOverflow.ellipsis,
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          ],
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Text(
                                formatEpochTime(n.updatedAt),
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                              const Spacer(),
                              IconButton(
                                tooltip: 'Copy note',
                                icon: const Icon(Icons.copy, size: 18),
                                onPressed: () {
                                  Clipboard.setData(
                                    ClipboardData(
                                      text: '${n.title}\n\n${n.content}',
                                    ),
                                  );
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    const SnackBar(
                                      content: Text('Copied note.'),
                                    ),
                                  );
                                },
                              ),
                              IconButton(
                                tooltip: 'Delete note',
                                icon:
                                    const Icon(Icons.delete_outline, size: 18),
                                onPressed: () async {
                                  final ok = await showConfirmDeleteDialog(
                                    context,
                                    title: 'Delete note?',
                                    message: 'Remove "${n.title}"?',
                                  );
                                  if (ok) widget.onDelete(n);
                                },
                              ),
                            ],
                          ),
                        ],
                      ),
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

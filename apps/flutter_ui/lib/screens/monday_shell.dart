import 'package:material_ui/material_ui.dart';

import '../models/monday_models.dart';
import '../services/monday_bridge.dart';
import '../theme/coral_tokens.dart';
import 'pages/core_pages.dart';
import 'pages/sync_developer_diagnostics.dart';

class MondayShell extends StatefulWidget {
  const MondayShell({super.key, required this.bridge});
  final MondayBridge bridge;

  @override
  State<MondayShell> createState() => _MondayShellState();
}

class _MondayShellState extends State<MondayShell> with WidgetsBindingObserver {
  MondayPage _currentPage = MondayPage.agent;
  AppSnapshot _snapshot = const AppSnapshot();
  DiagnosticsSnapshot _diagnostics = const DiagnosticsSnapshot();
  String _lastReply =
      'Ready. Ask MONDAY or add tasks, notes, calendar events, and expenses.';
  String? _pendingConfirm;
  bool _isSyncing = false;
  bool _loaded = false;
  bool _showCrashGate = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refreshAll();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _refreshAll();
    }
  }

  Future<void> _refreshAll() async {
    try {
      final snap = await widget.bridge.getSnapshot();
      final diag = await widget.bridge.getDiagnostics();
      if (!mounted) return;
      setState(() {
        _snapshot = snap;
        _diagnostics = diag;
        _loaded = true;
        if (snap.hasPendingCrash && !_showCrashGate) {
          _showCrashGate = true;
        }
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loaded = true;
        _lastReply = 'Bridge unavailable: $e';
      });
    }
  }

  Future<void> _syncNow({bool forceRetry = false}) async {
    if (_isSyncing) return;
    setState(() => _isSyncing = true);
    try {
      final res = await widget.bridge.syncNow(forceRetry: forceRetry);
      await _refreshAll();
      if (!mounted) return;
      final msg = res.error != null
          ? 'Sync issue: ${res.error}'
          : 'Synced: pushed ${res.pushed}, pulled ${res.pulled} (pending: ${res.outboxCount}).';
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(msg),
          backgroundColor:
              res.error != null ? CoralTokens.danger : CoralTokens.surfaceDark,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Sync failed: $e')),
      );
    } finally {
      if (mounted) setState(() => _isSyncing = false);
    }
  }

  void _openMoreSheet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: Theme.of(context).colorScheme.surface,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
              child: Text(
                'All Pages',
                style: Theme.of(ctx).textTheme.titleMedium,
              ),
            ),
            ...MondayPage.values.map(
              (page) => ListTile(
                dense: true,
                selected: _currentPage == page,
                selectedTileColor: CoralTokens.coralSoft,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
                leading: Icon(_iconForPage(page), size: 20),
                title: Text(page.title),
                onTap: () {
                  Navigator.of(ctx).pop();
                  setState(() => _currentPage = page);
                  if (page == MondayPage.diagnostics ||
                      page == MondayPage.settings ||
                      page == MondayPage.devices) {
                    _refreshAll();
                  }
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  IconData _iconForPage(MondayPage page) => switch (page) {
        MondayPage.dashboard => Icons.dashboard_outlined,
        MondayPage.insights => Icons.insights_outlined,
        MondayPage.history => Icons.history,
        MondayPage.dictation => Icons.mic_none_outlined,
        MondayPage.agent => Icons.auto_awesome,
        MondayPage.apps => Icons.apps,
        MondayPage.calendar => Icons.calendar_today_outlined,
        MondayPage.tasks => Icons.check_circle_outline,
        MondayPage.expenses => Icons.payments_outlined,
        MondayPage.notifications => Icons.notifications_outlined,
        MondayPage.notes => Icons.note_outlined,
        MondayPage.devices => Icons.sync,
        MondayPage.settings => Icons.settings_outlined,
        MondayPage.diagnostics => Icons.health_and_safety_outlined,
      };

  @override
  Widget build(BuildContext context) {
    if (!_loaded) {
      return const Scaffold(
        body: Center(
          child: CircularProgressIndicator(color: CoralTokens.coralRed),
        ),
      );
    }

    if (_showCrashGate) {
      return Scaffold(
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(
                  Icons.warning_amber_rounded,
                  size: 40,
                  color: CoralTokens.coralRed,
                ),
                const SizedBox(height: 14),
                Text(
                  'MONDAY recovered from an unexpected error',
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: 10),
                Text(
                  'A redacted crash report was saved without your personal text or keys.',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: 20),
                Wrap(
                  spacing: 10,
                  children: [
                    FilledButton(
                      onPressed: () =>
                          widget.bridge.shareLogs(_diagnostics.toSummaryText()),
                      child: const Text('Send Logs'),
                    ),
                    OutlinedButton(
                      onPressed: () async {
                        await widget.bridge.dismissCrash();
                        if (!mounted) return;
                        setState(() => _showCrashGate = false);
                        _refreshAll();
                      },
                      child: const Text('Continue'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      );
    }

    final mainTabs = <MondayPage>[
      MondayPage.dashboard,
      MondayPage.agent,
      MondayPage.history,
      MondayPage.apps,
    ];
    final selectedIdx = mainTabs.indexOf(_currentPage);

    return Scaffold(
      appBar: AppBar(
        title: Text(_currentPage.title),
        actions: [
          if (_snapshot.sync.outboxCount > 0)
            TextButton(
              onPressed: _isSyncing ? null : () => _syncNow(),
              child: Text(
                'Sync (${_snapshot.sync.outboxCount})',
                style: const TextStyle(
                  color: CoralTokens.coralRed,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          IconButton(
            tooltip: 'Refresh',
            onPressed: _refreshAll,
            icon: const Icon(Icons.refresh, size: 20),
          ),
        ],
      ),
      body: _buildBody(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: selectedIdx >= 0 ? selectedIdx : 4,
        onDestinationSelected: (idx) {
          if (idx == 4) {
            _openMoreSheet();
          } else {
            setState(() => _currentPage = mainTabs[idx]);
          }
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.dashboard_outlined),
            selectedIcon: Icon(Icons.dashboard),
            label: 'Dashboard',
          ),
          NavigationDestination(
            icon: Icon(Icons.auto_awesome_outlined),
            selectedIcon: Icon(Icons.auto_awesome),
            label: 'Agent',
          ),
          NavigationDestination(
            icon: Icon(Icons.history),
            label: 'History',
          ),
          NavigationDestination(
            icon: Icon(Icons.apps),
            label: 'Apps',
          ),
          NavigationDestination(
            icon: Icon(Icons.more_horiz),
            label: 'More',
          ),
        ],
      ),
    );
  }

  Widget _buildBody() {
    switch (_currentPage) {
      case MondayPage.dashboard:
        return DashboardPage(
          snapshot: _snapshot,
          onNavigate: (page) => setState(() => _currentPage = page),
        );
      case MondayPage.agent:
        return AgentPage(
          initialCommand: _snapshot.initialCommand,
          lastReply: _lastReply,
          pendingConfirm: _pendingConfirm,
          onSend: (cmd) async {
            final res = await widget.bridge.sendAgentCommand(cmd);
            if (!mounted) return;
            setState(() {
              _lastReply = res.reply;
              _pendingConfirm = res.pendingConfirm != null ? cmd : null;
            });
            _refreshAll();
          },
          onConfirm: () async {
            final cmd = _pendingConfirm;
            if (cmd == null) return;
            final res = await widget.bridge.confirmAgentCommand(cmd);
            if (!mounted) return;
            setState(() {
              _pendingConfirm = null;
              _lastReply = res;
            });
            _refreshAll();
          },
          onCancel: () => setState(() {
            _pendingConfirm = null;
            _lastReply = 'Cancelled.';
          }),
          onStartOverlay: () async {
            final msg = await widget.bridge.startOverlay();
            if (!mounted) return;
            setState(() => _lastReply = msg);
          },
        );
      case MondayPage.history:
        return HistoryPage(items: _snapshot.history);
      case MondayPage.notes:
        return NotesPage(
          notes: _snapshot.notes,
          onAdd: (title, content) async {
            await widget.bridge.saveNote(title: title, content: content);
            _refreshAll();
          },
        );
      case MondayPage.tasks:
        return TasksPage(
          tasks: _snapshot.tasks,
          onAdd: (title) async {
            await widget.bridge.saveTask(title: title);
            _refreshAll();
          },
          onToggle: (task) async {
            await widget.bridge.saveTask(
              id: task.id,
              title: task.title,
              status: task.isDone ? 'todo' : 'done',
              priority: task.priority,
              dueAt: task.dueAt,
            );
            _refreshAll();
          },
          onDelete: (task) async {
            await widget.bridge.saveTask(
              id: task.id,
              title: task.title,
              status: task.status,
              deleted: true,
            );
            _refreshAll();
          },
        );
      case MondayPage.calendar:
        return CalendarPage(
          events: _snapshot.events,
          onAdd: (title, startAt) async {
            await widget.bridge.saveEvent(title: title, startAtIso: startAt);
            _refreshAll();
          },
        );
      case MondayPage.expenses:
        return ExpensesPage(
          expenses: _snapshot.expenses,
          onAdd: (title, amount) async {
            await widget.bridge.saveExpense(title: title, amount: amount);
            _refreshAll();
          },
        );
      case MondayPage.dictation:
        return const DictationPage();
      case MondayPage.devices:
        return DevicesSyncPage(
          sync: _snapshot.sync,
          devConfig: _snapshot.devConfig,
          isSyncing: _isSyncing,
          onSyncNow: () => _syncNow(),
          onRetryFailed: () => _syncNow(forceRetry: true),
          onClearOutbox: () async {
            await widget.bridge.clearOutbox();
            _refreshAll();
          },
          onOpenDeveloperSettings: () =>
              setState(() => _currentPage = MondayPage.settings),
          onOpenDiagnostics: () {
            setState(() => _currentPage = MondayPage.diagnostics);
            _refreshAll();
          },
        );
      case MondayPage.settings:
        return SettingsDeveloperPage(
          permissions: _snapshot.permissions,
          devConfig: _snapshot.devConfig,
          onRequestPerms: () async {
            await widget.bridge.requestMicAndNotif();
            await _refreshAll();
          },
          onOpenSystemSettings: (target) =>
              widget.bridge.openSystemSettings(target),
          onSaveDevConfig: (url, anon, googleId) async {
            await widget.bridge.saveDeveloperConfig(
              supabaseUrl: url,
              supabaseAnonKey: anon,
              googleWebClientId: googleId,
            );
            await _refreshAll();
          },
          onClearDevConfig: () async {
            await widget.bridge.clearDeveloperConfig();
            await _refreshAll();
          },
          onTestSupabase: (url, anon) => widget.bridge.testSupabase(
            supabaseUrl: url,
            supabaseAnonKey: anon,
          ),
          onTestGoogleSignIn: (googleId) =>
              widget.bridge.testGoogleSignIn(googleId),
        );
      case MondayPage.diagnostics:
        return DiagnosticsPage(
          diagnostics: _diagnostics,
          onRefresh: _refreshAll,
          onRunHealthCheck: () async {
            final cfg = _snapshot.devConfig;
            if (!cfg.isSupabaseConfigured) {
              return 'Supabase is not configured yet. Open Settings > Developer to add your URL and anon key.';
            }
            try {
              final result = await widget.bridge.testSupabase(
                supabaseUrl: cfg.supabaseUrl,
                supabaseAnonKey: cfg.supabaseAnonKey,
              );
              await _refreshAll();
              return result;
            } catch (e) {
              return 'Health check error: $e';
            }
          },
          onShareLogs: (summary) => widget.bridge.shareLogs(summary),
          onClearLogs: () async {
            await widget.bridge.clearLogs();
            await _refreshAll();
          },
          onDismissCrash: () async {
            await widget.bridge.dismissCrash();
            await _refreshAll();
          },
        );
      case MondayPage.insights:
        final openTasks = _snapshot.tasks.where((t) => !t.isDone).length;
        return SimpleRowsPage(rows: [
          'Sessions: ${_snapshot.history.length}',
          'Open tasks: $openTasks',
          'Encrypted notes: ${_snapshot.notes.length}',
          'Expenses tracked: ${_snapshot.expenses.length}',
        ]);
      case MondayPage.apps:
        return const SimpleRowsPage(rows: [
          'Google Calendar',
          'Gmail',
          'Google Drive',
          'Slack',
          'Notion',
          'Linear',
          'Spotify',
          'Claude Code / Codex (via PC)',
        ]);
      case MondayPage.notifications:
        return const SimpleRowsPage(rows: [
          'Notification Listener ready (local privacy-first grouping)',
        ]);
    }
  }
}

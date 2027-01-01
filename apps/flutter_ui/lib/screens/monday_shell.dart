import 'package:material_ui/material_ui.dart';

import '../models/monday_models.dart';
import '../services/monday_bridge.dart';
import '../theme/coral_tokens.dart';
import '../widgets/coral_components.dart';
import '../widgets/monday_orb.dart';
import '../widgets/monday_sidebar.dart';
import 'pages/agent_page.dart';
import 'pages/apps_notifications_pages.dart';
import 'pages/calendar_expenses_pages.dart';
import 'pages/dashboard_page.dart';
import 'pages/dictation_page.dart';
import 'pages/history_insights_pages.dart';
import 'pages/sync_developer_diagnostics.dart';
import 'pages/tasks_notes_pages.dart';

class MondayShell extends StatefulWidget {
  const MondayShell({
    super.key,
    required this.bridge,
    required this.onThemeModeChanged,
  });

  final MondayBridge bridge;
  final void Function(ThemeMode mode) onThemeModeChanged;

  @override
  State<MondayShell> createState() => _MondayShellState();
}

class _MondayShellState extends State<MondayShell> with WidgetsBindingObserver {
  final _scaffoldKey = GlobalKey<ScaffoldState>();
  MondayPage _currentPage = MondayPage.dashboard;
  AppSnapshot _snapshot = const AppSnapshot();
  DiagnosticsSnapshot _diagnostics = const DiagnosticsSnapshot();
  final List<AgentChatMessage> _messages = [
    const AgentChatMessage(
      isUser: false,
      text:
          'Ready. Ask MONDAY to check battery, toggle flashlight, open apps, or control your paired PC.',
      timestampMs: 0,
    ),
  ];
  OrbVisualState _orbState = OrbVisualState.standby;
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

  ThemeMode _parseThemeMode(String raw) => switch (raw) {
        'light' => ThemeMode.light,
        'system' => ThemeMode.system,
        _ => ThemeMode.dark,
      };

  Future<void> _refreshAll() async {
    try {
      final snap = await widget.bridge.getSnapshot();
      final diag = await widget.bridge.getDiagnostics();
      if (!mounted) return;
      widget.onThemeModeChanged(_parseThemeMode(snap.appPrefs.themeMode));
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
        _orbState = OrbVisualState.error;
        _messages.add(
          AgentChatMessage(
            isUser: false,
            text: 'Bridge unavailable: $e',
            timestampMs: DateTime.now().millisecondsSinceEpoch,
          ),
        );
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
              res.error != null ? context.dangerColor : null,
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

  Future<void> _sendCommand(String cmd) async {
    final clean = cmd.trim();
    if (clean.isEmpty) return;
    setState(() {
      _currentPage = MondayPage.agent;
      _orbState = OrbVisualState.thinking;
      _messages.add(
        AgentChatMessage(
          isUser: true,
          text: clean,
          timestampMs: DateTime.now().millisecondsSinceEpoch,
        ),
      );
    });
    try {
      final res = await widget.bridge.sendAgentCommand(clean);
      if (!mounted) return;
      setState(() {
        _pendingConfirm = res.pendingConfirm != null ? clean : null;
        _orbState = res.pendingConfirm != null
            ? OrbVisualState.listening
            : OrbVisualState.standby;
        _messages.add(
          AgentChatMessage(
            isUser: false,
            text: res.reply,
            timestampMs: DateTime.now().millisecondsSinceEpoch,
          ),
        );
      });
      _refreshAll();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _orbState = OrbVisualState.error;
        _messages.add(
          AgentChatMessage(
            isUser: false,
            text: 'Error: $e',
            timestampMs: DateTime.now().millisecondsSinceEpoch,
          ),
        );
      });
    }
  }

  Future<void> _startOverlay() async {
    final msg = await widget.bridge.startOverlay();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  void _selectPage(MondayPage page) {
    setState(() => _currentPage = page);
    if (page == MondayPage.diagnostics ||
        page == MondayPage.settings ||
        page == MondayPage.devices) {
      _refreshAll();
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!_loaded) {
      return Scaffold(
        body: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const MondayOrb(state: OrbVisualState.thinking, size: 72),
              const SizedBox(height: 16),
              const CoralDotLine(width: 42),
            ],
          ),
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
                Icon(
                  Icons.warning_amber_rounded,
                  size: 38,
                  color: context.accentColor,
                ),
                const SizedBox(height: 14),
                Text(
                  'MONDAY recovered from an unexpected error',
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: 10),
                Text(
                  'A redacted crash report was saved without your personal text or keys.',
                  style: TextStyle(color: context.textMutedColor),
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

    final unreadCount = _snapshot.reminders.where((r) => !r.completed).length +
        (_snapshot.sync.hasError ? 1 : 0);
    final isWide = MediaQuery.sizeOf(context).width >= 760;
    const mainTabs = <MondayPage>[
      MondayPage.dashboard,
      MondayPage.agent,
      MondayPage.history,
      MondayPage.apps,
    ];
    final selectedIdx = mainTabs.indexOf(_currentPage);

    final topBar = AppBar(
      automaticallyImplyLeading: false,
      leading: isWide
          ? null
          : IconButton(
              tooltip: 'Open menu',
              icon: const Icon(Icons.menu, size: 20),
              onPressed: () => _scaffoldKey.currentState?.openDrawer(),
            ),
      title: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 8,
            height: 8,
            decoration: BoxDecoration(
              color: _snapshot.sync.hasError
                  ? context.dangerColor
                  : context.accentColor,
              borderRadius: BorderRadius.circular(2.5),
            ),
          ),
          const SizedBox(width: 9),
          Flexible(
            child: Text(
              _currentPage.title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
      actions: [
        if (_snapshot.sync.outboxCount > 0)
          TextButton(
            onPressed: _isSyncing ? null : () => _syncNow(),
            child: Text(
              'Sync (${_snapshot.sync.outboxCount})',
              style: TextStyle(
                color: context.accentColor,
                fontWeight: FontWeight.w600,
                fontSize: 12.5,
              ),
            ),
          ),
        IconButton(
          tooltip: 'Refresh',
          onPressed: _refreshAll,
          icon: const Icon(Icons.refresh, size: 19),
        ),
      ],
    );

    final workspace = Scaffold(
      key: isWide ? null : _scaffoldKey,
      drawer: isWide
          ? null
          : MondaySidebar(
              currentPage: _currentPage,
              userName: _snapshot.appPrefs.userName,
              unreadCount: unreadCount,
              outboxCount: _snapshot.sync.outboxCount,
              onSelectPage: _selectPage,
              onOpenOverlay: _startOverlay,
              isDrawer: true,
            ),
      appBar: topBar,
      body: _buildBody(),
      bottomNavigationBar: isWide
          ? null
          : DecoratedBox(
              decoration: BoxDecoration(
                border: Border(top: BorderSide(color: context.borderColor)),
              ),
              child: NavigationBar(
                selectedIndex: selectedIdx >= 0 ? selectedIdx : 4,
                onDestinationSelected: (idx) {
                  if (idx == 4) {
                    _scaffoldKey.currentState?.openDrawer();
                  } else {
                    _selectPage(mainTabs[idx]);
                  }
                },
                destinations: const [
                  NavigationDestination(
                    icon: Icon(Icons.home_outlined),
                    selectedIcon: Icon(Icons.home_rounded),
                    label: 'Dashboard',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.smart_toy_outlined),
                    selectedIcon: Icon(Icons.smart_toy),
                    label: 'Agent',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.history),
                    label: 'History',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.grid_view_outlined),
                    selectedIcon: Icon(Icons.grid_view_rounded),
                    label: 'Apps',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.menu),
                    label: 'More',
                  ),
                ],
              ),
            ),
    );

    if (!isWide) return workspace;

    return Row(
      children: [
        MondaySidebar(
          currentPage: _currentPage,
          userName: _snapshot.appPrefs.userName,
          unreadCount: unreadCount,
          outboxCount: _snapshot.sync.outboxCount,
          onSelectPage: _selectPage,
          onOpenOverlay: _startOverlay,
          isDrawer: false,
        ),
        Expanded(child: workspace),
      ],
    );
  }

  Widget _buildBody() {
    switch (_currentPage) {
      case MondayPage.dashboard:
        return DashboardPage(
          snapshot: _snapshot,
          onNavigate: _selectPage,
          onRefresh: _refreshAll,
          onSyncNow: () => _syncNow(),
          onQuickCommand: _sendCommand,
          onToggleTask: (task) async {
            await widget.bridge.saveTask(
              id: task.id,
              title: task.title,
              status: task.isDone ? 'todo' : 'done',
              priority: task.priority,
              dueAt: task.dueAt,
            );
            _refreshAll();
          },
        );
      case MondayPage.agent:
        return AgentPage(
          initialCommand: _snapshot.initialCommand,
          messages: _messages,
          orbState: _orbState,
          pendingConfirm: _pendingConfirm,
          overlayGranted: _snapshot.permissions.overlay,
          privateMode: _snapshot.appPrefs.privateMode,
          onSend: _sendCommand,
          onConfirm: () async {
            final cmd = _pendingConfirm;
            if (cmd == null) return;
            final res = await widget.bridge.confirmAgentCommand(cmd);
            if (!mounted) return;
            setState(() {
              _pendingConfirm = null;
              _orbState = OrbVisualState.standby;
              _messages.add(
                AgentChatMessage(
                  isUser: false,
                  text: res,
                  timestampMs: DateTime.now().millisecondsSinceEpoch,
                ),
              );
            });
            _refreshAll();
          },
          onCancel: () => setState(() {
            _pendingConfirm = null;
            _orbState = OrbVisualState.standby;
            _messages.add(
              AgentChatMessage(
                isUser: false,
                text: 'Cancelled.',
                timestampMs: DateTime.now().millisecondsSinceEpoch,
              ),
            );
          }),
          onStartOverlay: _startOverlay,
          onOpenOverlaySettings: () =>
              widget.bridge.openSystemSettings('overlay'),
        );
      case MondayPage.history:
        return HistoryPage(
          items: _snapshot.history,
          onRetryInAgent: _sendCommand,
          onToggleFlag: (item) async {
            await widget.bridge.updateHistory(
              id: item.id,
              flaggedWrong: !item.flaggedWrong,
            );
            _refreshAll();
          },
          onDelete: (item) async {
            await widget.bridge.updateHistory(id: item.id, deleted: true);
            _refreshAll();
          },
        );
      case MondayPage.notes:
        return NotesPage(
          notes: _snapshot.notes,
          onSave: ({id, required title, required content}) async {
            await widget.bridge.saveNote(
              id: id,
              title: title,
              content: content,
            );
            _refreshAll();
          },
          onDelete: (note) async {
            await widget.bridge.saveNote(
              id: note.id,
              title: note.title,
              content: note.content,
              deleted: true,
            );
            _refreshAll();
          },
        );
      case MondayPage.tasks:
        return TasksPage(
          tasks: _snapshot.tasks,
          onSave: ({
            id,
            required title,
            required status,
            required priority,
            required dueAt,
          }) async {
            await widget.bridge.saveTask(
              id: id,
              title: title,
              status: status,
              priority: priority,
              dueAt: dueAt,
            );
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
          reminders: _snapshot.reminders,
          onSaveEvent: ({id, required title, required startAtIso}) async {
            await widget.bridge.saveEvent(
              id: id,
              title: title,
              startAtIso: startAtIso,
            );
            _refreshAll();
          },
          onDeleteEvent: (event) async {
            await widget.bridge.saveEvent(
              id: event.id,
              title: event.title,
              startAtIso: event.startAtIso,
              deleted: true,
            );
            _refreshAll();
          },
          onSaveReminder: ({id, required title}) async {
            await widget.bridge.saveReminder(id: id, title: title);
            _refreshAll();
          },
          onToggleReminder: (reminder) async {
            await widget.bridge.saveReminder(
              id: reminder.id,
              title: reminder.title,
              triggerAtMillis: reminder.triggerAtMillis,
              completed: !reminder.completed,
            );
            _refreshAll();
          },
          onDeleteReminder: (reminder) async {
            await widget.bridge.saveReminder(
              id: reminder.id,
              title: reminder.title,
              deleted: true,
            );
            _refreshAll();
          },
        );
      case MondayPage.expenses:
        return ExpensesPage(
          expenses: _snapshot.expenses,
          currencySymbol: _snapshot.appPrefs.currencySymbol,
          onSave: ({
            id,
            required title,
            required amount,
            required category,
            required spentAtIso,
          }) async {
            await widget.bridge.saveExpense(
              id: id,
              title: title,
              amount: amount,
              category: category,
              spentAtIso: spentAtIso,
            );
            _refreshAll();
          },
          onDelete: (ex) async {
            await widget.bridge.saveExpense(
              id: ex.id,
              title: ex.title,
              amount: ex.amount,
              category: ex.category,
              spentAtIso: ex.spentAtIso,
              deleted: true,
            );
            _refreshAll();
          },
        );
      case MondayPage.dictation:
        return DictationPage(
          defaultLevel: _snapshot.appPrefs.dictationLevel,
          defaultLang: _snapshot.appPrefs.dictationLang,
          onSaveDefaults: (level, lang) async {
            await widget.bridge.saveAppPrefs(
              dictationLevel: level,
              dictationLang: lang,
            );
            _refreshAll();
          },
          onSaveToHistory: (raw, cleaned, finalText) async {
            await widget.bridge.saveHistory(
              mode: 'dictation',
              title: finalText,
              subtitle: raw,
              rawText: raw,
              cleanedText: cleaned,
              finalText: finalText,
            );
            _refreshAll();
          },
        );
      case MondayPage.devices:
        return DevicesSyncPage(
          sync: _snapshot.sync,
          devices: _snapshot.devices,
          devConfig: _snapshot.devConfig,
          isSyncing: _isSyncing,
          onSyncNow: () => _syncNow(),
          onRetryFailed: () => _syncNow(forceRetry: true),
          onClearOutbox: () async {
            await widget.bridge.clearOutbox();
            _refreshAll();
          },
          onExportQr: () => widget.bridge.exportPairingQr(),
          onImportQr: (json) => widget.bridge.importPairingQr(json),
          onOpenDeveloperSettings: () => _selectPage(MondayPage.settings),
          onOpenDiagnostics: () => _selectPage(MondayPage.diagnostics),
        );
      case MondayPage.settings:
        return SettingsDeveloperPage(
          appPrefs: _snapshot.appPrefs,
          permissions: _snapshot.permissions,
          devConfig: _snapshot.devConfig,
          onSaveAppPrefs: ({
            userName,
            themeMode,
            privateMode,
            currencySymbol,
          }) async {
            await widget.bridge.saveAppPrefs(
              userName: userName,
              themeMode: themeMode,
              privateMode: privateMode,
              currencySymbol: currencySymbol,
            );
            if (themeMode != null) {
              widget.onThemeModeChanged(_parseThemeMode(themeMode));
            }
            _refreshAll();
          },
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
        return InsightsPage(snapshot: _snapshot, onRefresh: _refreshAll);
      case MondayPage.apps:
        return AppsPage(
          onOpenDeveloperSettings: () => _selectPage(MondayPage.settings),
        );
      case MondayPage.notifications:
        return NotificationsPage(
          snapshot: _snapshot,
          onRequestNotifPermission: () async {
            await widget.bridge.requestMicAndNotif();
            await _refreshAll();
          },
          onOpenDevices: () => _selectPage(MondayPage.devices),
          onOpenCalendar: () => _selectPage(MondayPage.calendar),
        );
    }
  }
}

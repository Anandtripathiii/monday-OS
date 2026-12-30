import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';

class StatusPill extends StatelessWidget {
  const StatusPill({
    super.key,
    required this.label,
    required this.ok,
    this.warn = false,
  });

  final String label;
  final bool ok;
  final bool warn;

  @override
  Widget build(BuildContext context) {
    final color = ok
        ? CoralTokens.success
        : (warn ? CoralTokens.warning : CoralTokens.danger);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: color,
        ),
      ),
    );
  }
}

class DevicesSyncPage extends StatelessWidget {
  const DevicesSyncPage({
    super.key,
    required this.sync,
    required this.devConfig,
    required this.isSyncing,
    required this.onSyncNow,
    required this.onRetryFailed,
    required this.onClearOutbox,
    required this.onOpenDeveloperSettings,
    required this.onOpenDiagnostics,
  });

  final SyncStatusData sync;
  final DeveloperConfigData devConfig;
  final bool isSyncing;
  final VoidCallback onSyncNow;
  final VoidCallback onRetryFailed;
  final VoidCallback onClearOutbox;
  final VoidCallback onOpenDeveloperSettings;
  final VoidCallback onOpenDiagnostics;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final lastSyncText = sync.lastSyncedAtMs > 0
        ? DateTime.fromMillisecondsSinceEpoch(sync.lastSyncedAtMs)
            .toLocal()
            .toString()
            .split('.')
            .first
        : 'Never synced in this session';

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
                    const Icon(Icons.smartphone, color: CoralTokens.coralRed),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'This Phone (Active)',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    StatusPill(
                      label: devConfig.isSupabaseConfigured
                          ? 'Supabase Ready'
                          : 'Needs Setup',
                      ok: devConfig.isSupabaseConfigured,
                      warn: !devConfig.isSupabaseConfigured,
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  'User ID: ${sync.userId}',
                  style: Theme.of(context)
                      .textTheme
                      .bodySmall
                      ?.copyWith(color: cs.onSurfaceVariant),
                ),
                const SizedBox(height: 4),
                Text(
                  'Auth Session: ${sync.hasSessionJwt ? "Active JWT" : "Not signed in (local mode)"}',
                  style: Theme.of(context)
                      .textTheme
                      .bodySmall
                      ?.copyWith(color: cs.onSurfaceVariant),
                ),
                const SizedBox(height: 4),
                Text(
                  'Last Sync: $lastSyncText',
                  style: Theme.of(context)
                      .textTheme
                      .bodySmall
                      ?.copyWith(color: cs.onSurfaceVariant),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'E2E Sync Queue',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    StatusPill(
                      label: 'Pending: ${sync.outboxCount}',
                      ok: sync.outboxCount == 0,
                      warn: sync.outboxCount > 0,
                    ),
                    StatusPill(
                      label: 'Failed: ${sync.failedCount}',
                      ok: sync.failedCount == 0,
                    ),
                    StatusPill(
                      label: 'Last Pushed: ${sync.lastPushed}',
                      ok: true,
                    ),
                    StatusPill(
                      label: 'Last Pulled: ${sync.lastPulled}',
                      ok: true,
                    ),
                  ],
                ),
                if (sync.hasError) ...[
                  const SizedBox(height: 12),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: CoralTokens.danger.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: CoralTokens.danger.withValues(alpha: 0.4),
                      ),
                    ),
                    child: Text(
                      sync.lastError,
                      style: const TextStyle(
                        fontSize: 12,
                        color: CoralTokens.danger,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton.icon(
                      onPressed: isSyncing ? null : onSyncNow,
                      icon: isSyncing
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Icon(Icons.sync, size: 18),
                      label: Text(isSyncing ? 'Syncing...' : 'Sync Now'),
                    ),
                    if (sync.failedCount > 0)
                      OutlinedButton.icon(
                        onPressed: isSyncing ? null : onRetryFailed,
                        icon: const Icon(Icons.refresh, size: 18),
                        label: const Text('Retry Failed'),
                      ),
                    if (sync.outboxCount > 0)
                      OutlinedButton.icon(
                        onPressed: isSyncing ? null : onClearOutbox,
                        icon: const Icon(Icons.delete_outline, size: 18),
                        label: const Text('Clear Queue'),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Synced Tables (AES-256-GCM)',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                const Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    Chip(label: Text('notes')),
                    Chip(label: Text('tasks')),
                    Chip(label: Text('calendar_events')),
                    Chip(label: Text('expenses')),
                    Chip(label: Text('reminders')),
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: onOpenDeveloperSettings,
                      icon: const Icon(Icons.tune, size: 18),
                      label: const Text('Configure Supabase'),
                    ),
                    OutlinedButton.icon(
                      onPressed: onOpenDiagnostics,
                      icon: const Icon(Icons.health_and_safety, size: 18),
                      label: const Text('Open Diagnostics'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class SettingsDeveloperPage extends StatefulWidget {
  const SettingsDeveloperPage({
    super.key,
    required this.permissions,
    required this.devConfig,
    required this.onRequestPerms,
    required this.onOpenSystemSettings,
    required this.onSaveDevConfig,
    required this.onClearDevConfig,
    required this.onTestSupabase,
    required this.onTestGoogleSignIn,
  });

  final PermissionHealth permissions;
  final DeveloperConfigData devConfig;
  final VoidCallback onRequestPerms;
  final void Function(String target) onOpenSystemSettings;
  final Future<void> Function(String url, String anonKey, String googleId)
      onSaveDevConfig;
  final Future<void> Function() onClearDevConfig;
  final Future<String> Function(String url, String anonKey) onTestSupabase;
  final Future<String> Function(String googleId) onTestGoogleSignIn;

  @override
  State<SettingsDeveloperPage> createState() => _SettingsDeveloperPageState();
}

class _SettingsDeveloperPageState extends State<SettingsDeveloperPage> {
  late final TextEditingController _urlCtrl;
  late final TextEditingController _anonCtrl;
  late final TextEditingController _googleCtrl;
  bool _showAnon = false;
  bool _busy = false;
  String _statusMessage = '';
  bool _statusIsError = false;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.devConfig.supabaseUrl);
    _anonCtrl = TextEditingController(text: widget.devConfig.supabaseAnonKey);
    _googleCtrl =
        TextEditingController(text: widget.devConfig.googleWebClientId);
  }

  @override
  void didUpdateWidget(covariant SettingsDeveloperPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.devConfig.supabaseUrl != widget.devConfig.supabaseUrl &&
        _urlCtrl.text.isEmpty) {
      _urlCtrl.text = widget.devConfig.supabaseUrl;
    }
    if (oldWidget.devConfig.supabaseAnonKey !=
            widget.devConfig.supabaseAnonKey &&
        _anonCtrl.text.isEmpty) {
      _anonCtrl.text = widget.devConfig.supabaseAnonKey;
    }
    if (oldWidget.devConfig.googleWebClientId !=
            widget.devConfig.googleWebClientId &&
        _googleCtrl.text.isEmpty) {
      _googleCtrl.text = widget.devConfig.googleWebClientId;
    }
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _anonCtrl.dispose();
    _googleCtrl.dispose();
    super.dispose();
  }

  Future<void> _runAction(Future<String> Function() action) async {
    setState(() {
      _busy = true;
      _statusMessage = 'Working...';
      _statusIsError = false;
    });
    try {
      final msg = await action();
      if (!mounted) return;
      setState(() {
        _statusMessage = msg;
        _statusIsError = msg.toLowerCase().contains('error') ||
            msg.toLowerCase().contains('failed') ||
            msg.toLowerCase().contains('missing');
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _statusMessage = '$e';
        _statusIsError = true;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.permissions;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Permissions Health',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    StatusPill(label: p.mic ? 'Mic: ON' : 'Mic: OFF', ok: p.mic),
                    StatusPill(
                      label: p.notifications ? 'Notif: ON' : 'Notif: OFF',
                      ok: p.notifications,
                    ),
                    StatusPill(
                      label: p.overlay ? 'Overlay: ON' : 'Overlay: OFF',
                      ok: p.overlay,
                      warn: !p.overlay,
                    ),
                    StatusPill(
                      label: p.accessibility
                          ? 'Accessibility: ON'
                          : 'Accessibility: OFF',
                      ok: p.accessibility,
                      warn: !p.accessibility,
                    ),
                    StatusPill(
                      label: p.keyboard ? 'Keyboard: ON' : 'Keyboard: OFF',
                      ok: p.keyboard,
                      warn: !p.keyboard,
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: widget.onRequestPerms,
                  icon: const Icon(Icons.security, size: 18),
                  label: const Text('Grant Mic & Notification Permissions'),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton(
                      onPressed: () => widget.onOpenSystemSettings('overlay'),
                      child: const Text('Overlay'),
                    ),
                    OutlinedButton(
                      onPressed: () =>
                          widget.onOpenSystemSettings('accessibility'),
                      child: const Text('Accessibility'),
                    ),
                    OutlinedButton(
                      onPressed: () => widget.onOpenSystemSettings('keyboard'),
                      child: const Text('Keyboard'),
                    ),
                  ],
                ),
              ],
            ),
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
                    Expanded(
                      child: Text(
                        'Developer Config (Keystore Encrypted)',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    StatusPill(
                      label: widget.devConfig.isSupabaseConfigured
                          ? 'Configured'
                          : 'Empty',
                      ok: widget.devConfig.isSupabaseConfigured,
                      warn: !widget.devConfig.isSupabaseConfigured,
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  'Stored locally via Android Keystore (AES-256-GCM). Never committed to git.',
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _urlCtrl,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(
                    labelText: 'Supabase URL',
                    hintText: 'https://xxxx.supabase.co',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _anonCtrl,
                  obscureText: !_showAnon,
                  decoration: InputDecoration(
                    labelText: 'Supabase Anon Key',
                    helperText: widget.devConfig.maskedAnonKey.isNotEmpty
                        ? 'Saved key: ${widget.devConfig.maskedAnonKey}'
                        : null,
                    suffixIcon: IconButton(
                      onPressed: () => setState(() => _showAnon = !_showAnon),
                      icon: Icon(
                        _showAnon ? Icons.visibility_off : Icons.visibility,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _googleCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Google Web Client ID',
                    hintText: 'xxxx.apps.googleusercontent.com',
                  ),
                ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    FilledButton.icon(
                      onPressed: _busy
                          ? null
                          : () => _runAction(() async {
                                final url = _urlCtrl.text.trim();
                                if (url.isNotEmpty &&
                                    !url.startsWith('https://')) {
                                  throw ArgumentError(
                                      'Supabase URL must start with https://');
                                }
                                await widget.onSaveDevConfig(
                                  url,
                                  _anonCtrl.text.trim(),
                                  _googleCtrl.text.trim(),
                                );
                                return 'Saved encrypted in Android Keystore.';
                              }),
                      icon: const Icon(Icons.save, size: 18),
                      label: const Text('Save'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _busy
                          ? null
                          : () => _runAction(
                                () => widget.onTestSupabase(
                                  _urlCtrl.text.trim(),
                                  _anonCtrl.text.trim(),
                                ),
                              ),
                      icon: const Icon(Icons.cloud_done_outlined, size: 18),
                      label: const Text('Test Supabase'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _busy
                          ? null
                          : () => _runAction(
                                () => widget.onTestGoogleSignIn(
                                  _googleCtrl.text.trim(),
                                ),
                              ),
                      icon: const Icon(Icons.account_circle_outlined, size: 18),
                      label: const Text('Test Google Sign-In'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _busy
                          ? null
                          : () => _runAction(() async {
                                await widget.onClearDevConfig();
                                _urlCtrl.clear();
                                _anonCtrl.clear();
                                _googleCtrl.clear();
                                return 'Cleared encrypted Developer config.';
                              }),
                      icon: const Icon(Icons.delete_outline, size: 18),
                      label: const Text('Clear'),
                    ),
                  ],
                ),
                if (_statusMessage.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: (_statusIsError
                              ? CoralTokens.danger
                              : CoralTokens.success)
                          .withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: (_statusIsError
                                ? CoralTokens.danger
                                : CoralTokens.success)
                            .withValues(alpha: 0.4),
                      ),
                    ),
                    child: Text(
                      _statusMessage,
                      style: TextStyle(
                        fontSize: 12,
                        color: _statusIsError
                            ? CoralTokens.danger
                            : CoralTokens.success,
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class DiagnosticsPage extends StatefulWidget {
  const DiagnosticsPage({
    super.key,
    required this.diagnostics,
    required this.onRefresh,
    required this.onRunHealthCheck,
    required this.onShareLogs,
    required this.onClearLogs,
    required this.onDismissCrash,
  });

  final DiagnosticsSnapshot diagnostics;
  final Future<void> Function() onRefresh;
  final Future<String> Function() onRunHealthCheck;
  final void Function(String summary) onShareLogs;
  final Future<void> Function() onClearLogs;
  final Future<void> Function() onDismissCrash;

  @override
  State<DiagnosticsPage> createState() => _DiagnosticsPageState();
}

class _DiagnosticsPageState extends State<DiagnosticsPage> {
  String _healthResult = '';
  bool _checking = false;

  @override
  Widget build(BuildContext context) {
    final d = widget.diagnostics;
    return RefreshIndicator(
      onRefresh: widget.onRefresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (d.hasPendingCrash) ...[
            Card(
              color: CoralTokens.danger.withValues(alpha: 0.1),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(Icons.error_outline, color: CoralTokens.danger),
                        SizedBox(width: 8),
                        Text(
                          'Pending Crash Report (Redacted)',
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            color: CoralTokens.danger,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      d.crashReport.length > 500
                          ? '${d.crashReport.substring(0, 500)}...'
                          : d.crashReport,
                      style: const TextStyle(
                        fontFamily: 'monospace',
                        fontSize: 11,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      children: [
                        FilledButton(
                          onPressed: () =>
                              widget.onShareLogs(d.toSummaryText()),
                          child: const Text('Send Logs'),
                        ),
                        OutlinedButton(
                          onPressed: widget.onDismissCrash,
                          child: const Text('Dismiss Crash'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          'System & Sync Summary',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                      IconButton(
                        tooltip: 'Refresh diagnostics',
                        onPressed: widget.onRefresh,
                        icon: const Icon(Icons.refresh),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  SelectableText(
                    d.toSummaryText(),
                    style: const TextStyle(
                      fontFamily: 'monospace',
                      fontSize: 12,
                      height: 1.45,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      FilledButton.icon(
                        onPressed: _checking
                            ? null
                            : () async {
                                setState(() {
                                  _checking = true;
                                  _healthResult = 'Running health check...';
                                });
                                final res = await widget.onRunHealthCheck();
                                if (!mounted) return;
                                setState(() {
                                  _checking = false;
                                  _healthResult = res;
                                });
                              },
                        icon: const Icon(Icons.health_and_safety, size: 18),
                        label: const Text('Run Health Check'),
                      ),
                      OutlinedButton.icon(
                        onPressed: () => widget.onShareLogs(d.toSummaryText()),
                        icon: const Icon(Icons.share, size: 18),
                        label: const Text('Share Logs'),
                      ),
                      OutlinedButton.icon(
                        onPressed: widget.onClearLogs,
                        icon: const Icon(Icons.delete_sweep, size: 18),
                        label: const Text('Clear Logs'),
                      ),
                    ],
                  ),
                  if (_healthResult.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text(
                      _healthResult,
                      style: const TextStyle(
                        fontSize: 12,
                        color: CoralTokens.coralRed,
                      ),
                    ),
                  ],
                ],
              ),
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
                      Expanded(
                        child: Text(
                          'Recent Redacted Events (${d.recentLogs.length})',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                      Text(
                        '${(d.logSizeBytes / 1024).toStringAsFixed(1)} KB',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (d.recentLogs.isEmpty)
                    Text(
                      'No events recorded yet.',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color:
                                Theme.of(context).colorScheme.onSurfaceVariant,
                          ),
                    )
                  else
                    ...d.recentLogs.take(40).map(
                          (line) => Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: Text(
                              line,
                              style: const TextStyle(
                                fontFamily: 'monospace',
                                fontSize: 11,
                              ),
                            ),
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

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';

class DevicesSyncPage extends StatelessWidget {
  const DevicesSyncPage({
    super.key,
    required this.sync,
    required this.devices,
    required this.devConfig,
    required this.isSyncing,
    required this.onSyncNow,
    required this.onRetryFailed,
    required this.onClearOutbox,
    required this.onExportQr,
    required this.onImportQr,
    required this.onOpenDeveloperSettings,
    required this.onOpenDiagnostics,
  });

  final SyncStatusData sync;
  final List<DeviceItem> devices;
  final DeveloperConfigData devConfig;
  final bool isSyncing;
  final VoidCallback onSyncNow;
  final VoidCallback onRetryFailed;
  final VoidCallback onClearOutbox;
  final Future<String> Function() onExportQr;
  final Future<String> Function(String json) onImportQr;
  final VoidCallback onOpenDeveloperSettings;
  final VoidCallback onOpenDiagnostics;

  void _showExportDialog(BuildContext context) async {
    try {
      final payload = await onExportQr();
      if (!context.mounted) return;
      showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Export E2E Pairing Key'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Share this payload only with your own paired PC or phone. It holds your 256-bit AES-GCM data key.',
                style: TextStyle(fontSize: 12),
              ),
              const SizedBox(height: 12),
              SelectableText(
                payload,
                style: const TextStyle(fontFamily: 'monospace', fontSize: 11),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () {
                Clipboard.setData(ClipboardData(text: payload));
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Copied E2E pairing payload.')),
                );
              },
              child: const Text('Copy'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Done'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Export error: $e')),
      );
    }
  }

  void _showImportDialog(BuildContext context) {
    final ctrl = TextEditingController();
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Import E2E Pairing Key'),
        content: TextField(
          controller: ctrl,
          maxLines: 4,
          decoration: const InputDecoration(
            hintText: '{"app":"MONDAY","v":1,...}',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () async {
              final raw = ctrl.text.trim();
              if (raw.isEmpty) return;
              Navigator.of(ctx).pop();
              try {
                final msg = await onImportQr(raw);
                if (!context.mounted) return;
                ScaffoldMessenger.of(context)
                    .showSnackBar(SnackBar(content: Text(msg)));
              } catch (e) {
                if (!context.mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(content: Text('Import failed: $e')),
                );
              }
            },
            child: const Text('Import Key'),
          ),
        ],
      ),
    );
  }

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
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        const DesktopPageHeading(
          title: 'Devices & Sync',
          subtitle:
              'Local-first E2E sync queue, Supabase health, and QR device pairing.',
        ),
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
                  'Device Pairing (E2E Key Exchange)',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 6),
                Text(
                  'Transfer your 256-bit AES-GCM data key between PC and phone securely without exposing it to the server.',
                  style: Theme.of(context)
                      .textTheme
                      .bodySmall
                      ?.copyWith(color: cs.onSurfaceVariant),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: () => _showExportDialog(context),
                      icon: const Icon(Icons.qr_code_2, size: 18),
                      label: const Text('Export Pairing Key'),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => _showImportDialog(context),
                      icon: const Icon(Icons.download, size: 18),
                      label: const Text('Import Pairing Key'),
                    ),
                  ],
                ),
                if (devices.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  ...devices.map(
                    (d) => ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(
                        d.platform == 'windows'
                            ? Icons.laptop_windows
                            : Icons.smartphone,
                        size: 20,
                      ),
                      title: Text(d.name),
                      subtitle: Text(
                        '${d.platform} · ${formatEpochTime(d.lastSeenAt)}',
                      ),
                      trailing: d.isCurrent
                          ? const StatusPill(label: 'This Device', ok: true)
                          : null,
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
    required this.appPrefs,
    required this.permissions,
    required this.devConfig,
    required this.onSaveAppPrefs,
    required this.onRequestPerms,
    required this.onOpenSystemSettings,
    required this.onSaveDevConfig,
    required this.onClearDevConfig,
    required this.onTestSupabase,
    required this.onTestGoogleSignIn,
  });

  final AppPrefs appPrefs;
  final PermissionHealth permissions;
  final DeveloperConfigData devConfig;
  final void Function({
    String? userName,
    String? themeMode,
    bool? privateMode,
    String? currencySymbol,
  }) onSaveAppPrefs;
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
  late final TextEditingController _nameCtrl;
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
    _nameCtrl = TextEditingController(text: widget.appPrefs.userName);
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
    _nameCtrl.dispose();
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
    final prefs = widget.appPrefs;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        const DesktopPageHeading(
          title: 'Settings',
          subtitle:
              'Appearance, privacy, Android permissions, and encrypted Developer keys.',
        ),
        // General & Appearance
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'General & Appearance',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _nameCtrl,
                        decoration:
                            const InputDecoration(labelText: 'Display name'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: () {
                        widget.onSaveAppPrefs(userName: _nameCtrl.text.trim());
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(content: Text('Updated name.')),
                        );
                      },
                      child: const Text('Save'),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    for (final m in [
                      ('dark', 'Dark'),
                      ('light', 'Light'),
                      ('system', 'Auto'),
                    ]) ...[
                      Expanded(
                        child: _ThemePreviewTile(
                          mode: m.$1,
                          label: m.$2,
                          selected: prefs.themeMode == m.$1,
                          onTap: () =>
                              widget.onSaveAppPrefs(themeMode: m.$1),
                        ),
                      ),
                      if (m.$1 != 'system') const SizedBox(width: 8),
                    ],
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  children: [
                    for (final cur in ['₹', r'$', '€'])
                      ChoiceChip(
                        label: Text('Currency: $cur'),
                        selected: prefs.currencySymbol == cur,
                        onSelected: (_) =>
                            widget.onSaveAppPrefs(currencySymbol: cur),
                      ),
                  ],
                ),
                const SizedBox(height: 6),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Private Mode (Local Only)'),
                  subtitle: const Text(
                    'Excludes agent commands & dictations from History.',
                  ),
                  value: prefs.privateMode,
                  onChanged: (v) => widget.onSaveAppPrefs(privateMode: v),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),

        // Permissions Health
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
                        'Permissions Health',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    StatusPill(
                      label: '${p.grantedCount} / 5 Ready',
                      ok: p.grantedCount == 5,
                      warn: p.grantedCount < 5,
                    ),
                  ],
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

        // Encrypted Developer Config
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
                                    'Supabase URL must start with https://',
                                  );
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
        const SizedBox(height: 12),
        const Card(
          child: ListTile(
            leading: Icon(Icons.info_outline, color: CoralTokens.coralRed),
            title: Text('MONDAY Phone (Flutter Add-to-App)'),
            subtitle: Text('Version 0.2.0 · Local-first E2E + Native Services'),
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
  String _tagFilter = 'ALL';

  static const _tags = ['ALL', 'SYNC', 'CONFIG', 'AUTH', 'BRIDGE', 'CRASH'];

  @override
  Widget build(BuildContext context) {
    final d = widget.diagnostics;
    final filteredLogs = _tagFilter == 'ALL'
        ? d.recentLogs
        : d.recentLogs.where((l) => l.contains('[$_tagFilter]')).toList();

    return RefreshIndicator(
      onRefresh: widget.onRefresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          const DesktopPageHeading(
            title: 'Diagnostics',
            subtitle:
                'System summary, redacted crash reports, and filtered event logs.',
          ),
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
                          'Recent Redacted Events (${filteredLogs.length})',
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
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: _tags
                        .map(
                          (tag) => ChoiceChip(
                            label: Text(
                              tag,
                              style: const TextStyle(fontSize: 11),
                            ),
                            selected: _tagFilter == tag,
                            onSelected: (_) =>
                                setState(() => _tagFilter = tag),
                          ),
                        )
                        .toList(),
                  ),
                  const SizedBox(height: 10),
                  if (filteredLogs.isEmpty)
                    Text(
                      'No events matching $_tagFilter.',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color:
                                Theme.of(context).colorScheme.onSurfaceVariant,
                          ),
                    )
                  else
                    ...filteredLogs.take(50).map(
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

class _ThemePreviewTile extends StatelessWidget {
  const _ThemePreviewTile({
    required this.mode,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String mode;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(10);
    Widget swatch() {
      if (mode == 'dark') {
        return Container(
          height: 36,
          decoration: BoxDecoration(
            color: CoralTokens.bgDark,
            borderRadius: BorderRadius.circular(6),
            border: Border.all(color: CoralTokens.borderStrongDark),
          ),
          padding: const EdgeInsets.all(5),
          child: Row(
            children: [
              Container(width: 10, color: CoralTokens.sidebarDark),
              const SizedBox(width: 4),
              Expanded(child: Container(color: CoralTokens.surfaceDark)),
            ],
          ),
        );
      }
      if (mode == 'light') {
        return Container(
          height: 36,
          decoration: BoxDecoration(
            color: CoralTokens.bgLight,
            borderRadius: BorderRadius.circular(6),
            border: Border.all(color: CoralTokens.borderStrongLight),
          ),
          padding: const EdgeInsets.all(5),
          child: Row(
            children: [
              Container(width: 10, color: CoralTokens.sidebarLight),
              const SizedBox(width: 4),
              Expanded(child: Container(color: CoralTokens.surfaceLight)),
            ],
          ),
        );
      }
      return ClipRRect(
        borderRadius: BorderRadius.circular(6),
        child: SizedBox(
          height: 36,
          child: Row(
            children: [
              Expanded(child: Container(color: CoralTokens.bgDark)),
              Expanded(child: Container(color: CoralTokens.bgLight)),
            ],
          ),
        ),
      );
    }

    return Material(
      color: selected ? context.accentSoftColor : context.subtleBg,
      shape: RoundedRectangleBorder(
        borderRadius: radius,
        side: BorderSide(
          color: selected ? context.accentColor : context.borderColor,
          width: selected ? 1.4 : 1.0,
        ),
      ),
      child: InkWell(
        borderRadius: radius,
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            children: [
              swatch(),
              const SizedBox(height: 6),
              Text(
                label,
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                  color: selected
                      ? context.accentColor
                      : Theme.of(context).colorScheme.onSurface,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../../data/connector_catalog.dart';
import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';

class AppsPage extends StatefulWidget {
  const AppsPage({
    super.key,
    required this.onOpenDeveloperSettings,
  });

  final VoidCallback onOpenDeveloperSettings;

  @override
  State<AppsPage> createState() => _AppsPageState();
}

class _AppsPageState extends State<AppsPage> {
  String _query = '';
  String _category = 'All';

  static const _categories = [
    'All',
    'Google',
    'Productivity',
    'Comms',
    'AI & CLI',
  ];

  void _showSetupSheet(ConnectorInfo info) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      info.name,
                      style: Theme.of(ctx).textTheme.titleLarge,
                    ),
                  ),
                  StatusPill(
                    label: info.statusLabel,
                    ok: false,
                    warn: info.hasPublicApi && !info.isPcOnly,
                    neutral: info.isPcOnly || !info.hasPublicApi,
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(info.description),
              const SizedBox(height: 14),
              Text(
                'Setup Requirements',
                style: Theme.of(ctx).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
              ),
              const SizedBox(height: 6),
              Text(
                info.setupSteps,
                style: Theme.of(ctx).textTheme.bodySmall?.copyWith(
                      color: Theme.of(ctx).colorScheme.onSurfaceVariant,
                      height: 1.45,
                    ),
              ),
              const SizedBox(height: 18),
              Row(
                children: [
                  if (info.hasPublicApi && !info.isPcOnly)
                    FilledButton(
                      onPressed: () {
                        Navigator.of(ctx).pop();
                        widget.onOpenDeveloperSettings();
                      },
                      child: const Text('Developer Settings'),
                    ),
                  const SizedBox(width: 8),
                  OutlinedButton(
                    onPressed: () => Navigator.of(ctx).pop(),
                    child: const Text('Close'),
                  ),
                ],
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
    final filtered = mondayConnectorCatalog.where((c) {
      if (_category != 'All' && c.category != _category) return false;
      if (q.isNotEmpty &&
          !c.name.toLowerCase().contains(q) &&
          !c.description.toLowerCase().contains(q)) {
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
            hintText: 'Search 21 connectors...',
          ),
        ),
        const SizedBox(height: 10),
        SizedBox(
          height: 42,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            itemCount: _categories.length,
            separatorBuilder: (_, _) => const SizedBox(width: 8),
            itemBuilder: (ctx, i) => ChoiceChip(
              label: Text(_categories[i]),
              selected: _category == _categories[i],
              onSelected: (_) => setState(() => _category = _categories[i]),
            ),
          ),
        ),
        const SizedBox(height: 12),
        ...filtered.map(
          (info) => Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: CoralTokens.coralSoft,
                  foregroundColor: CoralTokens.coralRed,
                  child: Text(
                    info.name.isNotEmpty ? info.name[0] : '?',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                ),
                title: Text(info.name),
                subtitle: Text(
                  info.description,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                trailing: StatusPill(
                  label: info.isPcOnly
                      ? 'Via PC'
                      : (info.hasPublicApi ? 'Setup' : 'No API'),
                  ok: false,
                  warn: info.hasPublicApi && !info.isPcOnly,
                  neutral: info.isPcOnly || !info.hasPublicApi,
                ),
                onTap: () => _showSetupSheet(info),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class NotificationsPage extends StatefulWidget {
  const NotificationsPage({
    super.key,
    required this.snapshot,
    required this.onRequestNotifPermission,
    required this.onOpenDevices,
    required this.onOpenCalendar,
  });

  final AppSnapshot snapshot;
  final VoidCallback onRequestNotifPermission;
  final VoidCallback onOpenDevices;
  final VoidCallback onOpenCalendar;

  @override
  State<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends State<NotificationsPage> {
  String _filter = 'all'; // all | reminders | sync | system

  @override
  Widget build(BuildContext context) {
    final s = widget.snapshot;
    final items = <({
      String type,
      IconData icon,
      String title,
      String subtitle,
      VoidCallback onTap,
    })>[
      if (s.sync.hasError)
        (
          type: 'sync',
          icon: Icons.sync_problem,
          title: 'Sync needs attention',
          subtitle: s.sync.lastError,
          onTap: widget.onOpenDevices,
        ),
      if (s.sync.outboxCount > 0)
        (
          type: 'sync',
          icon: Icons.cloud_upload_outlined,
          title: '${s.sync.outboxCount} encrypted item(s) waiting to sync',
          subtitle: 'Open Devices & Sync to push or retry.',
          onTap: widget.onOpenDevices,
        ),
      ...s.reminders.where((r) => !r.completed).map(
            (r) => (
              type: 'reminders',
              icon: Icons.alarm,
              title: r.title,
              subtitle: 'Local reminder',
              onTap: widget.onOpenCalendar,
            ),
          ),
      (
        type: 'system',
        icon: Icons.notifications_active_outlined,
        title: 'Android 16 Live Updates Ready',
        subtitle: 'Ongoing voice/agent activities stay promoted safely.',
        onTap: widget.onRequestNotifPermission,
      ),
    ];

    final filtered = _filter == 'all'
        ? items
        : items.where((i) => i.type == _filter).toList();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                const Icon(
                  Icons.notifications_outlined,
                  color: CoralTokens.coralRed,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Notification Permission',
                        style: TextStyle(fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        s.permissions.notifications
                            ? 'Active — local privacy-first grouping enabled.'
                            : 'Off — enable for reminders and Live Updates.',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
                if (!s.permissions.notifications)
                  FilledButton(
                    onPressed: widget.onRequestNotifPermission,
                    child: const Text('Allow'),
                  )
                else
                  const StatusPill(label: 'Granted', ok: true),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          children: [
            for (final f in [
              ('all', 'All'),
              ('reminders', 'Reminders'),
              ('sync', 'Sync'),
              ('system', 'System'),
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
          const EmptyStateCard(
            icon: Icons.notifications_none,
            title: 'All caught up',
            subtitle: 'No alerts in this filter right now.',
          )
        else
          ...filtered.map(
            (n) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Card(
                child: ListTile(
                  leading: Icon(n.icon, color: CoralTokens.coralRed),
                  title: Text(n.title),
                  subtitle: Text(n.subtitle),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: n.onTap,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

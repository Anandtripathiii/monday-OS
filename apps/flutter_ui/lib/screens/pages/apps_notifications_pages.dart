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
                  AppStorePlate(id: info.id, name: info.name, size: 40),
                  const SizedBox(width: 12),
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
              const SizedBox(height: 10),
              Text(info.description),
              const SizedBox(height: 14),
              const Text(
                'Setup Requirements',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              Text(
                info.setupSteps,
                style: TextStyle(
                  fontSize: 12.5,
                  color: context.textMutedColor,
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
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        const DesktopPageHeading(
          title: 'Apps',
          subtitle:
              'Compact catalog of 21 connectors with honest setup requirements.',
        ),
        TextField(
          onChanged: (v) => setState(() => _query = v),
          decoration: const InputDecoration(
            prefixIcon: Icon(Icons.search, size: 18),
            hintText: 'Search 21 connectors...',
          ),
        ),
        const SizedBox(height: 10),
        SizedBox(
          height: 38,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            itemCount: _categories.length,
            separatorBuilder: (_, _) => const SizedBox(width: 6),
            itemBuilder: (ctx, i) => ChoiceChip(
              label: Text(_categories[i], style: const TextStyle(fontSize: 12)),
              selected: _category == _categories[i],
              onSelected: (_) => setState(() => _category = _categories[i]),
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: List.generate(filtered.length, (i) {
              final info = filtered[i];
              return Column(
                children: [
                  ListTile(
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 4,
                    ),
                    leading: AppStorePlate(id: info.id, name: info.name),
                    title: Text(
                      info.name,
                      style: const TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    subtitle: Text(
                      info.description,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 12,
                        color: context.textMutedColor,
                      ),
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
                  if (i != filtered.length - 1)
                    Divider(color: context.borderColor, indent: 60),
                ],
              );
            }),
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
  String _filter = 'all';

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
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      children: [
        const DesktopPageHeading(
          title: 'Notifications',
          subtitle:
              'Reminders, sync status alerts, and privacy-first Android grouping.',
        ),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                Icon(
                  Icons.notifications_outlined,
                  color: context.accentColor,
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
                        style: TextStyle(
                          fontSize: 12,
                          color: context.textMutedColor,
                        ),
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
          spacing: 6,
          children: [
            for (final f in [
              ('all', 'All'),
              ('reminders', 'Reminders'),
              ('sync', 'Sync'),
              ('system', 'System'),
            ])
              ChoiceChip(
                label: Text(f.$2, style: const TextStyle(fontSize: 12)),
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
              child: SubTile(
                onTap: n.onTap,
                child: Row(
                  children: [
                    Icon(n.icon, size: 19, color: context.accentColor),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            n.title,
                            style: const TextStyle(
                              fontSize: 13.5,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          Text(
                            n.subtitle,
                            style: TextStyle(
                              fontSize: 12,
                              color: context.textMutedColor,
                            ),
                          ),
                        ],
                      ),
                    ),
                    Icon(
                      Icons.chevron_right,
                      size: 18,
                      color: context.textMutedColor,
                    ),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }
}

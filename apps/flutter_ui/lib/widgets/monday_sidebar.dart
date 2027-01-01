import 'package:material_ui/material_ui.dart';

import '../models/monday_models.dart';
import '../theme/coral_tokens.dart';

/// Matches `apps/desktop/src/components/Sidebar.tsx` grouped navigation & profile footer,
/// used as a slide-out Drawer on phones and a 232px persistent rail on wider screens.
class MondaySidebar extends StatefulWidget {
  const MondaySidebar({
    super.key,
    required this.currentPage,
    required this.userName,
    required this.unreadCount,
    required this.outboxCount,
    required this.onSelectPage,
    required this.onOpenOverlay,
    this.isDrawer = true,
  });

  final MondayPage currentPage;
  final String userName;
  final int unreadCount;
  final int outboxCount;
  final void Function(MondayPage page) onSelectPage;
  final VoidCallback onOpenOverlay;
  final bool isDrawer;

  @override
  State<MondaySidebar> createState() => _MondaySidebarState();
}

class _MondaySidebarState extends State<MondaySidebar> {
  bool _profileOpen = false;

  static const _group1 = [
    (MondayPage.dashboard, 'Dashboard', Icons.home_outlined),
    (MondayPage.insights, 'Insights', Icons.show_chart_rounded),
    (MondayPage.history, 'History', Icons.history),
    (MondayPage.dictation, 'Dictation', Icons.auto_fix_high_outlined),
    (MondayPage.agent, 'Agent', Icons.smart_toy_outlined),
    (MondayPage.apps, 'Apps', Icons.grid_view_outlined),
  ];

  static const _group2 = [
    (MondayPage.calendar, 'Calendar', Icons.calendar_today_outlined),
    (MondayPage.tasks, 'Tasks', Icons.check_box_outlined),
    (MondayPage.expenses, 'Expenses', Icons.account_balance_wallet_outlined),
    (MondayPage.notifications, 'Notifications', Icons.notifications_outlined),
    (MondayPage.notes, 'Notes & Files', Icons.sticky_note_2_outlined),
  ];

  static const _group3 = [
    (MondayPage.devices, 'Devices & Sync', Icons.sync),
    (MondayPage.diagnostics, 'Diagnostics', Icons.health_and_safety_outlined),
  ];

  String _initials(String raw) {
    final parts = raw.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty);
    final chars = parts.take(2).map((w) => w[0].toUpperCase()).join();
    return chars.isEmpty ? 'M' : chars;
  }

  void _pick(MondayPage page) {
    setState(() => _profileOpen = false);
    if (widget.isDrawer && Navigator.of(context).canPop()) {
      Navigator.of(context).pop();
    }
    widget.onSelectPage(page);
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final content = Container(
      width: 248,
      color: context.sidebarBg,
      child: SafeArea(
        child: Column(
          children: [
            // Brand header matching desktop `.brand-header`
            Container(
              padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
              decoration: BoxDecoration(
                border: Border(bottom: BorderSide(color: context.borderColor)),
              ),
              child: Row(
                children: [
                  Container(
                    width: 10,
                    height: 10,
                    decoration: BoxDecoration(
                      color: context.accentColor,
                      borderRadius: BorderRadius.circular(3),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'MONDAY',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 2.2,
                        color: cs.onSurface,
                      ),
                    ),
                  ),
                  if (widget.isDrawer)
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      tooltip: 'Close menu',
                      icon: Icon(Icons.close, size: 18, color: context.textMutedColor),
                      onPressed: () => Navigator.of(context).maybePop(),
                    ),
                ],
              ),
            ),

            // Grouped Navigation
            Expanded(
              child: ListView(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                children: [
                  ..._group1.map((item) => _NavRow(
                        label: item.$2,
                        icon: item.$3,
                        active: widget.currentPage == item.$1,
                        onTap: () => _pick(item.$1),
                      )),
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
                    child: Divider(color: context.borderColor),
                  ),
                  ..._group2.map((item) => _NavRow(
                        label: item.$2,
                        icon: item.$3,
                        active: widget.currentPage == item.$1,
                        badge: item.$1 == MondayPage.notifications &&
                                widget.unreadCount > 0
                            ? '${widget.unreadCount}'
                            : null,
                        onTap: () => _pick(item.$1),
                      )),
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
                    child: Divider(color: context.borderColor),
                  ),
                  ..._group3.map((item) => _NavRow(
                        label: item.$2,
                        icon: item.$3,
                        active: widget.currentPage == item.$1,
                        badge: item.$1 == MondayPage.devices &&
                                widget.outboxCount > 0
                            ? '${widget.outboxCount}'
                            : null,
                        onTap: () => _pick(item.$1),
                      )),
                ],
              ),
            ),

            // Profile Footer matching desktop `.sidebar-footer`
            Container(
              padding: const EdgeInsets.fromLTRB(10, 8, 10, 10),
              decoration: BoxDecoration(
                border: Border(top: BorderSide(color: context.borderColor)),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_profileOpen) ...[
                    _NavRow(
                      label: 'Settings',
                      icon: Icons.settings_outlined,
                      active: widget.currentPage == MondayPage.settings,
                      onTap: () => _pick(MondayPage.settings),
                    ),
                    _NavRow(
                      label: 'Dynamic Island & Bubble',
                      icon: Icons.layers_outlined,
                      active: false,
                      onTap: () {
                        setState(() => _profileOpen = false);
                        if (widget.isDrawer && Navigator.of(context).canPop()) {
                          Navigator.of(context).pop();
                        }
                        widget.onOpenOverlay();
                      },
                    ),
                    const SizedBox(height: 6),
                  ],
                  Material(
                    color: _profileOpen ? cs.surfaceContainerHigh : Colors.transparent,
                    borderRadius: BorderRadius.circular(10),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(10),
                      onTap: () => setState(() => _profileOpen = !_profileOpen),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 8,
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 28,
                              height: 28,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: context.accentSoftColor,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(
                                  color: context.accentColor.withValues(alpha: 0.4),
                                ),
                              ),
                              child: Text(
                                _initials(widget.userName),
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: context.accentColor,
                                ),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                widget.userName,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                            ),
                            Icon(
                              _profileOpen
                                  ? Icons.keyboard_arrow_up
                                  : Icons.keyboard_arrow_down,
                              size: 16,
                              color: context.textMutedColor,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );

    if (widget.isDrawer) {
      return Drawer(child: content);
    }
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border(right: BorderSide(color: context.borderColor)),
      ),
      child: content,
    );
  }
}

class _NavRow extends StatelessWidget {
  const _NavRow({
    required this.label,
    required this.icon,
    required this.active,
    required this.onTap,
    this.badge,
  });

  final String label;
  final IconData icon;
  final bool active;
  final VoidCallback onTap;
  final String? badge;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final radius = BorderRadius.circular(10);
    return Padding(
      padding: const EdgeInsets.only(bottom: 2),
      child: Material(
        color: active ? cs.surfaceContainerHigh : Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: radius,
          side: BorderSide(
            color: active ? context.borderColor : Colors.transparent,
          ),
        ),
        child: InkWell(
          borderRadius: radius,
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 9),
            child: Row(
              children: [
                Icon(
                  icon,
                  size: 18,
                  color: active ? cs.onSurface : context.textMutedColor,
                ),
                const SizedBox(width: 11),
                Expanded(
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: active ? FontWeight.w600 : FontWeight.w500,
                      color: active ? cs.onSurface : context.textMutedColor,
                    ),
                  ),
                ),
                if (badge != null)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(
                      color: context.accentSoftColor,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      badge!,
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w700,
                        color: context.accentColor,
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

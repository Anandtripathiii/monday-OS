import 'package:material_ui/material_ui.dart';

import '../theme/coral_tokens.dart';

/// Matches desktop `AnimatedHeading` (`.heading-title` + `.heading-sub`) sized for phones.
class DesktopPageHeading extends StatelessWidget {
  const DesktopPageHeading({
    super.key,
    required this.title,
    required this.subtitle,
    this.trailing,
  });

  final String title;
  final String subtitle;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w600,
                    letterSpacing: -0.4,
                    color: cs.onSurface,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  subtitle,
                  style: TextStyle(
                    fontSize: 12.5,
                    height: 1.35,
                    color: context.textMutedColor,
                  ),
                ),
              ],
            ),
          ),
          if (trailing != null) ...[
            const SizedBox(width: 10),
            trailing!,
          ],
        ],
      ),
    );
  }
}

/// Exact desktop `.sub-tile` subtle inset row with 1px hairline border.
class SubTile extends StatelessWidget {
  const SubTile({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
    this.onTap,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(10);
    return Material(
      color: context.subtleBg,
      shape: RoundedRectangleBorder(
        borderRadius: radius,
        side: BorderSide(color: context.borderColor),
      ),
      child: InkWell(
        borderRadius: radius,
        onTap: onTap,
        child: Padding(padding: padding, child: child),
      ),
    );
  }
}

/// Signature desktop `.coral-dot-line` accent indicator.
class CoralDotLine extends StatelessWidget {
  const CoralDotLine({super.key, this.width = 34});
  final double width;

  @override
  Widget build(BuildContext context) {
    final color = context.accentColor;
    final count = (width / 7).floor().clamp(3, 12);
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: List.generate(
        count,
        (i) => Container(
          width: 3,
          height: 3,
          margin: EdgeInsets.only(right: i == count - 1 ? 0 : 4),
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
      ),
    );
  }
}

/// Exact desktop `.app-store-mark` rounded square plate with real PNG logos where bundled.
class AppStorePlate extends StatelessWidget {
  const AppStorePlate({
    super.key,
    required this.id,
    required this.name,
    this.size = 36,
  });

  final String id;
  final String name;
  final double size;

  static const Map<String, String> _pngMarks = {
    'google_drive': 'assets/marks/drive.png',
    'drive': 'assets/marks/drive.png',
    'slack': 'assets/marks/slack.png',
    'grok_bot': 'assets/marks/grok.png',
    'grok': 'assets/marks/grok.png',
    'manus': 'assets/marks/manus.png',
    'circleback': 'assets/marks/circleback.png',
  };

  @override
  Widget build(BuildContext context) {
    final asset = _pngMarks[id];
    final hasAsset = asset != null;
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: hasAsset ? CoralTokens.textPrimaryDark : context.accentSoftColor,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: context.borderColor),
      ),
      alignment: Alignment.center,
      child: hasAsset
          ? ClipRRect(
              borderRadius: BorderRadius.circular(7),
              child: Image.asset(
                asset,
                width: size * 0.62,
                height: size * 0.62,
                fit: BoxFit.contain,
                errorBuilder: (_, _, _) => Text(
                  name.isNotEmpty ? name[0].toUpperCase() : '?',
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: size * 0.4,
                    color: context.accentColor,
                  ),
                ),
              ),
            )
          : Text(
              name.isNotEmpty ? name[0].toUpperCase() : '?',
              style: TextStyle(
                fontWeight: FontWeight.w700,
                fontSize: size * 0.4,
                color: context.accentColor,
              ),
            ),
    );
  }
}

class StatusPill extends StatelessWidget {
  const StatusPill({
    super.key,
    required this.label,
    required this.ok,
    this.warn = false,
    this.neutral = false,
  });

  final String label;
  final bool ok;
  final bool warn;
  final bool neutral;

  @override
  Widget build(BuildContext context) {
    final Color fg;
    final Color bg;
    final Color bd;
    if (neutral) {
      fg = context.textMutedColor;
      bg = context.subtleBg;
      bd = context.borderColor;
    } else if (ok) {
      fg = context.successColor;
      bg = fg.withValues(alpha: 0.12);
      bd = fg.withValues(alpha: 0.35);
    } else if (warn) {
      fg = context.accentTextColor;
      bg = context.accentSoftColor;
      bd = context.accentColor.withValues(alpha: 0.38);
    } else {
      fg = context.dangerColor;
      bg = context.dangerSoftColor;
      bd = fg.withValues(alpha: 0.40);
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: bd),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 10.5,
          fontWeight: FontWeight.w600,
          color: fg,
        ),
      ),
    );
  }
}

class SectionHeader extends StatelessWidget {
  const SectionHeader({
    super.key,
    required this.title,
    this.trailing,
  });

  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8, top: 2),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w600,
                    fontSize: 14,
                  ),
            ),
          ),
          ?trailing,
        ],
      ),
    );
  }
}

/// Flat desktop KPI card sized cleanly for phones (tabular `.mono` figures).
class MetricTile extends StatelessWidget {
  const MetricTile({
    super.key,
    required this.icon,
    required this.label,
    required this.value,
    this.caption,
    this.accentIcon = false,
    this.onTap,
  });

  final IconData icon;
  final String label;
  final String value;
  final String? caption;
  final bool accentIcon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      label.toUpperCase(),
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w600,
                        letterSpacing: 0.6,
                        color: context.textMutedColor,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  Icon(
                    icon,
                    size: 15,
                    color: accentIcon
                        ? context.accentColor
                        : context.textMutedColor,
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                value,
                style: context.monoStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w700,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              if (caption != null) ...[
                const SizedBox(height: 4),
                Text(
                  caption!,
                  style: TextStyle(
                    fontSize: 11.5,
                    color: context.textMutedColor,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class EmptyStateCard extends StatelessWidget {
  const EmptyStateCard({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 24),
        child: Column(
          children: [
            Icon(icon, size: 30, color: context.textMutedColor),
            const SizedBox(height: 8),
            Text(
              title,
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 4),
            Text(
              subtitle,
              style: TextStyle(fontSize: 12, color: context.textMutedColor),
              textAlign: TextAlign.center,
            ),
            if (actionLabel != null && onAction != null) ...[
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: onAction,
                icon: const Icon(Icons.add, size: 16),
                label: Text(actionLabel!),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

Future<bool> showConfirmDeleteDialog(
  BuildContext context, {
  required String title,
  required String message,
}) async {
  final res = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: Text(message),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(false),
          child: const Text('Cancel'),
        ),
        FilledButton(
          style: FilledButton.styleFrom(
            backgroundColor: context.dangerColor,
            foregroundColor: Colors.white,
          ),
          onPressed: () => Navigator.of(ctx).pop(true),
          child: const Text('Delete'),
        ),
      ],
    ),
  );
  return res ?? false;
}

String formatEpochTime(int epochMs) {
  if (epochMs <= 0) return 'Never';
  final dt = DateTime.fromMillisecondsSinceEpoch(epochMs).toLocal();
  final diff = DateTime.now().difference(dt);
  if (diff.inSeconds < 60) return 'Just now';
  if (diff.inMinutes < 60) return '${diff.inMinutes}m ago';
  if (diff.inHours < 24) return '${diff.inHours}h ago';
  return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
}

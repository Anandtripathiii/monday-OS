import 'package:material_ui/material_ui.dart';

import '../theme/coral_tokens.dart';

enum OrbVisualState {
  standby,
  listening,
  thinking,
  speaking,
  executing,
  error,
}

class MondayOrb extends StatefulWidget {
  const MondayOrb({
    super.key,
    this.state = OrbVisualState.standby,
    this.size = 112,
    this.reducedMotion = false,
    this.onTap,
  });

  final OrbVisualState state;
  final double size;
  final bool reducedMotion;
  final VoidCallback? onTap;

  @override
  State<MondayOrb> createState() => _MondayOrbState();
}

class _MondayOrbState extends State<MondayOrb>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 750),
  );

  @override
  void initState() {
    super.initState();
    _syncAnimation();
  }

  @override
  void didUpdateWidget(covariant MondayOrb oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.state != widget.state ||
        oldWidget.reducedMotion != widget.reducedMotion) {
      _syncAnimation();
    }
  }

  void _syncAnimation() {
    final active =
        widget.state != OrbVisualState.standby && !widget.reducedMotion;
    if (active) {
      if (!_controller.isAnimating) {
        _controller.repeat(reverse: true);
      }
    } else {
      _controller.stop();
      _controller.value = 0.5;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final disableAnim =
        widget.reducedMotion || MediaQuery.disableAnimationsOf(context);
    final ringColor = switch (widget.state) {
      OrbVisualState.error => CoralTokens.danger,
      OrbVisualState.standby => CoralTokens.coralRed.withValues(alpha: 0.7),
      _ => CoralTokens.coralRed,
    };

    return GestureDetector(
      onTap: widget.onTap,
      child: SizedBox(
        width: widget.size,
        height: widget.size,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            final active =
                widget.state != OrbVisualState.standby && !disableAnim;
            final pulse = active
                ? 0.94 + Curves.easeInOut.transform(_controller.value) * 0.12
                : 1.0;
            return CustomPaint(
              painter: _OrbPainter(ringColor: ringColor, pulse: pulse),
            );
          },
        ),
      ),
    );
  }
}

class _OrbPainter extends CustomPainter {
  const _OrbPainter({required this.ringColor, required this.pulse});

  final Color ringColor;
  final double pulse;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.shortestSide / 2) * 0.78 * pulse;

    final glowPaint = Paint()
      ..shader = RadialGradient(
        colors: [
          ringColor.withValues(alpha: 0.36),
          ringColor.withValues(alpha: 0.0),
        ],
      ).createShader(Rect.fromCircle(center: center, radius: radius * 1.35));
    canvas.drawCircle(center, radius * 1.35, glowPaint);

    final ringPaint = Paint()
      ..color = ringColor
      ..style = PaintingStyle.stroke
      ..strokeWidth = (size.shortestSide * 0.065).clamp(3.0, 10.0);
    canvas.drawCircle(center, radius, ringPaint);

    final corePaint = Paint()..color = ringColor.withValues(alpha: 0.16);
    canvas.drawCircle(center, radius * 0.68, corePaint);
  }

  @override
  bool shouldRepaint(covariant _OrbPainter oldDelegate) =>
      oldDelegate.ringColor != ringColor || oldDelegate.pulse != pulse;
}

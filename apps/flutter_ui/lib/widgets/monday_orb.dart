import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../theme/coral_tokens.dart';

enum OrbVisualState {
  standby,
  listening,
  thinking,
  speaking,
  executing,
  error,
  disabled,
}

/// Nothing Hardware Glyph-inspired monochrome + Coral Red concentric sphere,
/// matching `apps/desktop/src/components/AIVoiceOrb.tsx`.
class MondayOrb extends StatefulWidget {
  const MondayOrb({
    super.key,
    this.state = OrbVisualState.standby,
    this.size = 96,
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
    duration: const Duration(milliseconds: 2400),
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
    final active = widget.state != OrbVisualState.standby &&
        widget.state != OrbVisualState.disabled &&
        !widget.reducedMotion;
    if (active) {
      if (!_controller.isAnimating) {
        _controller.repeat();
      }
    } else {
      _controller.stop();
      _controller.value = 0.0;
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
    final accent = context.accentColor;

    return GestureDetector(
      onTap: widget.onTap,
      child: SizedBox(
        width: widget.size,
        height: widget.size,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            final t = disableAnim ? 0.0 : _controller.value * math.pi * 2;
            return CustomPaint(
              painter: _GlyphOrbPainter(
                state: widget.state,
                accent: accent,
                time: t,
              ),
            );
          },
        ),
      ),
    );
  }
}

class _GlyphOrbPainter extends CustomPainter {
  const _GlyphOrbPainter({
    required this.state,
    required this.accent,
    required this.time,
  });

  final OrbVisualState state;
  final Color accent;
  final double time;

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.shortestSide;
    final c = Offset(size.width / 2, size.height / 2);
    final r = s * 0.38;
    const ink = CoralTokens.notchInk;
    final chassisR = r * 1.14;
    final isAlert = state == OrbVisualState.listening || state == OrbVisualState.error;
    final borderColor = isAlert ? accent : CoralTokens.notchRingIdle;

    // 1. Matte black hardware chassis sphere
    canvas.drawCircle(c, chassisR, Paint()..color = CoralTokens.notchBlack);
    canvas.drawCircle(
      c,
      chassisR,
      Paint()
        ..color = borderColor
        ..style = PaintingStyle.stroke
        ..strokeWidth = math.max(1.0, s * 0.015),
    );

    // 2. Micro-dot matrix lattice inside core
    if (s >= 34) {
      final rings = s >= 78 ? 4 : 2;
      for (var ring = 1; ring <= rings; ring++) {
        final rr = (r * 0.80 * ring) / rings;
        final cnt = math.max(6, (8 * (ring / rings) * 1.6).round());
        final spin = ring.isEven ? time * 0.25 : -time * 0.20;
        for (var i = 0; i < cnt; i++) {
          final ang = (i / cnt) * math.pi * 2 + spin;
          final dotR = math.max(0.8, (s / 112) * 1.25);
          final alpha = state == OrbVisualState.disabled ? 0.14 : 0.24 + (ring * 0.06);
          final dotColor = (state == OrbVisualState.listening && ring == 1 && i.isEven)
              ? accent
              : ink.withValues(alpha: alpha.clamp(0.12, 0.72));
          canvas.drawCircle(
            Offset(c.dx + math.cos(ang) * rr, c.dy + math.sin(ang) * rr),
            dotR,
            Paint()..color = dotColor,
          );
        }
      }
    }

    // 3. Concentric segmented Hardware Glyph LED arcs
    final arcs = switch (state) {
      OrbVisualState.disabled => [
          (r: 0.94, a0: 0.0, span: math.pi * 1.9, col: ink.withValues(alpha: 0.16), w: 1.4),
        ],
      OrbVisualState.thinking || OrbVisualState.executing => [
          (r: 0.96, a0: time * 2.0, span: math.pi * 0.72, col: ink, w: 2.2),
          (r: 0.96, a0: time * 2.0 + math.pi, span: math.pi * 0.55, col: accent, w: 2.2),
          (r: 0.72, a0: -time * 1.5, span: math.pi * 0.80, col: ink.withValues(alpha: 0.45), w: 1.5),
        ],
      OrbVisualState.speaking => [
          (r: 0.96, a0: -0.4 + math.sin(time * 2) * 0.25, span: math.pi * 0.62, col: ink, w: 2.3),
          (r: 0.96, a0: math.pi - 0.4 + math.sin(time * 2) * 0.25, span: math.pi * 0.62, col: ink, w: 2.3),
          (r: 0.76, a0: time, span: math.pi * 0.70, col: accent, w: 1.8),
        ],
      OrbVisualState.listening => [
          (r: 0.96, a0: -math.pi * 0.5 + time, span: math.pi * 0.85, col: accent, w: 2.5),
          (r: 0.96, a0: math.pi * 0.5 + time, span: math.pi * 0.70, col: ink, w: 2.2),
          (r: 0.74, a0: -time, span: math.pi * 0.75, col: ink.withValues(alpha: 0.50), w: 1.6),
        ],
      OrbVisualState.error => [
          (r: 0.96, a0: 0.0, span: math.pi * 0.80, col: accent, w: 2.4),
          (r: 0.96, a0: math.pi, span: math.pi * 0.80, col: accent, w: 2.4),
        ],
      OrbVisualState.standby => [
          (r: 0.94, a0: -0.5, span: math.pi * 0.42, col: ink.withValues(alpha: 0.58), w: 1.8),
          (r: 0.94, a0: math.pi - 0.5, span: math.pi * 0.42, col: ink.withValues(alpha: 0.34), w: 1.8),
        ],
    };

    for (final a in arcs) {
      final stroke = math.max(1.2, (s / 96) * a.w);
      final arcRect = Rect.fromCircle(center: c, radius: r * a.r);
      canvas.drawArc(
        arcRect,
        a.a0,
        a.span,
        false,
        Paint()
          ..color = a.col
          ..style = PaintingStyle.stroke
          ..strokeWidth = stroke
          ..strokeCap = StrokeCap.round,
      );
    }

    // 4. Center aperture dot
    final dotR = math.max(2.6, s * 0.055);
    canvas.drawCircle(
      c,
      dotR,
      Paint()
        ..color = isAlert
            ? accent
            : (state == OrbVisualState.disabled ? ink.withValues(alpha: 0.22) : ink),
    );
  }

  @override
  bool shouldRepaint(covariant _GlyphOrbPainter oldDelegate) =>
      oldDelegate.state != state ||
      oldDelegate.accent != accent ||
      oldDelegate.time != time;
}

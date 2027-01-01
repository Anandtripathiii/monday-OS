import 'package:material_ui/material_ui.dart';

/// Exact Coral Black & Coral Red palette synced with `apps/desktop/src/design/tokens.css`.
class CoralTokens {
  CoralTokens._();

  // Dark theme (Desktop tokens.css [data-theme="dark"])
  static const Color bgDark = Color(0xFF0B0909);
  static const Color sidebarDark = Color(0xFF100D0D);
  static const Color surfaceDark = Color(0xFF171313);
  static const Color elevatedDark = Color(0xFF201A1A);
  static const Color borderDark = Color(0x14FFEBE6); // rgba(255,235,230,0.08)
  static const Color borderStrongDark = Color(0x29FFEBE6); // 0.16
  static const Color surfaceSubtleDark = Color(0x06FFEBE6); // 0.025
  static const Color trackMutedDark = Color(0x1AFFEBE6); // 0.10
  static const Color textPrimaryDark = Color(0xFFF6F1EF);
  static const Color textSecondaryDark = Color(0xFFA39A97);
  static const Color textFaintDark = Color(0xFF8C827F);

  static const Color coralRed = Color(0xFFFF5A4F);
  static const Color coralRedHover = Color(0xFFFF6E64);
  static const Color coralRedPressed = Color(0xFFE94B41);
  static const Color coralTextDark = Color(0xFFFF7A6E);
  static const Color coralSoftDark = Color(0x24FF5A4F); // 0.14
  static const Color onAccentDark = Color(0xFF1A0908);
  static const Color focusDark = Color(0xFFFFC9C2);
  static const Color switchOffDark = Color(0xFF2A2222);

  static const Color successDark = Color(0xFF3DDC84);
  static const Color dangerDark = Color(0xFFE11D48);
  static const Color dangerTextDark = Color(0xFFFF8599);
  static const Color dangerSoftDark = Color(0x24E11D48);
  static const Color warningDark = Color(0xFFFF7A6E);

  // Light theme (Desktop tokens.css [data-theme="light"])
  static const Color bgLight = Color(0xFFFBF7F6);
  static const Color sidebarLight = Color(0xFFF3ECEA);
  static const Color surfaceLight = Color(0xFFFFFFFF);
  static const Color elevatedLight = Color(0xFFF6EFED);
  static const Color borderLight = Color(0x1A3C140F); // rgba(60,20,15,0.10)
  static const Color borderStrongLight = Color(0x333C140F); // 0.20
  static const Color surfaceSubtleLight = Color(0x063C140F); // 0.025
  static const Color trackMutedLight = Color(0x1A3C140F); // 0.10
  static const Color textPrimaryLight = Color(0xFF1E1514);
  static const Color textSecondaryLight = Color(0xFF7A6C69);

  static const Color coralRedLight = Color(0xFFD23B32);
  static const Color coralRedLightPressed = Color(0xFFBC2F27);
  static const Color coralTextLight = Color(0xFFB3261E);
  static const Color coralSoftLight = Color(0x1AD23B32); // 0.10

  static const Color successLight = Color(0xFF15803D);
  static const Color dangerLight = Color(0xFFBE123C);
  static const Color dangerSoftLight = Color(0x1ABE123C);

  // Hardware Notch / Orb tokens (always pure black chassis)
  static const Color notchBlack = Color(0xFF000000);
  static const Color notchInk = Color(0xFFF6F1EF);
  static const Color notchRingIdle = Color(0x38FFEBE6); // 0.22

  // Legacy convenience aliases so existing widgets stay clean
  static const Color coralSoft = coralSoftDark;
  static const Color success = successDark;
  static const Color warning = warningDark;
  static const Color danger = dangerDark;

  static ThemeData darkTheme() {
    const scheme = ColorScheme.dark(
      primary: coralRed,
      onPrimary: onAccentDark,
      primaryContainer: coralSoftDark,
      onPrimaryContainer: coralTextDark,
      secondary: coralRedPressed,
      onSecondary: onAccentDark,
      surface: surfaceDark,
      onSurface: textPrimaryDark,
      surfaceContainerLowest: bgDark,
      surfaceContainerLow: sidebarDark,
      surfaceContainer: surfaceDark,
      surfaceContainerHigh: elevatedDark,
      surfaceContainerHighest: elevatedDark,
      onSurfaceVariant: textSecondaryDark,
      outline: borderDark,
      outlineVariant: borderStrongDark,
      error: dangerDark,
      onError: Colors.white,
    );
    return _buildTheme(
      scheme: scheme,
      brightness: Brightness.dark,
      bg: bgDark,
      sidebar: sidebarDark,
      surface: surfaceDark,
      raised: elevatedDark,
      border: borderDark,
      borderStrong: borderStrongDark,
      text: textPrimaryDark,
      textMuted: textSecondaryDark,
      accent: coralRed,
      onAccent: onAccentDark,
      accentSoft: coralSoftDark,
      focus: focusDark,
      switchOff: switchOffDark,
    );
  }

  static ThemeData lightTheme() {
    const scheme = ColorScheme.light(
      primary: coralRedLight,
      onPrimary: Colors.white,
      primaryContainer: coralSoftLight,
      onPrimaryContainer: coralTextLight,
      secondary: coralRedLightPressed,
      onSecondary: Colors.white,
      surface: surfaceLight,
      onSurface: textPrimaryLight,
      surfaceContainerLowest: bgLight,
      surfaceContainerLow: sidebarLight,
      surfaceContainer: surfaceLight,
      surfaceContainerHigh: elevatedLight,
      surfaceContainerHighest: elevatedLight,
      onSurfaceVariant: textSecondaryLight,
      outline: borderLight,
      outlineVariant: borderStrongLight,
      error: dangerLight,
      onError: Colors.white,
    );
    return _buildTheme(
      scheme: scheme,
      brightness: Brightness.light,
      bg: bgLight,
      sidebar: sidebarLight,
      surface: surfaceLight,
      raised: elevatedLight,
      border: borderLight,
      borderStrong: borderStrongLight,
      text: textPrimaryLight,
      textMuted: textSecondaryLight,
      accent: coralRedLight,
      onAccent: Colors.white,
      accentSoft: coralSoftLight,
      focus: coralTextLight,
      switchOff: borderStrongLight,
    );
  }

  static ThemeData _buildTheme({
    required ColorScheme scheme,
    required Brightness brightness,
    required Color bg,
    required Color sidebar,
    required Color surface,
    required Color raised,
    required Color border,
    required Color borderStrong,
    required Color text,
    required Color textMuted,
    required Color accent,
    required Color onAccent,
    required Color accentSoft,
    required Color focus,
    required Color switchOff,
  }) {
    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: bg,
      canvasColor: sidebar,
      appBarTheme: AppBarTheme(
        backgroundColor: sidebar,
        foregroundColor: text,
        elevation: 0,
        scrolledUnderElevation: 0,
        surfaceTintColor: Colors.transparent,
        centerTitle: false,
        titleTextStyle: TextStyle(
          color: text,
          fontSize: 16,
          fontWeight: FontWeight.w600,
          letterSpacing: -0.2,
        ),
        shape: Border(bottom: BorderSide(color: border)),
      ),
      drawerTheme: DrawerThemeData(
        backgroundColor: sidebar,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.zero,
          side: BorderSide(color: border),
        ),
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        shadowColor: Colors.transparent,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: border),
        ),
        margin: EdgeInsets.zero,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: borderStrong),
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: const BorderRadius.vertical(top: Radius.circular(16)),
          side: BorderSide(color: border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: surface,
        hintStyle: TextStyle(color: textMuted, fontSize: 13.5),
        labelStyle: TextStyle(color: textMuted, fontSize: 13),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: focus, width: 1.4),
        ),
        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 11),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: accent,
          foregroundColor: onAccent,
          elevation: 0,
          shadowColor: Colors.transparent,
          textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          backgroundColor: surface,
          foregroundColor: text,
          elevation: 0,
          side: BorderSide(color: border),
          textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: accent,
          textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: surface,
        selectedColor: accentSoft,
        side: BorderSide(color: border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        labelStyle: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500, color: text),
        secondaryLabelStyle: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: accent),
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: const WidgetStatePropertyAll(Colors.white),
        trackColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected) ? accent : switchOff,
        ),
        trackOutlineColor: const WidgetStatePropertyAll(Colors.transparent),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: sidebar,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        height: 64,
        indicatorColor: raised,
        indicatorShape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(color: border),
        ),
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 11,
            fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
            color: selected ? text : textMuted,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(size: 20, color: selected ? accent : textMuted);
        }),
      ),
      dividerTheme: DividerThemeData(color: border, thickness: 1, space: 1),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: raised,
        contentTextStyle: TextStyle(color: text, fontSize: 13),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(color: borderStrong),
        ),
        behavior: SnackBarBehavior.floating,
      ),
      listTileTheme: ListTileThemeData(
        iconColor: textMuted,
        textColor: text,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
      ),
    );
  }
}

/// Helper text styles matching desktop `.mono` tabular numerals & `.heading-title`.
extension MondayThemeExt on BuildContext {
  bool get isDarkMode => Theme.of(this).brightness == Brightness.dark;
  Color get sidebarBg =>
      isDarkMode ? CoralTokens.sidebarDark : CoralTokens.sidebarLight;
  Color get subtleBg =>
      isDarkMode ? CoralTokens.surfaceSubtleDark : CoralTokens.surfaceSubtleLight;
  Color get borderColor =>
      isDarkMode ? CoralTokens.borderDark : CoralTokens.borderLight;
  Color get borderStrongColor =>
      isDarkMode ? CoralTokens.borderStrongDark : CoralTokens.borderStrongLight;
  Color get trackMutedColor =>
      isDarkMode ? CoralTokens.trackMutedDark : CoralTokens.trackMutedLight;
  Color get accentColor =>
      isDarkMode ? CoralTokens.coralRed : CoralTokens.coralRedLight;
  Color get accentSoftColor =>
      isDarkMode ? CoralTokens.coralSoftDark : CoralTokens.coralSoftLight;
  Color get accentTextColor =>
      isDarkMode ? CoralTokens.coralTextDark : CoralTokens.coralTextLight;
  Color get successColor =>
      isDarkMode ? CoralTokens.successDark : CoralTokens.successLight;
  Color get dangerColor =>
      isDarkMode ? CoralTokens.dangerDark : CoralTokens.dangerLight;
  Color get dangerSoftColor =>
      isDarkMode ? CoralTokens.dangerSoftDark : CoralTokens.dangerSoftLight;
  Color get textMutedColor =>
      isDarkMode ? CoralTokens.textSecondaryDark : CoralTokens.textSecondaryLight;
  Color get textFaintColor =>
      isDarkMode ? CoralTokens.textFaintDark : CoralTokens.textSecondaryLight;

  TextStyle monoStyle({
    double fontSize = 13,
    FontWeight fontWeight = FontWeight.w500,
    Color? color,
  }) =>
      TextStyle(
        fontFamily: 'monospace',
        fontSize: fontSize,
        fontWeight: fontWeight,
        color: color ?? Theme.of(this).colorScheme.onSurface,
        fontFeatures: const [FontFeature.tabularFigures()],
      );
}

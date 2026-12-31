import 'package:material_ui/material_ui.dart';

/// Matches PC `design/tokens.css` and Android `CoralTokens.kt`.
class CoralTokens {
  CoralTokens._();

  // Dark theme (Coral Black & Coral Red)
  static const Color bgDark = Color(0xFF0B0909);
  static const Color surfaceDark = Color(0xFF141010);
  static const Color elevatedDark = Color(0xFF1D1717);
  static const Color borderDark = Color(0x24FFFFFF);
  static const Color textPrimaryDark = Color(0xFFF5EFEF);
  static const Color textSecondaryDark = Color(0xFFB5AAAA);

  // Light theme
  static const Color bgLight = Color(0xFFF7F5F5);
  static const Color surfaceLight = Color(0xFFFFFFFF);
  static const Color elevatedLight = Color(0xFFF0ECEC);
  static const Color borderLight = Color(0x1F0B0909);
  static const Color textPrimaryLight = Color(0xFF111010);
  static const Color textSecondaryLight = Color(0xFF5D5656);

  // Brand accents
  static const Color coralRed = Color(0xFFFF5A4F);
  static const Color coralRedPressed = Color(0xFFE0483E);
  static const Color coralSoft = Color(0x26FF5A4F);
  static const Color success = Color(0xFF34D399);
  static const Color warning = Color(0xFFFBBF24);
  static const Color danger = Color(0xFFEF4444);

  static ThemeData darkTheme() {
    final scheme = ColorScheme.dark(
      primary: coralRed,
      onPrimary: Colors.white,
      primaryContainer: coralSoft,
      onPrimaryContainer: coralRed,
      secondary: coralRedPressed,
      onSecondary: Colors.white,
      surface: surfaceDark,
      onSurface: textPrimaryDark,
      surfaceContainerHighest: elevatedDark,
      onSurfaceVariant: textSecondaryDark,
      outline: borderDark,
      error: danger,
      onError: Colors.white,
    );
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      colorScheme: scheme,
      scaffoldBackgroundColor: bgDark,
      appBarTheme: const AppBarTheme(
        backgroundColor: bgDark,
        foregroundColor: textPrimaryDark,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: surfaceDark,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: borderDark),
        ),
        margin: EdgeInsets.zero,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: elevatedDark,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: borderDark),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: borderDark),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: coralRed, width: 1.4),
        ),
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surfaceDark,
        indicatorColor: coralSoft,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 11,
            fontWeight: selected ? FontWeight.w600 : FontWeight.w400,
            color: selected ? textPrimaryDark : textSecondaryDark,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(color: selected ? coralRed : textSecondaryDark);
        }),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: coralRed,
          foregroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: textPrimaryDark,
          side: const BorderSide(color: borderDark),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        ),
      ),
      dividerTheme: const DividerThemeData(color: borderDark, thickness: 1),
    );
  }

  static ThemeData lightTheme() {
    final scheme = ColorScheme.light(
      primary: coralRed,
      onPrimary: Colors.white,
      primaryContainer: coralSoft,
      onPrimaryContainer: coralRedPressed,
      secondary: coralRedPressed,
      onSecondary: Colors.white,
      surface: surfaceLight,
      onSurface: textPrimaryLight,
      surfaceContainerHighest: elevatedLight,
      onSurfaceVariant: textSecondaryLight,
      outline: borderLight,
      error: danger,
      onError: Colors.white,
    );
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      colorScheme: scheme,
      scaffoldBackgroundColor: bgLight,
      appBarTheme: const AppBarTheme(
        backgroundColor: bgLight,
        foregroundColor: textPrimaryLight,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: surfaceLight,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: borderLight),
        ),
        margin: EdgeInsets.zero,
      ),
      dividerTheme: const DividerThemeData(color: borderLight, thickness: 1),
    );
  }
}

package ai.monday.assistant.core.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val DarkScheme = darkColorScheme(
    primary = CoralTokens.CoralRed,
    onPrimary = Color.White,
    secondary = CoralTokens.CoralSoft,
    onSecondary = CoralTokens.TextPrimaryDark,
    background = CoralTokens.BgDark,
    onBackground = CoralTokens.TextPrimaryDark,
    surface = CoralTokens.SurfaceDark,
    onSurface = CoralTokens.TextPrimaryDark,
    surfaceVariant = CoralTokens.ElevatedDark,
    onSurfaceVariant = CoralTokens.TextSecondaryDark,
    outline = CoralTokens.BorderDark,
    error = CoralTokens.Danger,
)

private val LightScheme = lightColorScheme(
    primary = CoralTokens.CoralRed,
    onPrimary = Color.White,
    secondary = CoralTokens.CoralSoft,
    onSecondary = CoralTokens.TextPrimaryLight,
    background = CoralTokens.BgLight,
    onBackground = CoralTokens.TextPrimaryLight,
    surface = CoralTokens.SurfaceLight,
    onSurface = CoralTokens.TextPrimaryLight,
    surfaceVariant = CoralTokens.ElevatedLight,
    onSurfaceVariant = CoralTokens.TextSecondaryLight,
    outline = CoralTokens.BorderLight,
    error = CoralTokens.Danger,
)

@Composable
fun MondayTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkScheme else LightScheme,
        content = content,
    )
}

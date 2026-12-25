package ai.monday.assistant.core.ui.theme

import androidx.compose.ui.graphics.Color

object CoralTokens {
    // Dark theme (Coral Black & Coral Red — matches PC design/tokens.css)
    val BgDark = Color(0xFF0B0909)
    val SurfaceDark = Color(0xFF141010)
    val ElevatedDark = Color(0xFF1D1717)
    val BorderDark = Color(0x24FFFFFF)
    val TextPrimaryDark = Color(0xFFF5EFEF)
    val TextSecondaryDark = Color(0xFFB5AAAA)

    // Light theme
    val BgLight = Color(0xFFF7F5F5)
    val SurfaceLight = Color(0xFFFFFFFF)
    val ElevatedLight = Color(0xFFF0ECEC)
    val BorderLight = Color(0x1F0B0909)
    val TextPrimaryLight = Color(0xFF111010)
    val TextSecondaryLight = Color(0xFF5D5656)

    // Brand accents
    val CoralRed = Color(0xFFFF5A4F)
    val CoralRedPressed = Color(0xFFE0483E)
    val CoralSoft = Color(0x26FF5A4F)
    val Success = Color(0xFF34D399)
    val Warning = Color(0xFFFBBF24)
    val Danger = Color(0xFFEF4444)
}

object MondayMotion {
    const val GROW_MS = 340
    const val SHRINK_MS = 260
    const val CONTENT_FADE_MS = 140
    const val POST_SESSION_HOLD_MS = 1500L
}

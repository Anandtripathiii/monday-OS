package ai.monday.assistant.core.ui.components

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import ai.monday.assistant.core.ui.theme.CoralTokens

enum class OrbVisualState {
    STANDBY,
    LISTENING,
    THINKING,
    SPEAKING,
    EXECUTING,
    ERROR,
}

@Composable
fun MondayOrb(
    state: OrbVisualState,
    audioLevel: Float = 0f,
    size: Dp = 112.dp,
    reducedMotion: Boolean = false,
    onClick: (() -> Unit)? = null,
) {
    val active = state != OrbVisualState.STANDBY && !reducedMotion
    val pulse by if (active) {
        rememberInfiniteTransition(label = "orb").animateFloat(
            initialValue = 0.94f,
            targetValue = 1.06f,
            animationSpec = infiniteRepeatable(
                animation = tween(750, easing = FastOutSlowInEasing),
                repeatMode = RepeatMode.Reverse,
            ),
            label = "pulse",
        )
    } else {
        remember { androidx.compose.runtime.mutableFloatStateOf(1f) }
    }

    val ampScale by animateFloatAsState(
        targetValue = 1f + (audioLevel.coerceIn(0f, 1f) * 0.22f),
        animationSpec = spring(dampingRatio = 0.7f, stiffness = 420f),
        label = "amp",
    )

    val ringColor = when (state) {
        OrbVisualState.ERROR -> CoralTokens.Danger
        OrbVisualState.STANDBY -> CoralTokens.CoralRed.copy(alpha = 0.65f)
        else -> CoralTokens.CoralRed
    }

    Canvas(
        modifier = Modifier
            .size(size)
            .then(
                if (onClick != null) {
                    Modifier.clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                        onClick = onClick,
                    )
                } else {
                    Modifier
                }
            )
    ) {
        val r = (this.size.minDimension / 2f) * 0.78f * pulse * ampScale
        val c = Offset(this.size.width / 2f, this.size.height / 2f)

        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(ringColor.copy(alpha = 0.36f), Color.Transparent),
                center = c,
                radius = r * 1.35f,
            ),
            radius = r * 1.35f,
            center = c,
        )
        drawCircle(
            color = ringColor,
            radius = r,
            center = c,
            style = Stroke(width = (this.size.minDimension * 0.065f).coerceAtLeast(3f)),
        )
        drawCircle(
            color = ringColor.copy(alpha = 0.16f),
            radius = r * 0.68f,
            center = c,
        )
    }
}

package ai.monday.assistant.service.overlay

import android.animation.ValueAnimator
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.hardware.input.InputManager
import android.os.Build
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.animation.PathInterpolator
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.abs

enum class IslandState {
    REST,
    LISTENING,
    ANSWER,
    CONFIRM,
}

/**
 * Shared overlay engine driving both the camera-cutout Dynamic Island and the 48dp Floating Quick Bubble.
 * Uses TYPE_ACCESSIBILITY_OVERLAY when available (trusted) or TYPE_APPLICATION_OVERLAY (alpha <= 0.8f
 * when pass-through on Android 12+), and LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS per Android docs.
 */
class MondayOverlayEngine(
    private val context: Context,
    private val useAccessibilityType: Boolean = false,
    private val onOpenApp: () -> Unit = {},
    private val onBubbleHoldTalk: () -> Unit = {},
) {
    private val wm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private var islandView: LinearLayout? = null
    private var islandLabel: TextView? = null
    private var islandParams: WindowManager.LayoutParams? = null
    private var bubbleView: TextView? = null
    private var bubbleParams: WindowManager.LayoutParams? = null
    private var state = IslandState.REST
    private var animator: ValueAnimator? = null

    private val growEase = PathInterpolator(0.16f, 1f, 0.3f, 1f)
    private val shrinkEase = PathInterpolator(0.65f, 0f, 0.35f, 1f)

    private fun windowType(): Int {
        return if (useAccessibilityType) {
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY
        } else {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        }
    }

    private fun safePassThroughAlpha(): Float {
        if (useAccessibilityType) return 1f
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val im = context.getSystemService(InputManager::class.java)
            if (im != null) return im.maximumObscuringOpacityForTouch.coerceAtMost(0.8f)
        }
        return 0.8f
    }

    fun attach() {
        if (!useAccessibilityType && !Settings.canDrawOverlays(context)) return
        attachIsland()
        attachBubble()
    }

    private fun attachIsland() {
        if (islandView != null) return
        val anchor = CutoutHelper.resolveTopCutout(context)
        val density = context.resources.displayMetrics.density
        val bg = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = 999f
            setColor(Color.BLACK)
            setStroke((1 * density).toInt(), Color.parseColor("#33FF5A4F"))
        }
        val label = TextView(context).apply {
            text = ""
            textSize = 13f
            setTextColor(Color.WHITE)
            alpha = 0f
            setPadding((14 * density).toInt(), 0, (14 * density).toInt(), 0)
        }
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            background = bg
            addView(label)
            setOnClickListener {
                if (state == IslandState.REST) {
                    setIslandState(IslandState.LISTENING, "Listening...")
                } else {
                    setIslandState(IslandState.REST, "")
                }
            }
            setOnLongClickListener {
                onOpenApp()
                true
            }
        }

        val lp = WindowManager.LayoutParams(
            anchor.rect.width().coerceAtLeast((84 * density).toInt()),
            anchor.rect.height().coerceAtLeast((24 * density).toInt()),
            windowType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = anchor.rect.left
            y = anchor.rect.top
            alpha = safePassThroughAlpha()
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            }
        }

        wm.addView(root, lp)
        islandView = root
        islandLabel = label
        islandParams = lp
    }

    fun setIslandState(next: IslandState, text: String = "") {
        val view = islandView ?: return
        val lp = islandParams ?: return
        val label = islandLabel ?: return
        state = next

        val dm = context.resources.displayMetrics
        val density = dm.density
        val anchor = CutoutHelper.resolveTopCutout(context)

        val (targetW, targetH) = when (next) {
            IslandState.REST -> anchor.rect.width().coerceAtLeast((84 * density).toInt()) to anchor.rect.height().coerceAtLeast((24 * density).toInt())
            IslandState.LISTENING -> (220 * density).toInt() to (42 * density).toInt()
            IslandState.ANSWER -> (dm.widthPixels - (32 * density).toInt()).coerceAtMost((360 * density).toInt()) to (92 * density).toInt()
            IslandState.CONFIRM -> (dm.widthPixels - (32 * density).toInt()).coerceAtMost((360 * density).toInt()) to (116 * density).toInt()
        }

        if (next == IslandState.REST) {
            lp.flags = lp.flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
            lp.alpha = safePassThroughAlpha()
        } else {
            lp.flags = lp.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE.inv()
            lp.alpha = 1f
        }

        label.text = text
        val startW = lp.width
        val startH = lp.height
        val startX = lp.x
        val targetX = if (next == IslandState.REST) anchor.rect.left else (dm.widthPixels - targetW) / 2

        animator?.cancel()
        animator = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = if (next == IslandState.REST) 260L else 340L
            interpolator = if (next == IslandState.REST) shrinkEase else growEase
            addUpdateListener { va ->
                val f = va.animatedFraction
                lp.width = (startW + (targetW - startW) * f).toInt()
                lp.height = (startH + (targetH - startH) * f).toInt()
                lp.x = (startX + (targetX - startX) * f).toInt()
                label.alpha = if (next == IslandState.REST) (1f - f * 2f).coerceIn(0f, 1f) else ((f - 0.55f) / 0.45f).coerceIn(0f, 1f)
                runCatching { wm.updateViewLayout(view, lp) }
            }
            start()
        }
    }

    private fun attachBubble() {
        if (bubbleView != null) return
        val dm = context.resources.displayMetrics
        val density = dm.density
        val sizePx = (48 * density).toInt()

        val bubble = TextView(context).apply {
            text = "M"
            textSize = 18f
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor("#FF5A4F"))
                setStroke((1.5f * density).toInt(), Color.parseColor("#44FFFFFF"))
            }
        }

        val lp = WindowManager.LayoutParams(
            sizePx,
            sizePx,
            windowType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dm.widthPixels - sizePx - (12 * density).toInt()
            y = (dm.heightPixels * 0.45f).toInt()
        }

        var downX = 0f
        var downY = 0f
        var startX = 0
        var startY = 0
        var moved = false

        bubble.setOnTouchListener { _, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = ev.rawX
                    downY = ev.rawY
                    startX = lp.x
                    startY = lp.y
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - downX).toInt()
                    val dy = (ev.rawY - downY).toInt()
                    if (abs(dx) > 6 || abs(dy) > 6) moved = true
                    lp.x = (startX + dx).coerceIn(0, dm.widthPixels - sizePx)
                    lp.y = (startY + dy).coerceIn(0, dm.heightPixels - sizePx)
                    runCatching { wm.updateViewLayout(bubble, lp) }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (moved) {
                        // Snap to nearest horizontal edge
                        lp.x = if (lp.x + sizePx / 2 < dm.widthPixels / 2) 0 else dm.widthPixels - sizePx
                        runCatching { wm.updateViewLayout(bubble, lp) }
                    } else {
                        onOpenApp()
                    }
                    true
                }
                else -> false
            }
        }
        bubble.setOnLongClickListener {
            onBubbleHoldTalk()
            true
        }

        wm.addView(bubble, lp)
        bubbleView = bubble
        bubbleParams = lp
    }

    fun detach() {
        animator?.cancel()
        islandView?.let { runCatching { wm.removeView(it) } }
        bubbleView?.let { runCatching { wm.removeView(it) } }
        islandView = null
        bubbleView = null
    }
}

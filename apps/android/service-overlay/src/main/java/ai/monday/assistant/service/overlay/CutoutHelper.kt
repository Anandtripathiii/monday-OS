package ai.monday.assistant.service.overlay

import android.content.Context
import android.graphics.Rect
import android.os.Build
import android.view.DisplayCutout
import android.view.WindowManager

data class CutoutAnchor(
    val rect: Rect,
    val hasHardwareCutout: Boolean,
)

object CutoutHelper {
    /**
     * Reads the top display cutout (punch-hole, waterdrop, wide notch) from WindowMetrics / WindowInsets,
     * falling back to a centred virtual pill when the display has no cutout.
     */
    fun resolveTopCutout(context: Context, fallbackCutout: DisplayCutout? = null): CutoutAnchor {
        val dm = context.resources.displayMetrics
        val density = dm.density
        val cutout = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val wm = context.getSystemService(WindowManager::class.java)
            wm?.currentWindowMetrics?.windowInsets?.displayCutout ?: fallbackCutout
        } else {
            fallbackCutout
        }

        val topRect = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && cutout != null) {
            cutout.boundingRectTop.takeIf { !it.isEmpty } ?: cutout.boundingRects.firstOrNull { !it.isEmpty }
        } else {
            cutout?.boundingRects?.firstOrNull { !it.isEmpty }
        }

        if (topRect != null && !topRect.isEmpty) {
            return CutoutAnchor(Rect(topRect), hasHardwareCutout = true)
        }

        // Virtual pill at top-centre when no hardware cutout exists
        val w = (96 * density).toInt()
        val h = (26 * density).toInt()
        val left = (dm.widthPixels - w) / 2
        val top = (8 * density).toInt()
        return CutoutAnchor(Rect(left, top, left + w, top + h), hasHardwareCutout = false)
    }
}

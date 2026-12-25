package ai.monday.assistant.service.overlay

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat

/**
 * Single overlay foreground service (specialUse) driving both the camera-cutout Dynamic Island
 * and the Floating Quick Bubble to keep battery and RAM cost minimal.
 */
class MondayOverlayForegroundService : Service() {
    private var engine: MondayOverlayEngine? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ensureChannel()
        val notif: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("MONDAY Overlay Active")
            .setContentText("Dynamic Island and Quick Bubble ready")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setOngoing(true)
            .build()
        startForeground(101, notif)

        engine = MondayOverlayEngine(
            context = this,
            useAccessibilityType = false,
            onOpenApp = {
                packageManager.getLaunchIntentForPackage(packageName)?.let {
                    it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    startActivity(it)
                }
            },
        ).also { it.attach() }
    }

    override fun onDestroy() {
        engine?.detach()
        engine = null
        super.onDestroy()
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            nm?.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "MONDAY Overlay", NotificationManager.IMPORTANCE_LOW)
            )
        }
    }

    companion object {
        private const val CHANNEL_ID = "monday_overlay_channel"
    }
}

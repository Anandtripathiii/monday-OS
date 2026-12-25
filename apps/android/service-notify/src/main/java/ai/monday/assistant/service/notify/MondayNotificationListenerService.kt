package ai.monday.assistant.service.notify

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationCompat

class MondayNotificationListenerService : NotificationListenerService() {
    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        // Local privacy-first grouping; never uploads raw notifications in plaintext
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification?) = Unit
}

/**
 * Android 16 (API 36) Live Updates helper for ongoing user-started tasks (e.g. PC task running or timer).
 * Falls back cleanly to standard ongoing notifications on API < 36.
 */
object LiveUpdateNotifier {
    private const val CHANNEL_ID = "monday_live_tasks"

    fun showOngoingTask(context: Context, title: String, status: String, progress: Int, max: Int) {
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "MONDAY Ongoing Tasks", NotificationManager.IMPORTANCE_DEFAULT)
            )
        }
        val builder = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_popup_sync)
            .setContentTitle(title)
            .setContentText(status)
            .setOngoing(true)
            .setProgress(max, progress, false)

        if (Build.VERSION.SDK_INT >= 36) {
            builder.addExtras(Bundle().apply { putBoolean("android.requestPromotedOngoing", true) })
        }
        val notif: Notification = builder.build()
        nm.notify(202, notif)
    }
}

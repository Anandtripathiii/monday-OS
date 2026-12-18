package ai.monday.assistant.voice

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder

/**
 * Opt-in Foreground Service for Android microphone listening.
 * Displays a persistent notification whenever background microphone capture is active,
 * respecting Android 14+ foregroundServiceType="microphone" and OEM battery constraints.
 * Falls back cleanly to Push-to-Talk & Quick Settings Tile when restricted.
 */
class MondayVoiceForegroundService : Service() {
    companion object {
        const val CHANNEL_ID = "monday_voice_channel"
        const val NOTIFICATION_ID = 1001
    }

    override fun onCreate() {
        super.onCreate()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "MONDAY Voice Standby",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val notification = Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("MONDAY is in standby")
            .setContentText("Tap to speak or disable background listening")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setOngoing(true)
            .build()
        startForeground(NOTIFICATION_ID, notification)
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null
}

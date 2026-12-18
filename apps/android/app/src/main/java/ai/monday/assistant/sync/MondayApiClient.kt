package ai.monday.assistant.sync

import android.content.Context
import android.content.Intent
import android.net.Uri
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONArray
import org.json.JSONObject

data class MondayDeviceCapabilities(
    val deviceName: String = android.os.Build.MODEL ?: "Android Phone",
    val platform: String = "android",
    val capabilities: List<String> = listOf(
        "voice_ptt",
        "text_commands",
        "notifications",
        "share_sheet",
        "notes_sync",
        "universal_app_launch",
        "universal_intents",
        "cross_device_receive",
        "remote_desktop_dispatch"
    )
)

class MondayApiClient(
    private val baseUrl: String,
    private var deviceToken: String? = null
) {
    fun completePairing(code: String, caps: MondayDeviceCapabilities): JSONObject {
        val body = JSONObject().apply {
            put("code", code)
            put("device_name", caps.deviceName)
            put("platform", caps.platform)
            put("capabilities", JSONArray(caps.capabilities))
        }
        val res = postJson("/api/v1/devices/pair/complete", body)
        deviceToken = res.optString("device_token", null)
        return res
    }

    fun sendCommand(text: String, targetDeviceId: String = "local-desktop"): JSONObject {
        val body = JSONObject().apply {
            put("text", text)
            put("source", "voice")
            put("target_device_id", targetDeviceId)
        }
        return postJson("/api/v1/voice/command", body)
    }

    fun pollPendingTasks(deviceId: String): JSONArray {
        val url = URL("$baseUrl/api/v1/devices/$deviceId/pending")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            deviceToken?.let { setRequestProperty("Authorization", "Bearer $it") }
            connectTimeout = 6000
            readTimeout = 10000
        }
        val responseText = conn.inputStream.bufferedReader().use { it.readText() }
        return JSONArray(responseText)
    }

    fun executeUniversalIntent(context: Context, action: String, target: String): Boolean {
        val pm = context.packageManager
        if (action == "open_url" || target.startsWith("http")) {
            val viewIntent = Intent(Intent.ACTION_VIEW, Uri.parse(target)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(viewIntent)
            return true
        }
        val q = target.lowercase().trim()
        val apps = pm.getInstalledApplications(0)
        val matched = apps.firstOrNull { app ->
            pm.getApplicationLabel(app).toString().lowercase().contains(q)
        } ?: return false
        val launchIntent = pm.getLaunchIntentForPackage(matched.packageName) ?: return false
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(launchIntent)
        return true
    }

    private fun postJson(path: String, payload: JSONObject): JSONObject {
        val url = URL("$baseUrl$path")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            setRequestProperty("Content-Type", "application/json")
            deviceToken?.let { setRequestProperty("Authorization", "Bearer $it") }
            doOutput = true
            connectTimeout = 8000
            readTimeout = 15000
        }
        conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
        val responseText = conn.inputStream.bufferedReader().use { it.readText() }
        return JSONObject(responseText)
    }
}

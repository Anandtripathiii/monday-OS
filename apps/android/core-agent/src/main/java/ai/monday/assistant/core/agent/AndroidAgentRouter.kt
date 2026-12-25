package ai.monday.assistant.core.agent

import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.BatteryManager
import android.provider.AlarmClock

data class AgentActionStep(
    val tool: String,
    val args: Map<String, String>,
    val device: String = "phone",
    val requiresConfirm: Boolean = false,
)

data class AgentRouteResult(
    val reply: String,
    val steps: List<AgentActionStep> = emptyList(),
    val pendingConfirmSummary: String? = null,
)

/**
 * Local fast-path + risk-enforced Android tool router.
 * Risky actions (send, delete, call, shutdown/lock) always require explicit Confirm.
 */
object AndroidAgentRouter {
    private val RISKY_TOOLS = setOf("send_message", "send_email", "delete_item", "call_direct", "pc_shutdown", "pc_lock")

    fun route(rawCommand: String): AgentRouteResult {
        val cmd = rawCommand.trim()
        val low = cmd.lowercase()

        if (low.contains("on my pc") || low.contains("on my laptop") || low.contains("lock my pc")) {
            val risky = low.contains("lock") || low.contains("shutdown") || low.contains("delete")
            val step = AgentActionStep(
                tool = if (low.contains("lock")) "pc_lock" else "pc_command",
                args = mapOf("command" to cmd),
                device = "pc",
                requiresConfirm = risky,
            )
            return AgentRouteResult(
                reply = if (risky) "Confirm running on PC: $cmd" else "Sent to PC: $cmd",
                steps = listOf(step),
                pendingConfirmSummary = if (risky) "Run on PC: $cmd" else null,
            )
        }

        if (low.contains("flashlight on") || low.contains("torch on")) {
            return AgentRouteResult("Turned flashlight on.", listOf(AgentActionStep("flashlight", mapOf("on" to "true"))))
        }
        if (low.contains("flashlight off") || low.contains("torch off")) {
            return AgentRouteResult("Turned flashlight off.", listOf(AgentActionStep("flashlight", mapOf("on" to "false"))))
        }
        if (low.contains("battery")) {
            return AgentRouteResult("Checking battery...", listOf(AgentActionStep("battery_status", emptyMap())))
        }
        if (low.startsWith("open ")) {
            val appName = cmd.substring(5).trim()
            return AgentRouteResult("Opening $appName...", listOf(AgentActionStep("open_app", mapOf("name" to appName))))
        }
        if (low.startsWith("call ")) {
            val target = cmd.substring(5).trim()
            return AgentRouteResult(
                reply = "Confirm dial $target?",
                steps = listOf(AgentActionStep("call_dial", mapOf("number" to target), requiresConfirm = true)),
                pendingConfirmSummary = "Dial $target on your phone?",
            )
        }
        if (low.startsWith("set alarm") || low.startsWith("alarm ")) {
            return AgentRouteResult("Opening Clock alarm...", listOf(AgentActionStep("set_alarm", mapOf("label" to cmd))))
        }
        return AgentRouteResult("Got it: \"$cmd\".")
    }

    fun executeStep(context: Context, step: AgentActionStep): String {
        if (step.tool in RISKY_TOOLS && !step.requiresConfirm) {
            return "Blocked: confirmation required."
        }
        return when (step.tool) {
            "flashlight" -> runCatching {
                val cm = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
                val id = cm.cameraIdList.firstOrNull() ?: return "No camera flash found."
                cm.setTorchMode(id, step.args["on"] == "true")
                if (step.args["on"] == "true") "Flashlight on." else "Flashlight off."
            }.getOrElse { "Flashlight error: ${it.message}" }

            "battery_status" -> {
                val bm = context.getSystemService(Context.BATTERY_SERVICE) as BatteryManager
                val pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
                "Battery is at $pct%."
            }

            "open_app" -> {
                val q = (step.args["name"] ?: "").lowercase()
                val pm = context.packageManager
                val match = pm.getInstalledApplications(0).firstOrNull {
                    pm.getApplicationLabel(it).toString().lowercase().contains(q)
                }
                val launch = match?.let { pm.getLaunchIntentForPackage(it.packageName) }
                if (launch != null) {
                    launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    context.startActivity(launch)
                    "Opened ${pm.getApplicationLabel(match)}."
                } else {
                    "Could not find app \"$q\"."
                }
            }

            "call_dial" -> {
                val intent = Intent(Intent.ACTION_DIAL, Uri.parse("tel:${step.args["number"] ?: ""}"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
                "Opened dialer."
            }

            "set_alarm" -> {
                val intent = Intent(AlarmClock.ACTION_SET_ALARM)
                    .putExtra(AlarmClock.EXTRA_MESSAGE, step.args["label"] ?: "MONDAY Alarm")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
                "Opened Clock."
            }

            "volume" -> {
                val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
                val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                val cur = am.getStreamVolume(AudioManager.STREAM_MUSIC)
                "Media volume is ${(cur * 100) / max.coerceAtLeast(1)}%."
            }

            else -> "Queued ${step.tool}."
        }
    }
}

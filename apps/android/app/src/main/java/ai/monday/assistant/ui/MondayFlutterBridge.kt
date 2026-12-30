package ai.monday.assistant.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import ai.monday.assistant.core.DiagnosticsLogStore
import ai.monday.assistant.core.agent.AndroidAgentRouter
import ai.monday.assistant.core.data.auth.GoogleAuthManager
import ai.monday.assistant.core.data.crypto.DeveloperConfig
import ai.monday.assistant.core.data.crypto.E2ECrypto
import ai.monday.assistant.core.data.crypto.SecureConfigStore
import ai.monday.assistant.core.data.db.HistoryEntryEntity
import ai.monday.assistant.core.data.db.MondayDatabase
import ai.monday.assistant.core.data.sync.SupabaseRestSyncBackend
import ai.monday.assistant.core.data.sync.SyncEngine
import ai.monday.assistant.service.overlay.CutoutHelper
import ai.monday.assistant.service.overlay.MondayOverlayForegroundService
import io.flutter.embedding.android.FlutterActivity
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.UUID

/**
 * Registers `ai.monday.assistant/bridge` so the embedded Flutter UI drives all
 * native Kotlin services (Room, E2E SyncEngine, Keystore config, overlays, logs).
 */
class MondayFlutterBridge(
    private val activity: FlutterActivity,
    private val scope: CoroutineScope,
    private val initialCommand: String = "",
) : MethodChannel.MethodCallHandler {

    private val context: Context = activity.applicationContext
    private val db by lazy { MondayDatabase.get(context) }
    private val prefs by lazy { context.getSharedPreferences("monday_secure_prefs", Context.MODE_PRIVATE) }
    private val configStore by lazy { SecureConfigStore(context) }

    private fun getOrCreateDataKey(): String {
        val wrapped = prefs.getString("wrapped_data_key", null)
        if (wrapped != null) {
            return runCatching { E2ECrypto.unwrapDataKeyFromStorage(wrapped) }
                .getOrElse { E2ECrypto.generateDataKeyBase64() }
        }
        val fresh = E2ECrypto.generateDataKeyBase64()
        prefs.edit().putString("wrapped_data_key", E2ECrypto.wrapDataKeyForStorage(fresh)).apply()
        return fresh
    }

    private fun buildSyncEngine(cfg: DeveloperConfig): SyncEngine = SyncEngine(
        db = db,
        backend = SupabaseRestSyncBackend(
            supabaseUrl = cfg.supabaseUrl,
            anonKey = cfg.supabaseAnonKey,
            jwtProvider = { prefs.getString("supabase_jwt", "") ?: "" },
        ),
        dataKeyProvider = { getOrCreateDataKey() },
        userIdProvider = { prefs.getString("google_sub", "local") ?: "local" },
    )

    private fun permissionsMap(): Map<String, Boolean> {
        val mic = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        val notif = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
        val overlay = Settings.canDrawOverlays(context)
        val access = (Settings.Secure.getString(
            context.contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES,
        ) ?: "").contains(context.packageName)
        val ime = (Settings.Secure.getString(
            context.contentResolver,
            Settings.Secure.ENABLED_INPUT_METHODS,
        ) ?: "").contains(context.packageName)
        return mapOf(
            "mic" to mic,
            "notifications" to notif,
            "overlay" to overlay,
            "accessibility" to access,
            "keyboard" to ime,
        )
    }

    private fun devConfigMap(cfg: DeveloperConfig): Map<String, Any> = mapOf(
        "supabaseUrl" to cfg.supabaseUrl,
        "supabaseAnonKey" to cfg.supabaseAnonKey,
        "googleWebClientId" to cfg.googleWebClientId,
        "maskedAnonKey" to configStore.maskedAnonKey(cfg.supabaseAnonKey),
    )

    private suspend fun syncStatusMap(): Map<String, Any> {
        val outboxCount = db.outboxDao().pendingCount()
        val failedCount = db.outboxDao().failedCount()
        val jwt = prefs.getString("supabase_jwt", "") ?: ""
        return mapOf(
            "outboxCount" to outboxCount,
            "failedCount" to failedCount,
            "lastSyncedAtMs" to prefs.getLong("last_sync_at_ms", 0L),
            "lastError" to (prefs.getString("last_sync_error", "None") ?: "None"),
            "lastPushed" to prefs.getInt("last_sync_pushed", 0),
            "lastPulled" to prefs.getInt("last_sync_pulled", 0),
            "userId" to (prefs.getString("google_sub", "local") ?: "local"),
            "hasSessionJwt" to jwt.isNotBlank(),
        )
    }

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "getSnapshot" -> runIo(result) {
                val cfg = configStore.load()
                val notes = db.noteDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "title" to it.title,
                        "content" to it.content,
                        "clientUpdatedAt" to it.clientUpdatedAt,
                        "version" to it.version,
                    )
                }
                val tasks = db.taskDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "title" to it.title,
                        "status" to it.status,
                        "priority" to it.priority,
                        "dueAt" to it.dueAt,
                        "version" to it.version,
                    )
                }
                val events = db.calendarDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "title" to it.title,
                        "startAtIso" to it.startAtIso,
                        "endAtIso" to it.endAtIso,
                        "source" to it.source,
                    )
                }
                val expenses = db.expenseDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "title" to it.title,
                        "amount" to it.amount,
                        "category" to it.category,
                        "spentAtIso" to it.spentAtIso,
                    )
                }
                val history = db.historyDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "mode" to it.mode,
                        "title" to it.title,
                        "subtitle" to it.subtitle,
                        "appName" to it.appName,
                        "flaggedWrong" to it.flaggedWrong,
                        "clientUpdatedAt" to it.clientUpdatedAt,
                    )
                }
                val reminders = db.reminderDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "title" to it.title,
                        "triggerAtMillis" to it.triggerAtMillis,
                        "completed" to it.completed,
                    )
                }
                val devices = db.deviceDao().observeAll().first().map {
                    mapOf(
                        "id" to it.id,
                        "name" to it.name,
                        "platform" to it.platform,
                        "lastSeenAt" to it.lastSeenAt,
                        "isCurrent" to it.isCurrent,
                    )
                }
                val appPrefs = mapOf(
                    "userName" to (prefs.getString("user_name", "Friend") ?: "Friend"),
                    "themeMode" to (prefs.getString("theme_mode", "dark") ?: "dark"),
                    "privateMode" to prefs.getBoolean("private_mode", false),
                    "currencySymbol" to (prefs.getString("currency_symbol", "₹") ?: "₹"),
                    "dictationLevel" to (prefs.getString("dictation_level", "light") ?: "light"),
                    "dictationLang" to (prefs.getString("dictation_lang", "hinglish") ?: "hinglish"),
                )
                mapOf(
                    "notes" to notes,
                    "tasks" to tasks,
                    "events" to events,
                    "expenses" to expenses,
                    "history" to history,
                    "reminders" to reminders,
                    "devices" to devices,
                    "appPrefs" to appPrefs,
                    "permissions" to permissionsMap(),
                    "sync" to syncStatusMap(),
                    "devConfig" to devConfigMap(cfg),
                    "hasPendingCrash" to DiagnosticsLogStore.hasPendingCrash(context),
                    "initialCommand" to initialCommand,
                )
            }

            "saveNote" -> runIo(result) {
                val cfg = configStore.load()
                buildSyncEngine(cfg).saveNoteLocallyAndQueue(
                    title = call.argument<String>("title") ?: "Note",
                    content = call.argument<String>("content") ?: "",
                    existingId = call.argument<String>("id"),
                    deleted = call.argument<Boolean>("deleted") ?: false,
                )
                DiagnosticsLogStore.logEvent(context, "NOTES", "Saved note & queued for E2E sync")
                null
            }

            "saveTask" -> runIo(result) {
                val cfg = configStore.load()
                buildSyncEngine(cfg).saveTaskLocallyAndQueue(
                    title = call.argument<String>("title") ?: "Task",
                    status = call.argument<String>("status") ?: "todo",
                    priority = call.argument<String>("priority") ?: "medium",
                    dueAt = call.argument<String>("dueAt") ?: "",
                    existingId = call.argument<String>("id"),
                    deleted = call.argument<Boolean>("deleted") ?: false,
                )
                DiagnosticsLogStore.logEvent(context, "TASKS", "Saved task & queued for E2E sync")
                null
            }

            "saveEvent" -> runIo(result) {
                val cfg = configStore.load()
                val start = call.argument<String>("startAtIso") ?: "Today"
                buildSyncEngine(cfg).saveCalendarEventLocallyAndQueue(
                    title = call.argument<String>("title") ?: "Event",
                    startAtIso = start,
                    endAtIso = call.argument<String>("endAtIso") ?: start,
                    source = call.argument<String>("source") ?: "local",
                    existingId = call.argument<String>("id"),
                    deleted = call.argument<Boolean>("deleted") ?: false,
                )
                DiagnosticsLogStore.logEvent(context, "CALENDAR", "Saved event & queued for E2E sync")
                null
            }

            "saveExpense" -> runIo(result) {
                val cfg = configStore.load()
                buildSyncEngine(cfg).saveExpenseLocallyAndQueue(
                    title = call.argument<String>("title") ?: "Expense",
                    amount = call.argument<Double>("amount") ?: 0.0,
                    category = call.argument<String>("category") ?: "General",
                    spentAtIso = call.argument<String>("spentAtIso") ?: "Today",
                    existingId = call.argument<String>("id"),
                    deleted = call.argument<Boolean>("deleted") ?: false,
                )
                DiagnosticsLogStore.logEvent(context, "EXPENSES", "Saved expense & queued for E2E sync")
                null
            }

            "sendAgentCommand" -> runIo(result) {
                val cmd = call.argument<String>("command").orEmpty().trim()
                val routed = AndroidAgentRouter.route(cmd)
                val reply = if (routed.pendingConfirmSummary != null) {
                    routed.reply
                } else {
                    routed.steps.firstOrNull()?.let { AndroidAgentRouter.executeStep(context, it) } ?: routed.reply
                }
                if (cmd.isNotEmpty() && !prefs.getBoolean("private_mode", false)) {
                    db.historyDao().upsert(
                        HistoryEntryEntity(
                            id = UUID.randomUUID().toString(),
                            mode = "agent",
                            title = cmd,
                            subtitle = reply,
                            rawText = cmd,
                            finalText = reply,
                        )
                    )
                }
                mapOf(
                    "reply" to reply,
                    "pendingConfirm" to (routed.pendingConfirmSummary ?: ""),
                )
            }

            "confirmAgentCommand" -> runIo(result) {
                val cmd = call.argument<String>("command").orEmpty()
                val routed = AndroidAgentRouter.route(cmd)
                routed.steps.firstOrNull()?.let { AndroidAgentRouter.executeStep(context, it) } ?: "Confirmed."
            }

            "syncNow" -> runIo(result) {
                val forceRetry = call.argument<Boolean>("forceRetry") ?: false
                val cfg = configStore.load()
                val sinceMs = prefs.getLong("last_sync_at_ms", 0L)
                val report = buildSyncEngine(cfg).syncAll(sinceMs = sinceMs, forceRetry = forceRetry)
                val outboxCount = db.outboxDao().pendingCount()
                prefs.edit()
                    .putLong("last_sync_at_ms", if (report.error == null) report.syncedAtMs else sinceMs)
                    .putString("last_sync_error", report.error ?: "None")
                    .putInt("last_sync_pushed", report.pushed)
                    .putInt("last_sync_pulled", report.pulled)
                    .apply()
                DiagnosticsLogStore.logEvent(
                    context,
                    "SYNC",
                    "pushed=${report.pushed} pulled=${report.pulled} failed=${report.failed} error=${report.error ?: "None"}",
                )
                mapOf(
                    "pushed" to report.pushed,
                    "pulled" to report.pulled,
                    "failed" to report.failed,
                    "outboxCount" to outboxCount,
                    "error" to (report.error ?: "None"),
                    "syncedAtMs" to prefs.getLong("last_sync_at_ms", 0L),
                )
            }

            "clearOutbox" -> runIo(result) {
                db.outboxDao().clearAll()
                prefs.edit().putString("last_sync_error", "None").apply()
                DiagnosticsLogStore.logEvent(context, "SYNC", "Cleared local sync outbox")
                null
            }

            "saveDeveloperConfig" -> runIo(result) {
                val cfg = DeveloperConfig(
                    supabaseUrl = call.argument<String>("supabaseUrl") ?: "",
                    supabaseAnonKey = call.argument<String>("supabaseAnonKey") ?: "",
                    googleWebClientId = call.argument<String>("googleWebClientId") ?: "",
                )
                configStore.save(cfg)
                DiagnosticsLogStore.logEvent(context, "CONFIG", "Saved encrypted Developer config")
                null
            }

            "clearDeveloperConfig" -> runIo(result) {
                configStore.clear()
                prefs.edit().putString("last_sync_error", "None").apply()
                DiagnosticsLogStore.logEvent(context, "CONFIG", "Cleared encrypted Developer config")
                null
            }

            "testSupabase" -> runIo(result) {
                val url = call.argument<String>("supabaseUrl") ?: ""
                val key = call.argument<String>("supabaseAnonKey") ?: ""
                val res = configStore.testSupabase(url, key)
                val msg = res.fold(
                    onSuccess = { it },
                    onFailure = { "Supabase error: ${it.message}" },
                )
                DiagnosticsLogStore.logEvent(context, "CONFIG", "Supabase test: $msg")
                msg
            }

            "testGoogleSignIn" -> runIo(result) {
                val clientId = (call.argument<String>("googleWebClientId") ?: "").trim()
                val res = GoogleAuthManager(activity).signInWithGoogle(clientId)
                val msg = res.fold(
                    onSuccess = {
                        prefs.edit().putString("google_email", it.email).apply()
                        "Google Sign-In OK: ${it.email}"
                    },
                    onFailure = { "Google Sign-In error: ${it.message}" },
                )
                DiagnosticsLogStore.logEvent(context, "AUTH", "Google Sign-In test completed")
                msg
            }

            "requestMicAndNotif" -> {
                val req = mutableListOf<String>()
                if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) !=
                    PackageManager.PERMISSION_GRANTED
                ) {
                    req.add(Manifest.permission.RECORD_AUDIO)
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                    ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
                    PackageManager.PERMISSION_GRANTED
                ) {
                    req.add(Manifest.permission.POST_NOTIFICATIONS)
                }
                if (req.isNotEmpty()) {
                    ActivityCompat.requestPermissions(activity, req.toTypedArray(), 1001)
                }
                result.success(null)
            }

            "openSystemSettings" -> {
                val target = call.argument<String>("target") ?: "overlay"
                val intent = when (target) {
                    "accessibility" -> Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                    "keyboard" -> Intent(Settings.ACTION_INPUT_METHOD_SETTINGS)
                    "app" -> Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:${context.packageName}"),
                    )
                    else -> Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:${context.packageName}"),
                    )
                }
                activity.startActivity(intent)
                result.success(null)
            }

            "startOverlay" -> {
                if (!Settings.canDrawOverlays(context)) {
                    activity.startActivity(
                        Intent(
                            Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                            Uri.parse("package:${context.packageName}"),
                        )
                    )
                    result.success("Grant Display over other apps, then tap again.")
                } else {
                    ContextCompat.startForegroundService(
                        context,
                        Intent(context, MondayOverlayForegroundService::class.java),
                    )
                    DiagnosticsLogStore.logEvent(context, "OVERLAY", "Started Dynamic Island & Quick Bubble")
                    result.success("Camera-cutout Dynamic Island & Quick Bubble active.")
                }
            }

            "getDiagnostics" -> runIo(result) {
                val cfg = configStore.load()
                val cutout = CutoutHelper.resolveTopCutout(context)
                val appVersion = runCatching {
                    context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "0.2.0"
                }.getOrDefault("0.2.0")
                mapOf(
                    "appVersion" to appVersion,
                    "sdkInt" to Build.VERSION.SDK_INT,
                    "deviceModel" to "${Build.MANUFACTURER} ${Build.MODEL}",
                    "cutoutType" to if (cutout.hasHardwareCutout) "Hardware" else "Virtual",
                    "cutoutBounds" to cutout.rect.toShortString(),
                    "logSizeBytes" to DiagnosticsLogStore.logSizeBytes(context),
                    "hasPendingCrash" to DiagnosticsLogStore.hasPendingCrash(context),
                    "crashReport" to DiagnosticsLogStore.readPendingCrash(context),
                    "recentLogs" to DiagnosticsLogStore.readRecentLogs(context),
                    "permissions" to permissionsMap(),
                    "sync" to syncStatusMap(),
                    "devConfig" to devConfigMap(cfg),
                )
            }

            "shareLogs" -> {
                val summary = call.argument<String>("summary") ?: ""
                DiagnosticsLogStore.shareRedactedLogs(activity, summary)
                result.success(null)
            }

            "clearLogs" -> {
                DiagnosticsLogStore.clearLogs(context)
                result.success(null)
            }

            "dismissCrash" -> {
                DiagnosticsLogStore.clearPendingCrash(context)
                result.success(null)
            }

            "saveReminder" -> runIo(result) {
                val cfg = configStore.load()
                buildSyncEngine(cfg).saveReminderLocallyAndQueue(
                    title = call.argument<String>("title") ?: "Reminder",
                    triggerAtMillis = call.argument<Number>("triggerAtMillis")?.toLong() ?: 0L,
                    completed = call.argument<Boolean>("completed") ?: false,
                    existingId = call.argument<String>("id"),
                    deleted = call.argument<Boolean>("deleted") ?: false,
                )
                DiagnosticsLogStore.logEvent(context, "REMINDERS", "Saved reminder & queued for E2E sync")
                null
            }

            "saveHistory" -> runIo(result) {
                if (!prefs.getBoolean("private_mode", false)) {
                    val title = call.argument<String>("title").orEmpty().trim()
                    if (title.isNotEmpty()) {
                        db.historyDao().upsert(
                            HistoryEntryEntity(
                                id = call.argument<String>("id") ?: UUID.randomUUID().toString(),
                                mode = call.argument<String>("mode") ?: "dictation",
                                title = title,
                                subtitle = call.argument<String>("subtitle") ?: "",
                                rawText = call.argument<String>("rawText") ?: title,
                                cleanedText = call.argument<String>("cleanedText") ?: "",
                                finalText = call.argument<String>("finalText") ?: "",
                                appName = call.argument<String>("appName") ?: "MONDAY Phone",
                            )
                        )
                    }
                }
                null
            }

            "updateHistory" -> runIo(result) {
                val id = call.argument<String>("id") ?: return@runIo null
                val existing = db.historyDao().getById(id) ?: return@runIo null
                val deleted = call.argument<Boolean>("deleted") ?: existing.deleted
                val flagged = call.argument<Boolean>("flaggedWrong") ?: existing.flaggedWrong
                db.historyDao().upsert(
                    existing.copy(
                        deleted = deleted,
                        flaggedWrong = flagged,
                        version = existing.version + 1,
                        clientUpdatedAt = System.currentTimeMillis(),
                    )
                )
                null
            }

            "saveAppPrefs" -> {
                val editor = prefs.edit()
                call.argument<String>("userName")?.let { editor.putString("user_name", it.trim().ifEmpty { "Friend" }) }
                call.argument<String>("themeMode")?.let { editor.putString("theme_mode", it) }
                call.argument<Boolean>("privateMode")?.let { editor.putBoolean("private_mode", it) }
                call.argument<String>("currencySymbol")?.let { editor.putString("currency_symbol", it) }
                call.argument<String>("dictationLevel")?.let { editor.putString("dictation_level", it) }
                call.argument<String>("dictationLang")?.let { editor.putString("dictation_lang", it) }
                editor.apply()
                result.success(null)
            }

            "exportPairingQr" -> runIo(result) {
                val key = getOrCreateDataKey()
                val userId = prefs.getString("google_sub", "local") ?: "local"
                E2ECrypto.exportPairingQrJson(key, deviceId = "phone", userId = userId)
            }

            "importPairingQr" -> runIo(result) {
                val json = call.argument<String>("qrJson").orEmpty().trim()
                val imported = E2ECrypto.importPairingQrJson(json)
                prefs.edit().putString("wrapped_data_key", E2ECrypto.wrapDataKeyForStorage(imported)).apply()
                DiagnosticsLogStore.logEvent(context, "SYNC", "Imported E2E pairing data key")
                "Imported 256-bit E2E data key securely into Android Keystore."
            }

            else -> result.notImplemented()
        }
    }

    private fun runIo(result: MethodChannel.Result, block: suspend () -> Any?) {
        scope.launch {
            try {
                val value = withContext(Dispatchers.IO) { block() }
                result.success(value)
            } catch (t: Throwable) {
                DiagnosticsLogStore.logEvent(context, "BRIDGE", "Error: ${t.message}")
                result.error("BRIDGE_ERROR", t.message ?: t::class.java.simpleName, null)
            }
        }
    }

    companion object {
        const val CHANNEL_NAME = "ai.monday.assistant/bridge"
    }
}

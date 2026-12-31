package ai.monday.assistant.core.data.sync

import ai.monday.assistant.core.data.crypto.E2ECrypto
import ai.monday.assistant.core.data.db.CalendarEventEntity
import ai.monday.assistant.core.data.db.ExpenseEntity
import ai.monday.assistant.core.data.db.MondayDatabase
import ai.monday.assistant.core.data.db.NoteEntity
import ai.monday.assistant.core.data.db.ReminderEntity
import ai.monday.assistant.core.data.db.SyncOutboxEntity
import ai.monday.assistant.core.data.db.TaskEntity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.OffsetDateTime
import java.util.UUID
import java.util.concurrent.TimeUnit

data class RemoteSyncRow(
    val id: String,
    val userId: String,
    val payload: String,
    val version: Int,
    val clientUpdatedAt: Long,
    val updatedAt: Long,
    val deviceId: String,
    val deleted: Boolean,
)

data class SyncReport(
    val pushed: Int = 0,
    val pulled: Int = 0,
    val failed: Int = 0,
    val error: String? = null,
    val syncedAtMs: Long = System.currentTimeMillis(),
)

/** Cloud-swappable sync backend contract (Supabase default). */
interface SyncBackend {
    suspend fun pushBatch(table: String, rows: List<RemoteSyncRow>): Boolean
    suspend fun pullSince(table: String, sinceEpochMs: Long): List<RemoteSyncRow>
}

class SupabaseRestSyncBackend(
    private val supabaseUrl: String,
    private val anonKey: String,
    private val jwtProvider: () -> String,
    private val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(12, TimeUnit.SECONDS)
        .build(),
) : SyncBackend {
    private val cleanUrl = supabaseUrl.trim().trimEnd('/')
    private val cleanAnon = anonKey.trim()

    private fun requireConfigured() {
        if (cleanUrl.isBlank() || !cleanUrl.startsWith("https://")) {
            throw IllegalStateException("Supabase URL is not configured (Settings > Developer).")
        }
        if (cleanAnon.isBlank()) {
            throw IllegalStateException("Supabase anon key is not configured (Settings > Developer).")
        }
    }

    private fun authBearer(): String {
        val jwt = jwtProvider().trim()
        return if (jwt.isNotBlank()) jwt else cleanAnon
    }

    override suspend fun pushBatch(table: String, rows: List<RemoteSyncRow>): Boolean {
        if (rows.isEmpty()) return true
        requireConfigured()
        val arr = JSONArray()
        rows.forEach { r ->
            arr.put(
                JSONObject().apply {
                    put("id", r.id)
                    put("user_id", r.userId)
                    put("payload", r.payload)
                    put("version", r.version)
                    put("client_updated_at", r.clientUpdatedAt)
                    put("device_id", r.deviceId)
                    put("deleted", r.deleted)
                }
            )
        }
        val req = Request.Builder()
            .url("$cleanUrl/rest/v1/$table?on_conflict=id")
            .addHeader("apikey", cleanAnon)
            .addHeader("Authorization", "Bearer ${authBearer()}")
            .addHeader("Prefer", "resolution=merge-duplicates")
            .post(arr.toString().toRequestBody("application/json".toMediaType()))
            .build()
        http.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                val errBody = resp.body?.string()?.take(200).orEmpty()
                throw IllegalStateException("Push $table failed (HTTP ${resp.code}): ${errBody.ifBlank { resp.message }}")
            }
            return true
        }
    }

    override suspend fun pullSince(table: String, sinceEpochMs: Long): List<RemoteSyncRow> {
        requireConfigured()
        val req = Request.Builder()
            .url("$cleanUrl/rest/v1/$table?client_updated_at=gt.$sinceEpochMs&order=client_updated_at.asc")
            .addHeader("apikey", cleanAnon)
            .addHeader("Authorization", "Bearer ${authBearer()}")
            .get()
            .build()
        http.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                val errBody = resp.body?.string()?.take(200).orEmpty()
                throw IllegalStateException("Pull $table failed (HTTP ${resp.code}): ${errBody.ifBlank { resp.message }}")
            }
            val body = resp.body?.string() ?: "[]"
            val arr = JSONArray(body)
            return buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    add(
                        RemoteSyncRow(
                            id = o.getString("id"),
                            userId = o.optString("user_id", ""),
                            payload = o.optString("payload", ""),
                            version = o.optInt("version", 1),
                            clientUpdatedAt = o.optLong("client_updated_at", 0L),
                            updatedAt = parseTimestampEpochMs(o.opt("updated_at")),
                            deviceId = o.optString("device_id", ""),
                            deleted = o.optBoolean("deleted", false),
                        )
                    )
                }
            }
        }
    }

    companion object {
        internal fun parseTimestampEpochMs(raw: Any?): Long {
            return when (raw) {
                is Number -> raw.toLong()
                is String -> runCatching { Instant.parse(raw).toEpochMilli() }
                    .recoverCatching { OffsetDateTime.parse(raw).toInstant().toEpochMilli() }
                    .recoverCatching { raw.toLong() }
                    .getOrDefault(0L)
                else -> 0L
            }
        }
    }
}

/**
 * Local-first Outbox/Inbox sync coordinator with E2E encryption and LWW conflict resolution.
 */
class SyncEngine(
    private val db: MondayDatabase,
    private val backend: SyncBackend,
    private val dataKeyProvider: () -> String,
    private val userIdProvider: () -> String,
    private val deviceId: String = "phone",
) {
    private suspend fun enqueuePayload(
        tableName: String,
        rowId: String,
        json: JSONObject,
        version: Int,
        clientUpdatedAt: Long,
        deleted: Boolean,
    ) {
        val encrypted = E2ECrypto.encryptPayload(json.toString(), dataKeyProvider())
        db.outboxDao().enqueue(
            SyncOutboxEntity(
                opId = UUID.randomUUID().toString(),
                tableName = tableName,
                rowId = rowId,
                encryptedPayload = encrypted,
                version = version,
                clientUpdatedAt = clientUpdatedAt,
                deleted = deleted,
            )
        )
    }

    suspend fun saveNoteLocallyAndQueue(
        title: String,
        content: String,
        existingId: String? = null,
        deleted: Boolean = false,
    ): NoteEntity {
        val now = System.currentTimeMillis()
        val id = existingId ?: UUID.randomUUID().toString()
        val prev = db.noteDao().getById(id)
        val nextVersion = (prev?.version ?: 0) + 1
        val entity = NoteEntity(
            id = id,
            title = title,
            content = content,
            userId = userIdProvider(),
            deviceId = deviceId,
            version = nextVersion,
            clientUpdatedAt = now,
            updatedAt = now,
            deleted = deleted,
        )
        db.noteDao().upsert(entity)
        enqueuePayload(
            tableName = "notes",
            rowId = id,
            json = JSONObject().put("title", title).put("content", content),
            version = nextVersion,
            clientUpdatedAt = now,
            deleted = deleted,
        )
        return entity
    }

    suspend fun saveTaskLocallyAndQueue(
        title: String,
        status: String = "todo",
        priority: String = "medium",
        dueAt: String = "",
        existingId: String? = null,
        deleted: Boolean = false,
    ): TaskEntity {
        val now = System.currentTimeMillis()
        val id = existingId ?: UUID.randomUUID().toString()
        val prev = db.taskDao().getById(id)
        val nextVersion = (prev?.version ?: 0) + 1
        val entity = TaskEntity(
            id = id,
            title = title,
            status = status,
            priority = priority,
            dueAt = dueAt,
            userId = userIdProvider(),
            deviceId = deviceId,
            version = nextVersion,
            clientUpdatedAt = now,
            updatedAt = now,
            deleted = deleted,
        )
        db.taskDao().upsert(entity)
        enqueuePayload(
            tableName = "tasks",
            rowId = id,
            json = JSONObject()
                .put("title", title)
                .put("status", status)
                .put("priority", priority)
                .put("dueAt", dueAt),
            version = nextVersion,
            clientUpdatedAt = now,
            deleted = deleted,
        )
        return entity
    }

    suspend fun saveCalendarEventLocallyAndQueue(
        title: String,
        startAtIso: String,
        endAtIso: String = startAtIso,
        source: String = "local",
        existingId: String? = null,
        deleted: Boolean = false,
    ): CalendarEventEntity {
        val now = System.currentTimeMillis()
        val id = existingId ?: UUID.randomUUID().toString()
        val prev = db.calendarDao().getById(id)
        val nextVersion = (prev?.version ?: 0) + 1
        val entity = CalendarEventEntity(
            id = id,
            title = title,
            startAtIso = startAtIso,
            endAtIso = endAtIso,
            source = source,
            userId = userIdProvider(),
            deviceId = deviceId,
            version = nextVersion,
            clientUpdatedAt = now,
            updatedAt = now,
            deleted = deleted,
        )
        db.calendarDao().upsert(entity)
        enqueuePayload(
            tableName = "calendar_events",
            rowId = id,
            json = JSONObject()
                .put("title", title)
                .put("startAtIso", startAtIso)
                .put("endAtIso", endAtIso)
                .put("source", source),
            version = nextVersion,
            clientUpdatedAt = now,
            deleted = deleted,
        )
        return entity
    }

    suspend fun saveExpenseLocallyAndQueue(
        title: String,
        amount: Double,
        category: String = "General",
        spentAtIso: String = "Today",
        existingId: String? = null,
        deleted: Boolean = false,
    ): ExpenseEntity {
        val now = System.currentTimeMillis()
        val id = existingId ?: UUID.randomUUID().toString()
        val prev = db.expenseDao().getById(id)
        val nextVersion = (prev?.version ?: 0) + 1
        val entity = ExpenseEntity(
            id = id,
            title = title,
            amount = amount,
            category = category,
            spentAtIso = spentAtIso,
            userId = userIdProvider(),
            deviceId = deviceId,
            version = nextVersion,
            clientUpdatedAt = now,
            updatedAt = now,
            deleted = deleted,
        )
        db.expenseDao().upsert(entity)
        enqueuePayload(
            tableName = "expenses",
            rowId = id,
            json = JSONObject()
                .put("title", title)
                .put("amount", amount)
                .put("category", category)
                .put("spentAtIso", spentAtIso),
            version = nextVersion,
            clientUpdatedAt = now,
            deleted = deleted,
        )
        return entity
    }

    suspend fun saveReminderLocallyAndQueue(
        title: String,
        triggerAtMillis: Long = 0L,
        completed: Boolean = false,
        existingId: String? = null,
        deleted: Boolean = false,
    ): ReminderEntity {
        val now = System.currentTimeMillis()
        val id = existingId ?: UUID.randomUUID().toString()
        val prev = db.reminderDao().getById(id)
        val nextVersion = (prev?.version ?: 0) + 1
        val entity = ReminderEntity(
            id = id,
            title = title,
            triggerAtMillis = triggerAtMillis,
            completed = completed,
            userId = userIdProvider(),
            deviceId = deviceId,
            version = nextVersion,
            clientUpdatedAt = now,
            updatedAt = now,
            deleted = deleted,
        )
        db.reminderDao().upsert(entity)
        enqueuePayload(
            tableName = "reminders",
            rowId = id,
            json = JSONObject()
                .put("title", title)
                .put("triggerAtMillis", triggerAtMillis)
                .put("completed", completed),
            version = nextVersion,
            clientUpdatedAt = now,
            deleted = deleted,
        )
        return entity
    }

    suspend fun flushOutbox(forceAll: Boolean = false): SyncReport {
        if (forceAll) db.outboxDao().resetRetries()
        val due = db.outboxDao().dueItems()
        if (due.isEmpty()) return SyncReport()
        val uid = userIdProvider().trim()
        if (uid.isBlank() || uid == "local" || !UUID_RE.matches(uid)) {
            return SyncReport(
                failed = due.size,
                error = "Sign in with a valid Supabase user account before syncing (current user_id is '$uid').",
            )
        }
        var flushed = 0
        var failed = 0
        var lastError: String? = null
        val byTable = due.groupBy { it.tableName }
        for ((table, items) in byTable) {
            val rows = items.map {
                RemoteSyncRow(
                    id = it.rowId,
                    userId = uid,
                    payload = it.encryptedPayload,
                    version = it.version,
                    clientUpdatedAt = it.clientUpdatedAt,
                    updatedAt = it.clientUpdatedAt,
                    deviceId = deviceId,
                    deleted = it.deleted,
                )
            }
            val result = runCatching { backend.pushBatch(table, rows) }
            if (result.getOrDefault(false)) {
                items.forEach {
                    db.outboxDao().remove(it.opId)
                    flushed++
                }
            } else {
                lastError = result.exceptionOrNull()?.message ?: "Push failed for $table"
                failed += items.size
                val now = System.currentTimeMillis()
                items.forEach {
                    val backoff = (1L shl it.retryCount.coerceAtMost(6)) * 2_000L
                    db.outboxDao().enqueue(it.copy(retryCount = it.retryCount + 1, nextRetryAt = now + backoff))
                }
            }
        }
        return SyncReport(pushed = flushed, failed = failed, error = lastError)
    }

    suspend fun pullNotesSince(sinceMs: Long): Int = pullTable("notes", sinceMs).first

    suspend fun pullAllSince(sinceMs: Long): SyncReport {
        var totalPulled = 0
        var firstError: String? = null
        for (table in SYNC_TABLES) {
            val (count, err) = pullTable(table, sinceMs)
            totalPulled += count
            if (err != null && firstError == null) {
                firstError = err
            }
        }
        return SyncReport(pulled = totalPulled, error = firstError)
    }

    suspend fun syncAll(sinceMs: Long, forceRetry: Boolean = false): SyncReport {
        val push = flushOutbox(forceAll = forceRetry)
        val pull = pullAllSince(sinceMs)
        return SyncReport(
            pushed = push.pushed,
            pulled = pull.pulled,
            failed = push.failed,
            error = push.error ?: pull.error,
        )
    }

    private suspend fun pullTable(table: String, sinceMs: Long): Pair<Int, String?> {
        val remoteResult = runCatching { backend.pullSince(table, sinceMs) }
        val remote = remoteResult.getOrNull() ?: return 0 to remoteResult.exceptionOrNull()?.message
        var applied = 0
        for (r in remote) {
            val plain = runCatching { E2ECrypto.decryptPayload(r.payload, dataKeyProvider()) }.getOrNull() ?: continue
            val obj = runCatching { JSONObject(plain) }.getOrNull() ?: continue
            val appliedRow = when (table) {
                "notes" -> {
                    val local = db.noteDao().getById(r.id)
                    if (!shouldApplyRemote(r, local?.version, local?.clientUpdatedAt)) false
                    else {
                        db.noteDao().upsert(
                            NoteEntity(
                                id = r.id,
                                title = obj.optString("title", "Note"),
                                content = obj.optString("content", ""),
                                userId = r.userId,
                                deviceId = r.deviceId,
                                version = r.version,
                                clientUpdatedAt = r.clientUpdatedAt,
                                updatedAt = r.updatedAt,
                                deleted = r.deleted,
                            )
                        )
                        true
                    }
                }
                "tasks" -> {
                    val local = db.taskDao().getById(r.id)
                    if (!shouldApplyRemote(r, local?.version, local?.clientUpdatedAt)) false
                    else {
                        db.taskDao().upsert(
                            TaskEntity(
                                id = r.id,
                                title = obj.optString("title", "Task"),
                                status = obj.optString("status", "todo"),
                                priority = obj.optString("priority", "medium"),
                                dueAt = obj.optString("dueAt", ""),
                                userId = r.userId,
                                deviceId = r.deviceId,
                                version = r.version,
                                clientUpdatedAt = r.clientUpdatedAt,
                                updatedAt = r.updatedAt,
                                deleted = r.deleted,
                            )
                        )
                        true
                    }
                }
                "calendar_events" -> {
                    val local = db.calendarDao().getById(r.id)
                    if (!shouldApplyRemote(r, local?.version, local?.clientUpdatedAt)) false
                    else {
                        db.calendarDao().upsert(
                            CalendarEventEntity(
                                id = r.id,
                                title = obj.optString("title", "Event"),
                                startAtIso = obj.optString("startAtIso", "Today"),
                                endAtIso = obj.optString("endAtIso", "Today"),
                                source = obj.optString("source", "synced"),
                                userId = r.userId,
                                deviceId = r.deviceId,
                                version = r.version,
                                clientUpdatedAt = r.clientUpdatedAt,
                                updatedAt = r.updatedAt,
                                deleted = r.deleted,
                            )
                        )
                        true
                    }
                }
                "expenses" -> {
                    val local = db.expenseDao().getById(r.id)
                    if (!shouldApplyRemote(r, local?.version, local?.clientUpdatedAt)) false
                    else {
                        db.expenseDao().upsert(
                            ExpenseEntity(
                                id = r.id,
                                title = obj.optString("title", "Expense"),
                                amount = obj.optDouble("amount", 0.0),
                                category = obj.optString("category", "General"),
                                spentAtIso = obj.optString("spentAtIso", "Today"),
                                userId = r.userId,
                                deviceId = r.deviceId,
                                version = r.version,
                                clientUpdatedAt = r.clientUpdatedAt,
                                updatedAt = r.updatedAt,
                                deleted = r.deleted,
                            )
                        )
                        true
                    }
                }
                "reminders" -> {
                    val local = db.reminderDao().getById(r.id)
                    if (!shouldApplyRemote(r, local?.version, local?.clientUpdatedAt)) false
                    else {
                        db.reminderDao().upsert(
                            ReminderEntity(
                                id = r.id,
                                title = obj.optString("title", "Reminder"),
                                triggerAtMillis = obj.optLong("triggerAtMillis", 0L),
                                completed = obj.optBoolean("completed", false),
                                userId = r.userId,
                                deviceId = r.deviceId,
                                version = r.version,
                                clientUpdatedAt = r.clientUpdatedAt,
                                updatedAt = r.updatedAt,
                                deleted = r.deleted,
                            )
                        )
                        true
                    }
                }
                else -> false
            }
            if (appliedRow) applied++
        }
        return applied to null
    }

    private fun shouldApplyRemote(
        remote: RemoteSyncRow,
        localVersion: Int?,
        localUpdatedAt: Long?,
    ): Boolean {
        if (localVersion == null || localUpdatedAt == null) return true
        return remote.version > localVersion ||
            (remote.version == localVersion && remote.clientUpdatedAt > localUpdatedAt)
    }

    companion object {
        val SYNC_TABLES = listOf("notes", "tasks", "calendar_events", "expenses", "reminders")
        private val UUID_RE = Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    }
}

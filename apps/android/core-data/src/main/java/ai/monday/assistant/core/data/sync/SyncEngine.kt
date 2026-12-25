package ai.monday.assistant.core.data.sync

import ai.monday.assistant.core.data.crypto.E2ECrypto
import ai.monday.assistant.core.data.db.MondayDatabase
import ai.monday.assistant.core.data.db.NoteEntity
import ai.monday.assistant.core.data.db.SyncOutboxEntity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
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
    override suspend fun pushBatch(table: String, rows: List<RemoteSyncRow>): Boolean {
        if (supabaseUrl.isBlank() || anonKey.isBlank() || rows.isEmpty()) return false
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
            .url("${supabaseUrl.trimEnd('/')}/rest/v1/$table?on_conflict=id")
            .addHeader("apikey", anonKey)
            .addHeader("Authorization", "Bearer ${jwtProvider()}")
            .addHeader("Prefer", "resolution=merge-duplicates")
            .post(arr.toString().toRequestBody("application/json".toMediaType()))
            .build()
        return http.newCall(req).execute().use { it.isSuccessful }
    }

    override suspend fun pullSince(table: String, sinceEpochMs: Long): List<RemoteSyncRow> {
        if (supabaseUrl.isBlank() || anonKey.isBlank()) return emptyList()
        val req = Request.Builder()
            .url("${supabaseUrl.trimEnd('/')}/rest/v1/$table?client_updated_at=gt.$sinceEpochMs&order=client_updated_at.asc")
            .addHeader("apikey", anonKey)
            .addHeader("Authorization", "Bearer ${jwtProvider()}")
            .get()
            .build()
        http.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) return emptyList()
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
                            updatedAt = o.optLong("updated_at", 0L),
                            deviceId = o.optString("device_id", ""),
                            deleted = o.optBoolean("deleted", false),
                        )
                    )
                }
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
    suspend fun saveNoteLocallyAndQueue(title: String, content: String, existingId: String? = null): NoteEntity {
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
            deleted = false,
        )
        db.noteDao().upsert(entity)
        val json = JSONObject().put("title", title).put("content", content).toString()
        val encrypted = E2ECrypto.encryptPayload(json, dataKeyProvider())
        db.outboxDao().enqueue(
            SyncOutboxEntity(
                opId = UUID.randomUUID().toString(),
                tableName = "notes",
                rowId = id,
                encryptedPayload = encrypted,
                version = nextVersion,
                clientUpdatedAt = now,
                deleted = false,
            )
        )
        return entity
    }

    suspend fun flushOutbox(): Int {
        val due = db.outboxDao().dueItems()
        if (due.isEmpty()) return 0
        var flushed = 0
        val byTable = due.groupBy { it.tableName }
        for ((table, items) in byTable) {
            val rows = items.map {
                RemoteSyncRow(
                    id = it.rowId,
                    userId = userIdProvider(),
                    payload = it.encryptedPayload,
                    version = it.version,
                    clientUpdatedAt = it.clientUpdatedAt,
                    updatedAt = it.clientUpdatedAt,
                    deviceId = deviceId,
                    deleted = it.deleted,
                )
            }
            val ok = runCatching { backend.pushBatch(table, rows) }.getOrDefault(false)
            if (ok) {
                items.forEach {
                    db.outboxDao().remove(it.opId)
                    flushed++
                }
            } else {
                val now = System.currentTimeMillis()
                items.forEach {
                    val backoff = (1L shl it.retryCount.coerceAtMost(6)) * 2_000L
                    db.outboxDao().enqueue(it.copy(retryCount = it.retryCount + 1, nextRetryAt = now + backoff))
                }
            }
        }
        return flushed
    }

    suspend fun pullNotesSince(sinceMs: Long): Int {
        val remote = runCatching { backend.pullSince("notes", sinceMs) }.getOrDefault(emptyList())
        var applied = 0
        for (r in remote) {
            val local = db.noteDao().getById(r.id)
            val wins = local == null || r.version > local.version ||
                (r.version == local.version && r.clientUpdatedAt > local.clientUpdatedAt)
            if (!wins) continue
            val plain = runCatching { E2ECrypto.decryptPayload(r.payload, dataKeyProvider()) }.getOrNull() ?: continue
            val obj = JSONObject(plain)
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
            applied++
        }
        return applied
    }
}

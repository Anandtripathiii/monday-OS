package ai.monday.assistant.core.data.db

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "notes")
data class NoteEntity(
    @PrimaryKey val id: String,
    val title: String,
    val content: String,
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "tasks")
data class TaskEntity(
    @PrimaryKey val id: String,
    val title: String,
    val status: String = "todo",
    val priority: String = "medium",
    val dueAt: String = "",
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "reminders")
data class ReminderEntity(
    @PrimaryKey val id: String,
    val title: String,
    val triggerAtMillis: Long = 0L,
    val completed: Boolean = false,
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "calendar_events")
data class CalendarEventEntity(
    @PrimaryKey val id: String,
    val title: String,
    val startAtIso: String,
    val endAtIso: String,
    val source: String = "local",
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "expenses")
data class ExpenseEntity(
    @PrimaryKey val id: String,
    val title: String,
    val amount: Double,
    val category: String = "General",
    val spentAtIso: String,
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "history_entries")
data class HistoryEntryEntity(
    @PrimaryKey val id: String,
    val mode: String, // "agent" | "dictation"
    val title: String,
    val subtitle: String = "",
    val rawText: String = "",
    val cleanedText: String = "",
    val finalText: String = "",
    val appName: String = "MONDAY Phone",
    val flaggedWrong: Boolean = false,
    val userId: String = "local",
    val deviceId: String = "phone",
    val version: Int = 1,
    val clientUpdatedAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
    val deleted: Boolean = false,
)

@Entity(tableName = "devices")
data class DeviceEntity(
    @PrimaryKey val id: String,
    val name: String,
    val platform: String,
    val lastSeenAt: Long,
    val isCurrent: Boolean = false,
)

@Entity(tableName = "commands")
data class RemoteCommandEntity(
    @PrimaryKey val id: String,
    val targetDevice: String,
    val tool: String,
    val argsJson: String,
    val requiresConfirm: Boolean = false,
    val status: String = "pending",
    val resultText: String = "",
    val createdAt: Long = System.currentTimeMillis(),
    val expiresAt: Long = System.currentTimeMillis() + 120_000L,
)

@Entity(tableName = "sync_outbox")
data class SyncOutboxEntity(
    @PrimaryKey val opId: String,
    val tableName: String,
    val rowId: String,
    val encryptedPayload: String,
    val version: Int,
    val clientUpdatedAt: Long,
    val deleted: Boolean,
    val retryCount: Int = 0,
    val nextRetryAt: Long = 0L,
)

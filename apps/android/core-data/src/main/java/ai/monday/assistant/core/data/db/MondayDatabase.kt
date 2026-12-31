package ai.monday.assistant.core.data.db

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import kotlinx.coroutines.flow.Flow

@Dao
interface NoteDao {
    @Query("SELECT * FROM notes WHERE deleted = 0 ORDER BY clientUpdatedAt DESC")
    fun observeAll(): Flow<List<NoteEntity>>

    @Query("SELECT * FROM notes WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): NoteEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(note: NoteEntity)
}

@Dao
interface TaskDao {
    @Query("SELECT * FROM tasks WHERE deleted = 0 ORDER BY clientUpdatedAt DESC")
    fun observeAll(): Flow<List<TaskEntity>>

    @Query("SELECT * FROM tasks WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): TaskEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(task: TaskEntity)
}

@Dao
interface ReminderDao {
    @Query("SELECT * FROM reminders WHERE deleted = 0 ORDER BY triggerAtMillis ASC")
    fun observeAll(): Flow<List<ReminderEntity>>

    @Query("SELECT * FROM reminders WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): ReminderEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(reminder: ReminderEntity)
}

@Dao
interface CalendarDao {
    @Query("SELECT * FROM calendar_events WHERE deleted = 0 ORDER BY startAtIso ASC")
    fun observeAll(): Flow<List<CalendarEventEntity>>

    @Query("SELECT * FROM calendar_events WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): CalendarEventEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(event: CalendarEventEntity)
}

@Dao
interface ExpenseDao {
    @Query("SELECT * FROM expenses WHERE deleted = 0 ORDER BY clientUpdatedAt DESC")
    fun observeAll(): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): ExpenseEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(expense: ExpenseEntity)
}

@Dao
interface HistoryDao {
    @Query("SELECT * FROM history_entries WHERE deleted = 0 ORDER BY clientUpdatedAt DESC")
    fun observeAll(): Flow<List<HistoryEntryEntity>>

    @Query("SELECT * FROM history_entries WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): HistoryEntryEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(entry: HistoryEntryEntity)
}

@Dao
interface DeviceDao {
    @Query("SELECT * FROM devices ORDER BY lastSeenAt DESC")
    fun observeAll(): Flow<List<DeviceEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(device: DeviceEntity)
}

@Dao
interface CommandDao {
    @Query("SELECT * FROM commands WHERE status = 'pending' AND expiresAt > :now ORDER BY createdAt ASC")
    fun observePending(now: Long = System.currentTimeMillis()): Flow<List<RemoteCommandEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(cmd: RemoteCommandEntity)
}

@Dao
interface OutboxDao {
    @Query("SELECT * FROM sync_outbox WHERE nextRetryAt <= :now ORDER BY clientUpdatedAt ASC LIMIT 50")
    suspend fun dueItems(now: Long = System.currentTimeMillis()): List<SyncOutboxEntity>

    @Query("SELECT * FROM sync_outbox ORDER BY clientUpdatedAt ASC")
    suspend fun getAll(): List<SyncOutboxEntity>

    @Query("SELECT COUNT(*) FROM sync_outbox")
    fun observePendingCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM sync_outbox")
    suspend fun pendingCount(): Int

    @Query("SELECT COUNT(*) FROM sync_outbox WHERE retryCount > 0")
    suspend fun failedCount(): Int

    @Query("UPDATE sync_outbox SET nextRetryAt = 0, retryCount = 0")
    suspend fun resetRetries()

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun enqueue(item: SyncOutboxEntity)

    @Query("DELETE FROM sync_outbox WHERE opId = :opId")
    suspend fun remove(opId: String)

    @Query("DELETE FROM sync_outbox")
    suspend fun clearAll()
}

@Database(
    entities = [
        NoteEntity::class,
        TaskEntity::class,
        ReminderEntity::class,
        CalendarEventEntity::class,
        ExpenseEntity::class,
        HistoryEntryEntity::class,
        DeviceEntity::class,
        RemoteCommandEntity::class,
        SyncOutboxEntity::class,
    ],
    version = 1,
    exportSchema = false,
)
abstract class MondayDatabase : RoomDatabase() {
    abstract fun noteDao(): NoteDao
    abstract fun taskDao(): TaskDao
    abstract fun reminderDao(): ReminderDao
    abstract fun calendarDao(): CalendarDao
    abstract fun expenseDao(): ExpenseDao
    abstract fun historyDao(): HistoryDao
    abstract fun deviceDao(): DeviceDao
    abstract fun commandDao(): CommandDao
    abstract fun outboxDao(): OutboxDao

    companion object {
        @Volatile
        private var instance: MondayDatabase? = null

        fun get(context: Context): MondayDatabase =
            instance ?: synchronized(this) {
                instance ?: Room.databaseBuilder(
                    context.applicationContext,
                    MondayDatabase::class.java,
                    "monday_sync.db",
                ).build().also { instance = it }
            }
    }
}

package ai.monday.assistant.core.data.sync

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SyncTimestampTest {
    @Test
    fun parsesIsoAndNumericSupabaseTimestamps() {
        val iso = "2026-12-25T11:49:12.000Z"
        assertEquals(1798199352000L, SupabaseRestSyncBackend.parseTimestampEpochMs(iso))

        val offsetIso = "2026-12-25T17:19:12+05:30"
        assertEquals(1798199352000L, SupabaseRestSyncBackend.parseTimestampEpochMs(offsetIso))

        assertEquals(123456789L, SupabaseRestSyncBackend.parseTimestampEpochMs(123456789L))
        assertEquals(123456789L, SupabaseRestSyncBackend.parseTimestampEpochMs("123456789"))
        assertEquals(0L, SupabaseRestSyncBackend.parseTimestampEpochMs(null))
        assertEquals(0L, SupabaseRestSyncBackend.parseTimestampEpochMs("not-a-timestamp"))
        assertTrue(SyncEngine.SYNC_TABLES.containsAll(listOf("notes", "tasks", "calendar_events", "expenses", "reminders")))
    }
}

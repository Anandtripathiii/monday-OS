package ai.monday.assistant.core.data.crypto

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class E2ECryptoSyncTest {
    @Test
    fun twoClientsShareKeyViaQrAndDecryptEachOthersData() {
        // Client A (e.g., PC) generates a random 256-bit data key
        val clientADataKey = E2ECrypto.generateDataKeyBase64()
        val plaintextA = """{"title":"Grocery","content":"Buy milk and coffee"}"""
        val cipherA = E2ECrypto.encryptPayload(plaintextA, clientADataKey)
        assertNotEquals(plaintextA, cipherA)

        // Client A exports QR pairing payload -> Client B (Phone) imports it
        val qrPayload = E2ECrypto.exportPairingQrJson(clientADataKey, deviceId = "pc-1", userId = "user-sub-123")
        val clientBDataKey = E2ECrypto.importPairingQrJson(qrPayload)
        assertEquals(clientADataKey, clientBDataKey)

        // Client B decrypts Client A's data
        val decryptedByB = E2ECrypto.decryptPayload(cipherA, clientBDataKey)
        assertEquals(plaintextA, decryptedByB)

        // Client B encrypts its own note -> Client A decrypts it
        val plaintextB = """{"title":"Phone Note","content":"Call Mom at 6 PM"}"""
        val cipherB = E2ECrypto.encryptPayload(plaintextB, clientBDataKey)
        val decryptedByA = E2ECrypto.decryptPayload(cipherB, clientADataKey)
        assertEquals(plaintextB, decryptedByA)
    }
}

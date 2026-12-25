package ai.monday.assistant.core.data.crypto

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * On-device E2E payload encryption (AES-256-GCM) with Android Keystore key wrapping
 * and QR-transferable 256-bit data key support.
 */
object E2ECrypto {
    private const val KEYSTORE_ALIAS = "monday_e2e_master_v1"
    private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
    private const val GCM_TAG_BITS = 128
    private const val IV_BYTES = 12

    fun generateDataKeyBase64(): String {
        val bytes = ByteArray(32)
        SecureRandom().nextBytes(bytes)
        return Base64.getEncoder().encodeToString(bytes)
    }

    fun encryptPayload(plaintextJson: String, dataKeyBase64: String): String {
        val keyBytes = Base64.getDecoder().decode(dataKeyBase64)
        val key = SecretKeySpec(keyBytes, "AES")
        val iv = ByteArray(IV_BYTES).also { SecureRandom().nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(GCM_TAG_BITS, iv))
        val ciphertext = cipher.doFinal(plaintextJson.toByteArray(Charsets.UTF_8))
        val combined = ByteArray(iv.size + ciphertext.size)
        System.arraycopy(iv, 0, combined, 0, iv.size)
        System.arraycopy(ciphertext, 0, combined, iv.size, ciphertext.size)
        return Base64.getEncoder().encodeToString(combined)
    }

    fun decryptPayload(encoded: String, dataKeyBase64: String): String {
        val combined = Base64.getDecoder().decode(encoded)
        val iv = combined.copyOfRange(0, IV_BYTES)
        val ciphertext = combined.copyOfRange(IV_BYTES, combined.size)
        val keyBytes = Base64.getDecoder().decode(dataKeyBase64)
        val key = SecretKeySpec(keyBytes, "AES")
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(GCM_TAG_BITS, iv))
        return String(cipher.doFinal(ciphertext), Charsets.UTF_8)
    }

    private fun getOrCreateKeystoreMasterKey(): SecretKey {
        val ks = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        (ks.getKey(KEYSTORE_ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        gen.init(
            KeyGenParameterSpec.Builder(
                KEYSTORE_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return gen.generateKey()
    }

    fun wrapDataKeyForStorage(rawDataKeyBase64: String): String {
        val master = getOrCreateKeystoreMasterKey()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, master)
        val ct = cipher.doFinal(rawDataKeyBase64.toByteArray(Charsets.UTF_8))
        val iv = cipher.iv
        val out = ByteArray(1 + iv.size + ct.size)
        out[0] = iv.size.toByte()
        System.arraycopy(iv, 0, out, 1, iv.size)
        System.arraycopy(ct, 0, out, 1 + iv.size, ct.size)
        return Base64.getEncoder().encodeToString(out)
    }

    fun unwrapDataKeyFromStorage(wrappedBase64: String): String {
        val raw = Base64.getDecoder().decode(wrappedBase64)
        val ivLen = raw[0].toInt() and 0xFF
        val iv = raw.copyOfRange(1, 1 + ivLen)
        val ct = raw.copyOfRange(1 + ivLen, raw.size)
        val master = getOrCreateKeystoreMasterKey()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, master, GCMParameterSpec(GCM_TAG_BITS, iv))
        return String(cipher.doFinal(ct), Charsets.UTF_8)
    }

    fun exportPairingQrJson(rawDataKeyBase64: String, deviceId: String, userId: String): String {
        val escapedKey = rawDataKeyBase64.replace("\"", "")
        return """{"app":"MONDAY","v":1,"user_id":"$userId","device_id":"$deviceId","key":"$escapedKey"}"""
    }

    fun importPairingQrJson(qrJson: String): String {
        require(qrJson.contains("\"app\":\"MONDAY\"") || qrJson.contains("\"app\": \"MONDAY\"")) {
            "Not a MONDAY pairing QR payload"
        }
        val m = Regex("\"key\"\\s*:\\s*\"([^\"]+)\"").find(qrJson)
            ?: throw IllegalArgumentException("Missing E2E key in QR payload")
        val key = m.groupValues[1]
        val decoded = Base64.getDecoder().decode(key)
        require(decoded.size == 32) { "Expected 256-bit E2E data key" }
        return key
    }
}

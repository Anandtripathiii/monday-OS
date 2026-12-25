package ai.monday.assistant.core.data.auth

import android.content.Context
import androidx.credentials.CredentialManager
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import java.security.SecureRandom
import android.util.Base64

data class GoogleSignInResult(
    val idToken: String,
    val email: String,
    val displayName: String,
)

class GoogleAuthManager(private val context: Context) {
    private val credentialManager = CredentialManager.create(context)

    private fun randomNonce(): String {
        val b = ByteArray(16)
        SecureRandom().nextBytes(b)
        return Base64.encodeToString(b, Base64.URL_SAFE or Base64.NO_WRAP)
    }

    suspend fun signInWithGoogle(webClientId: String): Result<GoogleSignInResult> {
        if (webClientId.isBlank()) {
            return Result.failure(IllegalStateException("Google Web Client ID not configured"))
        }
        suspend fun attempt(authorizedOnly: Boolean): GoogleSignInResult {
            val opt = GetGoogleIdOption.Builder()
                .setFilterByAuthorizedAccounts(authorizedOnly)
                .setServerClientId(webClientId)
                .setNonce(randomNonce())
                .build()
            val req = GetCredentialRequest.Builder().addCredentialOption(opt).build()
            val resp = credentialManager.getCredential(context, req)
            val cred = GoogleIdTokenCredential.createFrom(resp.credential.data)
            return GoogleSignInResult(
                idToken = cred.idToken,
                email = cred.id,
                displayName = cred.displayName ?: cred.id,
            )
        }

        return runCatching {
            try {
                attempt(authorizedOnly = true)
            } catch (_: NoCredentialException) {
                attempt(authorizedOnly = false)
            }
        }
    }
}

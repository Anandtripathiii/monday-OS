package ai.monday.assistant.core.voice

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import kotlin.math.sqrt

/**
 * 16 kHz mono PCM AudioRecord capture with simple RMS VAD trimming.
 * Runs only when user taps Mic (or explicitly enables foreground wake word).
 */
class AudioCaptureEngine {
    @Volatile private var recording = false
    private var thread: Thread? = null
    private val bufferOut = ByteArrayOutputStream()

    @SuppressLint("MissingPermission")
    fun start(onRmsLevel: (Float) -> Unit) {
        if (recording) return
        val sampleRate = 16000
        val minBuf = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
        ).coerceAtLeast(4096)

        val recorder = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            minBuf,
        )
        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            return
        }

        bufferOut.reset()
        recording = true
        recorder.startRecording()
        thread = Thread({
            val buf = ShortArray(1024)
            try {
                while (recording) {
                    val read = recorder.read(buf, 0, buf.size)
                    if (read > 0) {
                        var sum = 0.0
                        for (i in 0 until read) {
                            val s = buf[i].toInt()
                            sum += s * s
                            bufferOut.write(s and 0xFF)
                            bufferOut.write((s shr 8) and 0xFF)
                        }
                        val rms = (sqrt(sum / read) / 32768.0).toFloat().coerceIn(0f, 1f)
                        onRmsLevel(rms)
                    }
                }
            } finally {
                runCatching { recorder.stop() }
                recorder.release()
            }
        }, "monday-audio-cap").apply { start() }
    }

    fun stopAndGetPcm(): ByteArray {
        recording = false
        thread?.join(600)
        thread = null
        return bufferOut.toByteArray()
    }
}

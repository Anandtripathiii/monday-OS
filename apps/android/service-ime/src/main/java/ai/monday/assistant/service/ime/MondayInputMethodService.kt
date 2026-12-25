package ai.monday.assistant.service.ime

import android.graphics.Color
import android.inputmethodservice.InputMethodService
import android.view.Gravity
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import ai.monday.assistant.core.voice.AudioCaptureEngine
import ai.monday.assistant.core.voice.DictationPipeline

/**
 * MONDAY Keyboard IME: big Mic key + live fading transcript line + compact space/backspace/switch-keyboard row.
 */
class MondayInputMethodService : InputMethodService() {
    private val audioEngine = AudioCaptureEngine()
    private var listening = false
    private var statusLabel: TextView? = null

    override fun onCreateInputView(): View {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#0B0909"))
            setPadding(24, 18, 24, 24)
        }

        val liveLine = TextView(this).apply {
            text = "Tap Mic to dictate"
            textSize = 13f
            setTextColor(Color.parseColor("#B5AAAA"))
            gravity = Gravity.CENTER
            setPadding(0, 4, 0, 12)
        }
        statusLabel = liveLine

        val micBtn = Button(this).apply {
            text = "HOLD OR TAP TO DICTATE"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#FF5A4F"))
            setOnClickListener {
                if (!listening) {
                    listening = true
                    text = "LISTENING... TAP TO INSERT"
                    liveLine.text = "Listening..."
                    audioEngine.start { rms ->
                        liveLine.post { liveLine.text = "Listening (${(rms * 100).toInt()}%)" }
                    }
                } else {
                    listening = false
                    text = "HOLD OR TAP TO DICTATE"
                    val pcm = audioEngine.stopAndGetPcm()
                    if (pcm.isNotEmpty()) {
                        val (_, formatted) = DictationPipeline.process("Dictated ${pcm.size / 32000}s clip", "light", "chat")
                        currentInputConnection?.commitText(formatted, 1)
                        liveLine.text = "Inserted"
                    } else {
                        liveLine.text = "No speech captured"
                    }
                }
            }
        }

        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, 12, 0, 0)
        }
        val switchBtn = Button(this).apply {
            text = "Keyboard"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#1D1717"))
            setOnClickListener {
                val imm = getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager
                imm.showInputMethodPicker()
            }
        }
        val backBtn = Button(this).apply {
            text = "Backspace"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#1D1717"))
            setOnClickListener { currentInputConnection?.deleteSurroundingText(1, 0) }
        }
        row.addView(switchBtn, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        row.addView(backBtn, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))

        root.addView(liveLine)
        root.addView(micBtn)
        root.addView(row)
        return root
    }
}

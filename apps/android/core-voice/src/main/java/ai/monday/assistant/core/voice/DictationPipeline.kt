package ai.monday.assistant.core.voice

/**
 * Shared 3-step dictation cleanup & formatting matching shared/dictation-tests/core_cases.json
 * identically between Python PC backend and Kotlin Android app.
 */
object DictationPipeline {
    private val FILLER_RE = Regex("\\b(umm+|uhh+|err+|ah+|matlab|yaar)\\b", RegexOption.IGNORE_CASE)
    private val SELF_CORRECTION_RE = Regex("\\b[^,.!?\\s]+(?:,\\s*|\\s+)(?:sorry|no|nahi|actually),?\\s+", RegexOption.IGNORE_CASE)
    private val SNAKE_CASE_RE = Regex("^snake\\s+case\\s+(.+)$", RegexOption.IGNORE_CASE)

    fun cleanLight(raw: String): String {
        var s = raw.trim()
        s = FILLER_RE.replace(s, "")
        s = s.replace(Regex("\\s+"), " ").trim()
        s = SELF_CORRECTION_RE.replace(s, "")
        s = s.replace(Regex("\\s+"), " ").trim()
        return s.trimStart(',', ' ').trim()
    }

    fun formatForApp(cleaned: String, appCategory: String = "chat"): String {
        val raw = cleaned.trim()
        if (raw.isEmpty()) return ""

        if (appCategory.equals("code", ignoreCase = true)) {
            val m = SNAKE_CASE_RE.matchEntire(raw)
            if (m != null) {
                return m.groupValues[1].trim().lowercase().replace(Regex("\\s+"), "_")
            }
            return raw
        }

        val lines = raw.split(Regex("\\s+new\\s+line\\s+", RegexOption.IGNORE_CASE))
            .map { seg ->
                val t = seg.trim()
                if (t.isEmpty()) "" else t[0].uppercaseChar() + t.substring(1)
            }
            .filter { it.isNotEmpty() }

        val joined = lines.joinToString("\n")
        return if (joined.isNotEmpty() && !joined.last().let { it == '.' || it == '!' || it == '?' }) {
            "$joined."
        } else {
            joined
        }
    }

    fun process(raw: String, level: String = "light", appCategory: String = "chat"): Pair<String, String> {
        val cleaned = if (level.equals("none", ignoreCase = true)) raw.trim() else cleanLight(raw)
        val formatted = formatForApp(cleaned, appCategory)
        return cleaned to formatted
    }
}

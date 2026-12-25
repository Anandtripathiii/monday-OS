package ai.monday.assistant.core.voice

import org.junit.Assert.assertEquals
import org.junit.Test

class DictationPipelineTest {
    @Test
    fun matchesSharedCoreCases() {
        val (c1, f1) = DictationPipeline.process("umm Tuesday, sorry, Friday send my link pls", "light", "chat")
        assertEquals("Friday send my link pls", c1)
        assertEquals("Friday send my link pls.", f1)

        val (c2, f2) = DictationPipeline.process("yaar kal nahi, parso 3 baje meeting rakhna", "light", "chat")
        assertEquals("parso 3 baje meeting rakhna", c2)
        assertEquals("Parso 3 baje meeting rakhna.", f2)

        val (_, f3) = DictationPipeline.process("buy milk new line call mom new line pay rent", "light", "notes")
        assertEquals("Buy milk\nCall mom\nPay rent.", f3)

        val (_, f4) = DictationPipeline.process("snake case user auth token", "light", "code")
        assertEquals("user_auth_token", f4)
    }
}

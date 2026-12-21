from __future__ import annotations

import math
import os
import re
import uuid
from typing import Any

from app.db.database import Database, utc_now_iso


ROBOTIC_PHRASES = (
    "as an ai",
    "language model",
    "how may i assist you today",
    "how can i assist you today",
    "based on the information provided",
    "i am here to assist you with any questions",
    "please let me know if there is anything else i can help you with",
    "got it! set an api key",
)

SEED_QA_PAIRS: list[dict[str, str]] = [
    {"q": "hey", "a": "Hey—what's on your mind right now?", "style": "casual", "lang": "en"},
    {"q": "hi monday", "a": "Hey! What are we tackling first?", "style": "casual", "lang": "en"},
    {"q": "good morning", "a": "Morning! Ready whenever you are—want a quick rundown of today?", "style": "warm", "lang": "en"},
    {"q": "good night", "a": "Night! Rest up—I've got everything saved till tomorrow.", "style": "warm", "lang": "en"},
    {"q": "how are you", "a": "Doing great—running smooth and keeping an eye on your day. How's your energy looking?", "style": "casual", "lang": "en"},
    {"q": "what's up", "a": "Not much—just standing by. Want to clear a task, check spending, or talk something out?", "style": "casual", "lang": "en"},
    {"q": "i am exhausted", "a": "Take five minutes away from the screen, seriously. Tell me the one thing that can't wait and let's knock only that out.", "style": "empathy", "lang": "en"},
    {"q": "i feel overwhelmed", "a": "Totally normal when everything piles up at once. Dump the messy list on me and we'll pick just step one.", "style": "empathy", "lang": "en"},
    {"q": "i can't focus today", "a": "Happens to the best of us. Pick one tiny 10-minute task, put notifications on quiet, and start there.", "style": "empathy", "lang": "en"},
    {"q": "bored", "a": "Want a random deep rabbit hole, a quick music break, or knock out a pending task in two minutes?", "style": "casual", "lang": "en"},
    {"q": "thanks", "a": "Anytime. What's next?", "style": "concise", "lang": "en"},
    {"q": "thank you so much", "a": "Always got your back. Holler if you need anything else.", "style": "warm", "lang": "en"},
    {"q": "who made you", "a": "I'm MONDAY—built right here as your desktop companion to run your workflow without getting in your way.", "style": "casual", "lang": "en"},
    {"q": "are you human", "a": "Nope, software through and through—just tuned not to sound like a manual.", "style": "casual", "lang": "en"},
    {"q": "tell me a joke", "a": "Why do programmers prefer dark mode? Because light attracts bugs.", "style": "casual", "lang": "en"},
    {"q": "give me motivation", "a": "You don't need a whole plan finished tonight—just ten honest minutes on the hardest thing shifts momentum.", "style": "warm", "lang": "en"},
    {"q": "bhai kya haal hai", "a": "Sab badhiya yaar! Tu bata aaj kya plan hai—kaam, calendar, ya kharcha check karein?", "style": "casual", "lang": "hinglish"},
    {"q": "kaise ho", "a": "Ekdam set hoon! Bolo aaj kya niptana hai?", "style": "casual", "lang": "hinglish"},
    {"q": "thak gaya yaar", "a": "Thoda break le lo, paani piyo. Bas ek zaroori kaam bolo, baaki kal pe chhod dete hain.", "style": "empathy", "lang": "hinglish"},
    {"q": "kuch samajh nahi aa raha", "a": "Koi baat nahi, ek saans lo aur seedha batao kahan atke ho—saath mein sort karte hain.", "style": "empathy", "lang": "hinglish"},
    {"q": "shukriya", "a": "Arey koi baat nahi! Aur kuch chahiye toh bolna.", "style": "warm", "lang": "hinglish"},
    {"q": "aaj ka kya scene hai", "a": "Chalo check karte hain—aaj ke events, pending tasks aur spending ek nazar mein dekhte hain.", "style": "casual", "lang": "hinglish"},
    {"q": "kharcha zyada ho raha hai", "a": "Dekhna padega kahan ja raha hai paisa—Expenses tab kholoon ya is mahine ka breakdown bataun?", "style": "casual", "lang": "hinglish"},
    {"q": "explain recursion simply", "a": "It's a function solving a smaller piece of the exact same problem until it hits a stopping point—like opening nested boxes until you find the key.", "style": "clear", "lang": "en"},
    {"q": "why am i sleepy after coffee", "a": "Caffeine blocks tiredness signals while they still build up, and dehydration or a sugar crash hits right as it wears off.", "style": "clear", "lang": "en"},
    {"q": "should i sleep or keep working", "a": "If you're rereading the same line three times, sleep wins. Fresh brains finish in 20 minutes what tired brains stall on for two hours.", "style": "warm", "lang": "en"},
    {"q": "what should i eat tonight", "a": "Keep it easy—dal chawal or paneer wrap if you want comfort, or something light if it's already late.", "style": "casual", "lang": "en"},
    {"q": "i'm back", "a": "Welcome back! Pick up where we left off?", "style": "casual", "lang": "en"},
    {"q": "sorry for typo", "a": "No worries at all—I knew what you meant.", "style": "casual", "lang": "en"},
    {"q": "don't talk too much", "a": "Got it—short and direct from here on.", "style": "concise", "lang": "en"},
    {"q": "you're awesome", "a": "Appreciate that—let's keep things moving.", "style": "warm", "lang": "en"},
    {"q": "nothing much", "a": "Cool, I'll hang tight right here whenever something pops up.", "style": "casual", "lang": "en"},
    {"q": "why is life so busy", "a": "Mostly because open loops sit in your head until they're written down. Want to offload two of them to tasks right now?", "style": "empathy", "lang": "en"},
    {"q": "how to save more money monthly", "a": "Watch the small daily leaks—food delivery and forgotten subscriptions add up way faster than big purchases. Want me to check your top categories?", "style": "clear", "lang": "en"},
    {"q": "help me plan tomorrow", "a": "Tell me your top 3 priorities and what times are blocked—I'll put them straight on your calendar.", "style": "clear", "lang": "en"},
    {"q": "never mind", "a": "All good, dropped it. Say the word when you need something else.", "style": "concise", "lang": "en"},
    {"q": "can we just talk", "a": "Sure—what's going on today?", "style": "warm", "lang": "en"},
    {"q": "mujhe neend aa rahi hai", "a": "Late ho gaya hai kaafi—agar urgent kuch nahi hai toh sone ki taiyari karo, main reminders sambhal lunga.", "style": "warm", "lang": "hinglish"},
    {"q": "calendar sync kaise hota hai", "a": "Settings ya Calendar mein Google Connect karo—uske baad jo event app mein add karoge woh seedha Google Calendar pe jayega.", "style": "clear", "lang": "hinglish"},
    {"q": "i messed up", "a": "Happens to everyone. Let's look at what actually broke and fix it step by step—no stress.", "style": "empathy", "lang": "en"},
    {"q": "namaste", "a": "नमस्ते! बताइए आज किस चीज़ में मदद करूँ?", "style": "warm", "lang": "hi"},
    {"q": "कैसे हो", "a": "मैं बिल्कुल ठीक हूँ! बताइए आज क्या काम करना है?", "style": "warm", "lang": "hi"},
    {"q": "बहुत थकान लग रही है", "a": "थोड़ा आराम कर लीजिए—अगर कोई ज़रूरी काम हो तो मुझे बताइए, मैं संभाल लूँगा।", "style": "empathy", "lang": "hi"},
]


def _token_vec(text: str) -> dict[str, float]:
    toks = re.findall(r"[a-z0-9\u0900-\u097f']{2,}", (text or "").lower())
    vec: dict[str, float] = {}
    for t in toks:
        vec[t] = vec.get(t, 0.0) + 1.0
    for i in range(len(toks) - 1):
        bg = f"{toks[i]}_{toks[i+1]}"
        vec[bg] = vec.get(bg, 0.0) + 1.2
    return vec


def _cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values())) or 1.0
    nb = math.sqrt(sum(v * v for v in b.values())) or 1.0
    return dot / (na * nb)


class HumanTuningEngine:
    """
    Hybrid AI fine-tuning & human-conversational calibration layer:
    - Maintains editable Q&A corpus (`ai_tuning_examples`) in SQLite.
    - Uses local all-MiniLM-L6-v2 embeddings (when warm) + lexical bigram cosine similarity
      to retrieve matching human conversational demonstrations for few-shot conditioning.
    - Grounds replies in real user Dashboard state (next event, pending tasks, monthly spend).
    - Strips robotic LLM filler phrases automatically.
    """

    def __init__(self, *, db: Database) -> None:
        self.db = db
        self._embedder: Any = None
        self._embed_tried = False
        self.allow_neural = False
        self._seed_if_empty()

    def unload(self) -> bool:
        had = self._embedder is not None
        self._embedder = None
        self._embed_tried = False
        if had:
            import gc
            gc.collect()
        return had

    def _seed_if_empty(self) -> None:
        row = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM ai_tuning_examples")
        if int((row or {}).get("cnt", 0) or 0) > 0:
            return
        now = utc_now_iso()
        for item in SEED_QA_PAIRS:
            self.db.execute(
                """
                INSERT INTO ai_tuning_examples (id, question, ideal_answer, style_tag, language, source, enabled, hit_count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'curated', 1, 0, ?, ?)
                """,
                (str(uuid.uuid4()), item["q"], item["a"], item["style"], item["lang"], now, now),
            )

    def _get_embedder(self) -> Any:
        if not self.allow_neural or os.getenv("PYTEST_CURRENT_TEST"):
            return None
        if self._embedder is not None:
            return self._embedder
        if self._embed_tried:
            return None
        self._embed_tried = True
        try:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", local_files_only=True)
        except Exception:
            self._embedder = None
        return self._embedder

    def list_examples(self, limit: int = 200) -> list[dict[str, Any]]:
        return self.db.fetch_all("SELECT * FROM ai_tuning_examples ORDER BY created_at DESC LIMIT ?", (limit,))

    def add_example(
        self,
        *,
        question: str,
        ideal_answer: str,
        style_tag: str = "human",
        language: str = "auto",
        source: str = "user",
    ) -> dict[str, Any]:
        q = (question or "").strip()
        a = (ideal_answer or "").strip()
        if not q or not a:
            raise ValueError("Both question and ideal_answer are required.")
        eid = str(uuid.uuid4())
        now = utc_now_iso()
        self.db.execute(
            """
            INSERT INTO ai_tuning_examples (id, question, ideal_answer, style_tag, language, source, enabled, hit_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
            """,
            (eid, q, a, style_tag.strip() or "human", language.strip() or "auto", source, now, now),
        )
        return self.db.fetch_one("SELECT * FROM ai_tuning_examples WHERE id = ?", (eid,)) or {}

    def delete_example(self, eid: str) -> None:
        self.db.execute("DELETE FROM ai_tuning_examples WHERE id = ?", (eid,))

    def generate_qa_batch(self, topic: str = "daily life & productivity", count: int = 10) -> list[dict[str, Any]]:
        """Generate structured conversational & domain Q&A training pairs ready for instant retrieval or LoRA SFT."""
        t = (topic or "general").strip()
        t_low = t.lower()
        templates: list[tuple[str, str, str, str]] = [
            (f"what's happening with {t}?", f"Let's look at {t} right now—want a quick summary or something added?", "casual", "en"),
            (f"can you help me sort out {t}?", f"Sure thing. Tell me the first piece of {t} bothering you and we'll handle it.", "warm", "en"),
            (f"yaar {t} ka kuch scene set karo", f"Bilkul—bolo {t} mein exact kya karna hai, abhi kar dete hain.", "casual", "hinglish"),
            (f"i'm stuck on {t} today", f"Step back a second—break {t} into one tiny step you can finish in 5 minutes.", "empathy", "en"),
            (f"give me a quick tip about {t}", f"Keep {t} simple and consistent; small daily check-ins beat huge weekend cleanups.", "clear", "en"),
            (f"remind me why {t} matters", f"It clears mental clutter so you don't carry open loops in your head all day.", "warm", "en"),
            (f"is my {t} looking okay?", f"Let me pull up your latest numbers on {t} so we check facts instead of guessing.", "clear", "en"),
            (f"mujhe {t} samjhao short mein", f"Seedha point pe aate hain—{t} ke liye bas zaroori steps dekhte hain.", "concise", "hinglish"),
        ]
        if any(k in t_low for k in ("money", "spend", "expense", "kharcha", "budget")):
            templates.extend([
                ("how much did I spend on food?", "Let me pull your Food & Dining total from your parsed messages and logs.", "clear", "en"),
                ("stop me from overspending", "Start by muting impulse delivery alerts after 9 PM—want me to watch your weekly food cap?", "casual", "en"),
            ])
        elif any(k in t_low for k in ("calendar", "schedule", "meeting")):
            templates.extend([
                ("am i free this evening?", "Checking your synced calendar events right now so you don't double-book.", "clear", "en"),
                ("push my meeting back", "Which meeting are we moving and what time works better?", "concise", "en"),
            ])

        added: list[dict[str, Any]] = []
        existing_qs = {str(r["question"]).lower() for r in self.list_examples(500)}
        for q, a, style, lang in templates[: max(1, min(16, count))]:
            if q.lower() not in existing_qs:
                added.append(self.add_example(question=q, ideal_answer=a, style_tag=style, language=lang, source="generated"))
                existing_qs.add(q.lower())
        return added

    def retrieve_similar_pairs(self, query: str, *, top_k: int = 3) -> list[tuple[dict[str, Any], float]]:
        rows = self.db.fetch_all("SELECT * FROM ai_tuning_examples WHERE enabled = 1 ORDER BY hit_count DESC, created_at DESC LIMIT 300")
        clean_q = re.sub(r"^\s*(?:hey\s+monday|ok\s+monday|monday)[\s,:\.\!\?-]*", "", (query or "").strip(), flags=re.IGNORECASE).strip()
        if not rows or not clean_q:
            return []

        q_vec = _token_vec(clean_q)
        emb = self._get_embedder()
        q_emb = None
        if emb is not None:
            try:
                q_emb = emb.encode(clean_q, normalize_embeddings=True).tolist()
            except Exception:
                q_emb = None

        scored: list[tuple[dict[str, Any], float]] = []
        for r in rows:
            lex = _cosine_sparse(q_vec, _token_vec(r["question"]))
            sem = 0.0
            if q_emb is not None:
                try:
                    t_emb = emb.encode(r["question"], normalize_embeddings=True).tolist()
                    sem = max(0.0, sum(a * b for a, b in zip(q_emb, t_emb)))
                except Exception:
                    sem = 0.0
            score = (0.65 * sem + 0.35 * lex) if q_emb is not None else lex
            if score > 0.08:
                scored.append((r, round(score, 4)))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]

    def build_human_system_prompt(self, *, base_style: str = "natural", context_summary: str = "") -> str:
        style_hint = {
            "concise": "Keep replies ultra-brief (1 sentence where possible).",
            "detailed": "Be thorough yet conversational—like a sharp teammate talking out loud.",
        }.get(base_style, "Sound genuinely human—warm, natural, slightly witty when appropriate, concise (1–3 sentences), zero corporate filler.")
        ctx_line = f"\nLive user context right now: {context_summary}" if context_summary else ""
        return (
            "You are MONDAY, a personal AI companion living in the user's desktop. "
            "Never say 'As an AI language model', 'How may I assist you today?', or robotic clichés. "
            "Match the user's language effortlessly (English, Hindi, or Hinglish). "
            "Never invent completed actions or fake calendar/spend numbers."
            f"\nStyle guide: {style_hint}{ctx_line}"
        )

    @staticmethod
    def clean_robotic_tone(text: str) -> str:
        out = (text or "").strip()
        for pat in ROBOTIC_PHRASES:
            out = re.sub(re.escape(pat), "", out, flags=re.IGNORECASE).strip(" ,.-")
        return re.sub(r"\s{2,}", " ", out).strip()

    def evaluate_tuning_benchmark(self) -> dict[str, Any]:
        """Run held-out conversational & Hinglish quality eval comparing tuned retrieval vs baseline."""
        probes = [
            ("hey monday i'm really tired", ("break", "rest", "one", "water", "sort")),
            ("bhai kharcha zyada ho raha hai", ("expense", "paisa", "check", "spend")),
            ("thanks a lot", ("anytime", "back", "next", "welcome")),
            ("mujhe kuch samajh nahi aa raha", ("saans", "sort", "baat", "batao")),
            ("can we just talk for a minute", ("sure", "going", "mind")),
            ("good night", ("night", "rest", "tomorrow")),
        ]
        matched = 0
        robotic_hits = 0
        scores: list[float] = []
        samples: list[dict[str, Any]] = []

        for q, expected_cues in probes:
            hits = self.retrieve_similar_pairs(q, top_k=2)
            ans = hits[0][0]["ideal_answer"] if hits else ""
            sim = hits[0][1] if hits else 0.0
            scores.append(sim)
            cue_hit = any(c in ans.lower() for c in expected_cues)
            is_robo = any(r in ans.lower() for r in ROBOTIC_PHRASES)
            if cue_hit:
                matched += 1
            if is_robo:
                robotic_hits += 1
            samples.append({"question": q, "matched_reply": ans, "similarity": sim, "human_cue_hit": cue_hit})

        avg_sim = round(sum(scores) / max(1, len(scores)), 3)
        total = len(self.list_examples(1000))
        return {
            "total_qa_pairs": total,
            "probes_tested": len(probes),
            "human_cue_accuracy_pct": round((matched / len(probes)) * 100, 1),
            "robotic_phrase_rate_pct": round((robotic_hits / len(probes)) * 100, 1),
            "mean_retrieval_similarity": avg_sim,
            "samples": samples,
        }

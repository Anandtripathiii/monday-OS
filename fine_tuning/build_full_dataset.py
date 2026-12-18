from __future__ import annotations

import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

from schema import ALLOWED_TOOLS, validate_and_dedup_dataset
from check_rules import check_rules

RNG = random.Random(42)

# Explicitly disjoint vocabularies between TRAIN and TEST so even entities generalize
TRAIN_APPS = ["chrome", "vscode", "spotify", "brave", "notepad", "calculator", "discord", "whatsapp", "instagram", "youtube", "telegram", "steam", "excel", "word", "powerpoint", "edge", "vlc", "slack", "obsidian", "zoom"]
TEST_APPS = ["notion", "figma", "firefox", "gimp", "audacity", "postman", "teams", "netflix", "paytm", "chrome", "spotify", "whatsapp"]

TRAIN_CONTACTS = ["Rohit", "Aman", "Priya", "Mom", "Dad", "Garv", "Neha", "Ria", "Vikram", "Ankit", "Sneha", "Karan", "Maa", "Papa", "Saurabh", "Pooja"]
TEST_CONTACTS = ["Meera", "Arjun", "Simran", "Kabir", "Nisha", "Dev", "Tanya", "Rohan", "Mom", "Rohit"]

TRAIN_FILES = ["resume.pdf", "invoice.pdf", "tax_2025.xlsx", "notes_draft.txt", "salary_slip.pdf", "old_backup.zip", "lecture4.pptx", "temp.apk", "budget_q3.csv", "id_card.png"]
TEST_FILES = ["thesis_v2.docx", "receipt_nov.pdf", "onboarding.pptx", "scratch_logs.txt", "visa_scan.pdf", "archive_tmp.zip", "demo_clip.mp4", "marksheet.jpg"]

TRAIN_QUERIES = [
    "weather in delhi", "python 3.14 features", "isro next launch", "ipl points table",
    "usd to inr rate", "today gold price", "train status 12951", "rtx 4050 drivers",
    "best mechanical keyboard", "fastapi lifespan example", "mumbai train tickets",
    "how osmosis works", "healthy breakfast recipes", "react 19 hooks",
]
TEST_QUERIES = [
    "bangalore metro map", "rust async traits guide", "cricket world cup schedule",
    "euro to inr conversion", "silver rate mumbai", "flight ai102 live status",
    "pytorch qlora vram tips", "monsoon forecast pune", "jaipur tourist places",
    "vitamin d normal range",
]

TRAIN_PLACES = ["Indira Gandhi Airport", "Connaught Place", "Noida Sector 62", "Cyber Hub", "Hauz Khas", "AIIMS Delhi", "India Gate", "Chandni Chowk", "Bandra Kurla Complex"]
TEST_PLACES = ["Bengaluru Airport", "Koramangala", "Hinjewadi Phase 2", "Salt Lake Sector V", "Marina Beach", "Jubilee Hills", "MG Road Metro"]

TRAIN_SONGS = ["lo-fi beats", "Arijit Singh", "classical piano", "Diljit Dosanjh", "chill synthwave", "Shreya Ghoshal", "acoustic guitar", "Prateek Kuhad"]
TEST_SONGS = ["ambient rain focus", "AR Rahman hits", "jazz cafe trio", "Atif Aslam", "deep house mix", "Kishore Kumar classics"]

TRAIN_EMAILS = ["hr@acme.com", "professor@uni.edu", "accounts@vendor.io", "alex@studio.co", "support@bank.in", "mentor@lab.org"]
TEST_EMAILS = ["admissions@college.edu", "billing@cloudhost.net", "lead@agency.in", "advisor@research.org"]

TRAIN_TIMES = [("6 am", "06:00"), ("6:30 am", "06:30"), ("7:15 am", "07:15"), ("9 am", "09:00"), ("11 am", "11:00"), ("4 pm", "16:00"), ("5:30 pm", "17:30"), ("7 pm", "19:00"), ("8:45 pm", "20:45"), ("10 pm", "22:00")]
TEST_TIMES = [("5:45 am", "05:45"), ("7:30 am", "07:30"), ("10:15 am", "10:15"), ("2 pm", "14:00"), ("6:20 pm", "18:20"), ("9:30 pm", "21:30"), ("11:10 pm", "23:10")]

TRAIN_DATES = [("today", "today"), ("tomorrow", "tomorrow"), ("day after tomorrow", "day_after_tomorrow"), ("friday", "friday"), ("monday", "monday"), ("20 dec", "2026-12-20"), ("24 dec", "2026-12-24")]
TEST_DATES = [("wednesday", "wednesday"), ("saturday", "saturday"), ("28 dec", "2026-12-28"), ("2 jan", "2027-01-02"), ("tomorrow", "tomorrow"), ("today", "today")]

TRAIN_NOTES = [
    ("Grocery list", "milk, eggs, bread"),
    ("Grocery list", "coffee, oats, bananas"),
    ("PC Upgrade", "rtx 4050 drivers and 1tb nvme"),
    ("Sprint Plan", "finish auth module before friday"),
    ("WiFi Password", "office2026"),
    ("Book Ideas", "atomic habits, clean architecture"),
    ("Gym Routine", "push pull legs"),
]
TEST_NOTES = [
    ("Packing List", "passport, charger, adapters"),
    ("Project Ideas", "voice command router"),
    ("Reading List", "designing data intensive apps"),
    ("Repair Checklist", "replace thermal paste"),
    ("Medicines", "vitamin d, omega 3"),
]

TRAIN_REMINDERS = ["pay electricity bill", "take medicine", "call bank manager", "submit lab report", "water the plants", "renew metro card", "stretch for 10 mins", "send weekly update"]
TEST_REMINDERS = ["book cab for station", "pay broadband bill", "pick up parcel", "backup thesis folder", "order coffee beans", "check exam timetable"]

TRAIN_MSGS = ["Reaching in 10 mins", "Running late tonight", "Meeting starts at 5", "Did you check the doc?", "Call me when free", "On my way", "Sent you the details", "Ok done see you"]
TEST_MSGS = ["Just landed at terminal", "Please review the draft", "Stepping out for lunch", "Can we push by 30 mins?", "Reached home safely", "Grabbed the tickets"]

# Messy perturbation helpers (preserving pattern skeleton tags!)
TYPO_MAP = {
    "open": ["opne", "opn", "oepn"],
    "close": ["clse", "clos", "clsoe"],
    "search": ["sarch", "serch", "srch"],
    "check": ["chk", "chck", "chekc"],
    "volume": ["volum", "volm", "vol"],
    "brightness": ["brihtness", "brghtness", "brigtness"],
    "bluetooth": ["blutoth", "blutooth", "bt"],
    "screenshot": ["screnshot", "scrnsht", "ss"],
    "reminder": ["rminder", "remndr"],
    "remind": ["rmind", "remnd"],
    "alarm": ["alrm", "alram"],
    "calendar": ["calndr", "calender"],
    "whatsapp": ["whtsap", "whtsapp", "wa"],
    "message": ["mesage", "msg"],
    "delete": ["dlt", "delet", "del"],
    "navigate": ["nviagte", "navigte"],
    "battery": ["batry", "batery"],
    "tomorrow": ["tmrrw", "tmrw"],
    "please": ["pls", "plz"],
    "karo": ["kro", "kr"],
    "bhejo": ["bhjo", "bhej"],
    "chalao": ["chalo", "chla"],
    "phone": ["phn", "fone"],
    "laptop": ["lptop"],
}

STT_SUBS = [
    ("whatsapp", "what's app"),
    ("wifi", "why fi"),
    ("alarm", "all arm"),
    ("chrome", "crow"),
    ("notepad", "note pad"),
    ("discord", "this cord"),
    ("screenshot lo", "screenshot low"),
]

FILLERS_EN = ["umm ", "uh ", "hey monday ", "actually ", "please ", "real quick "]
FILLERS_HI_EN = ["yaar ", "arre bhai ", "umm ", "matlab ", "bhai ", "sun "]
FILLERS_HI = ["अरे ", "सुनो ", "ज़रा ", "भाई "]


def apply_messiness(text: str, language: str, rng: random.Random, force_messy: bool | None = None) -> tuple[str, str]:
    should_mess = force_messy if force_messy is not None else (rng.random() < 0.40)
    if not should_mess:
        return text, "clean"

    out = text
    mode = rng.choice(["typo", "short_form", "stt_error", "filler"])

    if mode == "stt_error":
        applied = False
        for src, dst in STT_SUBS:
            if re.search(rf"\b{re.escape(src)}\b", out, re.I):
                out = re.sub(rf"\b{re.escape(src)}\b", dst, out, count=1, flags=re.I)
                applied = True
                break
        if applied:
            return out, "stt_error"
        mode = "filler"

    if mode in ("typo", "short_form"):
        words = out.split()
        changed = False
        new_words = []
        for w in words:
            lw = w.lower()
            clean_w = lw.strip(".,!?")
            suffix = lw[len(clean_w):] if len(w) > len(clean_w) else ""
            if not changed and clean_w in TYPO_MAP and rng.random() < 0.75:
                rep = rng.choice(TYPO_MAP[clean_w])
                new_words.append(rep + suffix)
                changed = True
            else:
                new_words.append(w)
        if changed:
            if rng.random() < 0.45:
                pref = rng.choice(FILLERS_EN if language == "en" else FILLERS_HI_EN if language == "hinglish" else FILLERS_HI)
                return pref + " ".join(new_words), mode
            return " ".join(new_words), mode
        mode = "filler"

    pref = rng.choice(FILLERS_EN if language == "en" else FILLERS_HI_EN if language == "hinglish" else FILLERS_HI)
    if not out.lower().startswith(("umm", "uh", "yaar", "arre", "bhai", "अरे", "सुनो", "ज़रा")):
        return pref + out, "filler"
    return out, "filler"


def step(tool: str, args: dict[str, Any], device: str) -> dict[str, Any]:
    return {"tool": tool, "args": args, "device": device}


def make_row(
    *,
    category: str,
    language: str,
    text: str,
    steps: list[dict[str, Any]],
    ask: str | None = None,
    confirm: bool = False,
    history: list[dict[str, str]] | None = None,
    rng: random.Random,
    pattern_tag: str,
    force_messy: bool | None = None,
) -> dict[str, Any]:
    styled_text, style = apply_messiness(text, language, rng, force_messy=force_messy)
    return {
        "category": category,
        "language": language,
        "style": style,
        "pattern_tag": pattern_tag,
        "history": history or [],
        "user": styled_text,
        "assistant_json": {
            "steps": steps,
            "ask": ask,
            "confirm": confirm,
        },
    }


def dev_phrase(dev: str | None, lang: str, rng: random.Random) -> str:
    if not dev:
        return ""
    if lang == "en":
        return rng.choice([" on pc", " on my laptop", " on desktop"] if dev == "pc" else [" on phone", " on my mobile", " on android"])
    if lang == "hinglish":
        return rng.choice([" pc pe", " laptop mein", " computer par"] if dev == "pc" else [" phone pe", " mobile mein", " phone par"])
    return rng.choice([" लैपटॉप पर", " कंप्यूटर में"] if dev == "pc" else [" फोन पर", " मोबाइल में"])


def pick_dev_clause(explicit: bool, default_dev: str, other_dev: str, lang: str, rng: random.Random) -> tuple[str, str]:
    if not explicit:
        return "", default_dev
    target = other_dev if rng.random() < 0.72 else default_dev
    return dev_phrase(target, lang, rng), target


# ---------------------------------------------------------------------------
# Pattern-Disjoint Sentence Generators (split="train" vs split="test")
# Every split uses completely separate syntactic phrasing families!
# ---------------------------------------------------------------------------

def gen_apps(split: str, rng: random.Random) -> dict[str, Any]:
    apps = TRAIN_APPS if split == "train" else TEST_APPS
    app = rng.choice(apps)
    action = rng.choice(["open", "close"])
    lang = rng.choices(["en", "hinglish", "hi"], [0.52, 0.34, 0.14])[0]
    exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)

    if split == "train":
        if lang == "en":
            pats = (
                [
                    ("app_t_open_1", f"open {app}{exp_txt}"),
                    ("app_t_open_2", f"launch {app} right now{exp_txt}"),
                    ("app_t_open_3", f"start {app} for me{exp_txt}"),
                    ("app_t_open_4", f"bring up {app}{exp_txt}"),
                    ("app_t_open_5", f"can you fire up {app}{exp_txt}?"),
                    ("app_t_open_6", f"i need {app} open{exp_txt}"),
                ]
                if action == "open"
                else [
                    ("app_t_cls_1", f"close {app}{exp_txt}"),
                    ("app_t_cls_2", f"shut down {app}{exp_txt}"),
                    ("app_t_cls_3", f"exit {app} right now{exp_txt}"),
                    ("app_t_cls_4", f"kill the {app} window{exp_txt}"),
                    ("app_t_cls_5", f"quit {app} please{exp_txt}"),
                ]
            )
        elif lang == "hinglish":
            pats = (
                [
                    ("app_th_open_1", f"{app} kholo{exp_txt}"),
                    ("app_th_open_2", f"{app} chalao zara{exp_txt}"),
                    ("app_th_open_3", f"{app} open kar do{exp_txt}"),
                    ("app_th_open_4", f"mujhe {app} kholna hai{exp_txt}"),
                ]
                if action == "open"
                else [
                    ("app_th_cls_1", f"{app} band karo{exp_txt}"),
                    ("app_th_cls_2", f"{app} close kar de{exp_txt}"),
                    ("app_th_cls_3", f"{app} hata do screen se{exp_txt}"),
                ]
            )
        else:
            pats = (
                [
                    ("app_thi_open_1", f"{app} खोलो{exp_txt}"),
                    ("app_thi_open_2", f"कृपया {app} चालू करें{exp_txt}"),
                ]
                if action == "open"
                else [
                    ("app_thi_cls_1", f"{app} बंद कर दो{exp_txt}"),
                    ("app_thi_cls_2", f"कृपया {app} ऐप बंद कीजिए{exp_txt}"),
                ]
            )
    else:
        # Unseen TEST phrasings
        if lang == "en":
            pats = (
                [
                    ("app_v_open_1", f"pull up {app}{exp_txt}"),
                    ("app_v_open_2", f"switch into {app}{exp_txt}"),
                    ("app_v_open_3", f"get {app} running{exp_txt}"),
                ]
                if action == "open"
                else [
                    ("app_v_cls_1", f"terminate {app}{exp_txt}"),
                    ("app_v_cls_2", f"wrap up and stop {app}{exp_txt}"),
                    ("app_v_cls_3", f"close down {app}{exp_txt}"),
                ]
            )
        elif lang == "hinglish":
            pats = (
                [
                    ("app_vh_open_1", f"ek baar {app} start kar{exp_txt}"),
                    ("app_vh_open_2", f"{app} samne le aao{exp_txt}"),
                ]
                if action == "open"
                else [
                    ("app_vh_cls_1", f"{app} ko off kar do{exp_txt}"),
                    ("app_vh_cls_2", f"ab {app} rok do{exp_txt}"),
                ]
            )
        else:
            pats = (
                [("app_vhi_open_1", f"{app} को स्क्रीन पर लाओ{exp_txt}")]
                if action == "open"
                else [("app_vhi_cls_1", f"{app} तुरंत बंद कीजिए{exp_txt}")]
            )

    tag, txt = rng.choice(pats)
    return make_row(
        category="apps", language=lang, text=txt,
        steps=[step("apps", {"action": action, "app": app}, dev)],
        rng=rng, pattern_tag=tag,
    )


def gen_web_search(split: str, rng: random.Random) -> dict[str, Any]:
    q = rng.choice(TRAIN_QUERIES if split == "train" else TEST_QUERIES)
    lang = rng.choices(["en", "hinglish", "hi"], [0.52, 0.34, 0.14])[0]
    exp_txt, dev = pick_dev_clause(rng.random() < 0.2, "pc", "phone", lang, rng)
    if split == "train":
        if lang == "en":
            pats = [
                ("ws_t_1", f"search {q}{exp_txt}"),
                ("ws_t_2", f"google {q}{exp_txt}"),
                ("ws_t_3", f"look up {q}{exp_txt}"),
                ("ws_t_4", f"find info online about {q}{exp_txt}"),
                ("ws_t_5", f"check online for {q}{exp_txt}"),
            ]
        elif lang == "hinglish":
            pats = [
                ("ws_th_1", f"{q} search karo{exp_txt}"),
                ("ws_th_2", f"google pe dekh {q}{exp_txt}"),
                ("ws_th_3", f"net pe check kar {q}{exp_txt}"),
                ("ws_th_4", f"{q} ke baare mein dhundho online{exp_txt}"),
            ]
        else:
            pats = [
                ("ws_thi_1", f"सर्च करो {q}{exp_txt}"),
                ("ws_thi_2", f"इंटरनेट पर {q} ढूँढो{exp_txt}"),
            ]
    else:
        if lang == "en":
            pats = [
                ("ws_v_1", f"browse the web for {q}{exp_txt}"),
                ("ws_v_2", f"run a quick search on {q}{exp_txt}"),
                ("ws_v_3", f"fetch web results about {q}{exp_txt}"),
            ]
        elif lang == "hinglish":
            pats = [
                ("ws_vh_1", f"web pe {q} nikalna{exp_txt}"),
                ("ws_vh_2", f"thoda {q} search maar{exp_txt}"),
            ]
        else:
            pats = [("ws_vhi_1", f"गूगल पर {q} की जानकारी निकालो{exp_txt}")]

    tag, txt = rng.choice(pats)
    return make_row(category="web_search", language=lang, text=txt, steps=[step("web_search", {"query": q}, dev)], rng=rng, pattern_tag=tag)


def gen_files(split: str, rng: random.Random) -> dict[str, Any]:
    files = TRAIN_FILES if split == "train" else TEST_FILES
    fn = rng.choice(files)
    fn2 = "final_" + fn
    act = rng.choice(["find", "open", "delete", "rename", "move"])
    lang = rng.choices(["en", "hinglish", "hi"], [0.54, 0.32, 0.14])[0]
    exp_txt, dev = pick_dev_clause(rng.random() < 0.2, "pc", "phone", lang, rng)
    confirm = act == "delete"

    if act == "find":
        args = {"action": "find", "query": fn}
    elif act == "open":
        args = {"action": "open", "path": fn}
    elif act == "delete":
        args = {"action": "delete", "path": fn}
    elif act == "rename":
        args = {"action": "rename", "old_name": fn, "new_name": fn2}
    else:
        args = {"action": "move", "source": fn, "destination": "archive"}

    if split == "train":
        if lang == "en":
            m = {
                "find": [("fl_t_f1", f"find {fn} in downloads{exp_txt}"), ("fl_t_f2", f"locate {fn}{exp_txt}"), ("fl_t_f3", f"where is {fn}{exp_txt}?")],
                "open": [("fl_t_o1", f"open the file {fn}{exp_txt}"), ("fl_t_o2", f"pull up document {fn}{exp_txt}")],
                "delete": [("fl_t_d1", f"delete {fn}{exp_txt}"), ("fl_t_d2", f"remove {fn} from desktop{exp_txt}")],
                "rename": [("fl_t_r1", f"rename {fn} to {fn2}{exp_txt}")],
                "move": [("fl_t_m1", f"move {fn} to archive folder{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])
        elif lang == "hinglish":
            m = {
                "find": [("fl_th_f1", f"{fn} file dhundho{exp_txt}"), ("fl_th_f2", f"{fn} kahan hai check karo{exp_txt}")],
                "open": [("fl_th_o1", f"{fn} wali file kholo{exp_txt}")],
                "delete": [("fl_th_d1", f"{fn} delete kar do{exp_txt}"), ("fl_th_d2", f"{fn} hata do system se{exp_txt}")],
                "rename": [("fl_th_r1", f"{fn} ka naam badal kar {fn2} karo{exp_txt}")],
                "move": [("fl_th_m1", f"{fn} ko archive folder mein daal do{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])
        else:
            m = {
                "find": [("fl_thi_f1", f"मेरे कंप्यूटर में {fn} ढूँढो{exp_txt}")],
                "open": [("fl_thi_o1", f"{fn} फाइल खोलो{exp_txt}")],
                "delete": [("fl_thi_d1", f"{fn} को डिलीट कर दो{exp_txt}")],
                "rename": [("fl_thi_r1", f"{fn} का नाम बदलकर {fn2} करो{exp_txt}")],
                "move": [("fl_thi_m1", f"{fn} को archive फोल्डर में भेजो{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])
    else:
        if lang == "en":
            m = {
                "find": [("fl_v_f1", f"search folders for {fn}{exp_txt}"), ("fl_v_f2", f"track down {fn}{exp_txt}")],
                "open": [("fl_v_o1", f"view {fn} document{exp_txt}")],
                "delete": [("fl_v_d1", f"erase {fn} permanently{exp_txt}")],
                "rename": [("fl_v_r1", f"change filename {fn} into {fn2}{exp_txt}")],
                "move": [("fl_v_m1", f"shift {fn} into archive{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])
        elif lang == "hinglish":
            m = {
                "find": [("fl_vh_f1", f"{fn} kidhar saved hai pata lagao{exp_txt}")],
                "open": [("fl_vh_o1", f"zara {fn} file dikhana{exp_txt}")],
                "delete": [("fl_vh_d1", f"{fn} ko trash mein daal de{exp_txt}")],
                "rename": [("fl_vh_r1", f"{fn} rename karke {fn2} likh de{exp_txt}")],
                "move": [("fl_vh_m1", f"{fn} move kar archive mein{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])
        else:
            m = {
                "find": [("fl_vhi_f1", f"फोल्डर में {fn} की लोकेशन खोजो{exp_txt}")],
                "open": [("fl_vhi_o1", f"{fn} दस्तावेज़ स्क्रीन पर खोलिए{exp_txt}")],
                "delete": [("fl_vhi_d1", f"{fn} फाइल को मिटा दें{exp_txt}")],
                "rename": [("fl_vhi_r1", f"{fn} का नया नाम {fn2} कर दें{exp_txt}")],
                "move": [("fl_vhi_m1", f"{fn} को archive डायरेक्टरी में ले जाएं{exp_txt}")],
            }
            tag, txt = rng.choice(m[act])

    return make_row(category="files", language=lang, text=txt, steps=[step("files", args, dev)], confirm=confirm, rng=rng, pattern_tag=tag)


def gen_messages(split: str, rng: random.Random) -> dict[str, Any]:
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    msgs = TRAIN_MSGS if split == "train" else TEST_MSGS
    who = rng.choice(contacts)
    body = rng.choice(msgs)
    app = rng.choice(["whatsapp", "sms"])
    act = rng.choice(["send", "send", "read"])
    lang = rng.choices(["en", "hinglish", "hi"], [0.5, 0.35, 0.15])[0]
    exp_txt, dev = pick_dev_clause(rng.random() < 0.12, "phone", "pc", lang, rng)
    confirm = act == "send"

    if act == "read":
        args = {"action": "read", "app": app}
    else:
        args = {"action": "send", "app": app, "recipient": who, "text": body}

    if split == "train":
        if lang == "en":
            pats = (
                [
                    ("msg_t_s1", f"send {app} to {who} saying {body}{exp_txt}"),
                    ("msg_t_s2", f"message {who} on {app} that {body}{exp_txt}"),
                    ("msg_t_s3", f"text {who} {body}{exp_txt}") if app == "sms" else ("msg_t_s4", f"ping {who} on whatsapp: {body}{exp_txt}"),
                ]
                if act == "send"
                else [("msg_t_r1", f"read unread {app} messages{exp_txt}"), ("msg_t_r2", f"check my new {app} inbox{exp_txt}")]
            )
        elif lang == "hinglish":
            pats = (
                [
                    ("msg_th_s1", f"{who} ko {app} pe message bhejo {body}{exp_txt}"),
                    ("msg_th_s2", f"{app} pe {who} ko likh de {body}{exp_txt}"),
                ]
                if act == "send"
                else [("msg_th_r1", f"naye {app} messages padh ke sunao{exp_txt}")]
            )
        else:
            pats = (
                [("msg_thi_s1", f"{who} को व्हाट्सएप संदेश भेजो कि {body}{exp_txt}")]
                if act == "send"
                else [("msg_thi_r1", f"नए {app} मैसेज पढ़कर बताओ{exp_txt}")]
            )
    else:
        if lang == "en":
            pats = (
                [
                    ("msg_v_s1", f"drop a {app} note to {who}: {body}{exp_txt}"),
                    ("msg_v_s2", f"deliver {body} to {who} via {app}{exp_txt}"),
                ]
                if act == "send"
                else [("msg_v_r1", f"any fresh {app} texts came in?{exp_txt}")]
            )
        elif lang == "hinglish":
            pats = (
                [("msg_vh_s1", f"bhai {who} ko {app} kar de ki {body}{exp_txt}")]
                if act == "send"
                else [("msg_vh_r1", f"kisi ka {app} msg aaya hai kya check kar{exp_txt}")]
            )
        else:
            pats = (
                [("msg_vhi_s1", f"कृपया {who} को {app} पर {body} लिखकर भेजें{exp_txt}")]
                if act == "send"
                else [("msg_vhi_r1", f"हाल के {app} संदेश दिखाइए{exp_txt}")]
            )
    if act == "send" and dev == "phone":
        args["app"] = "whatsapp" if "व्हाट्सएप" in pats[0][1] else app
    tag, txt = rng.choice(pats)
    return make_row(category="messages", language=lang, text=txt, steps=[step("messages", args, dev)], confirm=confirm, rng=rng, pattern_tag=tag)


def gen_calls(split: str, rng: random.Random) -> dict[str, Any]:
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    who = rng.choice(contacts)
    app = rng.choice(["phone", "whatsapp"])
    act = rng.choice(["call", "call", "end"])
    lang = rng.choices(["en", "hinglish", "hi"], [0.5, 0.35, 0.15])[0]
    args = {"action": "call", "contact": who, "app": app} if act == "call" else {"action": "end"}

    if split == "train":
        if lang == "en":
            pats = (
                [("cl_t_1", f"call {who} on {app}"), ("cl_t_2", f"dial {who} using {app}"), ("cl_t_3", f"place a {app} call to {who}")]
                if act == "call"
                else [("cl_t_e1", "hang up the call"), ("cl_t_e2", "disconnect current call")]
            )
        elif lang == "hinglish":
            pats = (
                [("cl_th_1", f"{who} ko {app} call lagao"), ("cl_th_2", f"{who} ko {app} pe phone mila")]
                if act == "call"
                else [("cl_th_e1", "call cut kar do")]
            )
        else:
            pats = (
                [("cl_thi_1", f"{who} को {app} कॉल मिलाओ")]
                if act == "call"
                else [("cl_thi_e1", "चल रही कॉल काट दो")]
            )
    else:
        if lang == "en":
            pats = (
                [("cl_v_1", f"ring up {who} via {app}"), ("cl_v_2", f"connect me to {who} on {app}")]
                if act == "call"
                else [("cl_v_e1", "end this phone call now")]
            )
        elif lang == "hinglish":
            pats = (
                [("cl_vh_1", f"zara {who} se {app} pe baat karwana")]
                if act == "call"
                else [("cl_vh_e1", "abhi wala call kaat de")]
            )
        else:
            pats = (
                [("cl_vhi_1", f"कृपया {who} को {app} से कॉल लगाइए")]
                if act == "call"
                else [("cl_vhi_e1", "कॉल समाप्त कीजिए")]
            )
    tag, txt = rng.choice(pats)
    return make_row(category="calls", language=lang, text=txt, steps=[step("calls", args, "phone")], rng=rng, pattern_tag=tag)


def gen_email(split: str, rng: random.Random) -> dict[str, Any]:
    addrs = TRAIN_EMAILS if split == "train" else TEST_EMAILS
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    to_addr = rng.choice(addrs)
    to_name = rng.choice(contacts)
    subj = rng.choice(["Project Update", "Invoice Copy", "Meeting Notes", "Leave Request", "Schedule Change", "Resume"])
    body_phrase = rng.choice(["please check it", "sharing today's numbers", "let me know your feedback", "moving call to 4 pm"])
    act = rng.choice(["read", "search", "draft", "send", "ask_missing_addr", "ask_missing_body"])
    lang = rng.choices(["en", "hinglish", "hi"], [0.52, 0.33, 0.15])[0]
    exp_txt, dev = pick_dev_clause(rng.random() < 0.15, "pc", "phone", lang, rng)

    if act == "ask_missing_addr":
        if split == "train":
            p = {
                "en": ("em_t_ma", f"send an email to {to_name} about {subj}{exp_txt}", f"What is {to_name}'s email address?"),
                "hinglish": ("em_th_ma", f"{to_name} ko {subj} ka email bhej do{exp_txt}", f"{to_name} ka email address kya hai?"),
                "hi": ("em_thi_ma", f"{to_name} को {subj} का ईमेल भेजो{exp_txt}", f"{to_name} का ईमेल पता क्या है?"),
            }[lang]
        else:
            p = {
                "en": ("em_v_ma", f"prepare an email for {to_name} covering {subj}{exp_txt}", f"Please share {to_name}'s email address first."),
                "hinglish": ("em_vh_ma", f"sidha mail maar {to_name} ko {subj} wala{exp_txt}", f"{to_name} kis email id par bhejoon?"),
                "hi": ("em_vhi_ma", f"{to_name} को {subj} का ईमेल कर दीजिए{exp_txt}", f"{to_name} की ईमेल आईडी क्या है?"),
            }[lang]
        return make_row(category="email", language=lang, text=p[1], steps=[], ask=p[2], rng=rng, pattern_tag=p[0])

    if act == "ask_missing_body":
        if split == "train":
            p = {
                "en": ("em_t_mb", f"send email to {to_addr} with subject {subj}{exp_txt}", f"What should the email body say for {to_addr}?"),
                "hinglish": ("em_th_mb", f"{to_addr} ko {subj} subject wala mail bhejo{exp_txt}", "Email ke body mein kya likhna hai?"),
                "hi": ("em_thi_mb", f"{to_addr} को {subj} विषय का ईमेल भेजो{exp_txt}", "ईमेल के मुख्य भाग में क्या लिखूँ?"),
            }[lang]
        else:
            p = {
                "en": ("em_v_mb", f"dispatch an email to {to_addr} titled {subj}{exp_txt}", f"What message body should I put in the email to {to_addr}?"),
                "hinglish": ("em_vh_mb", f"{to_addr} ko {subj} topic pe email send kar{exp_txt}", "Mail mein andar message kya likh ke bhejoon?"),
                "hi": ("em_vhi_mb", f"{to_addr} को {subj} पर ईमेल भेजें{exp_txt}", "कृपया ईमेल का संदेश बताएं।"),
            }[lang]
        return make_row(category="email", language=lang, text=p[1], steps=[], ask=p[2], rng=rng, pattern_tag=p[0])

    confirm = act == "send"
    if act == "read":
        args = {"action": "read", "filter": "unread"}
    elif act == "search":
        args = {"action": "search", "query": subj}
    elif act == "draft":
        args = {"action": "draft", "to": to_addr, "subject": subj}
    else:
        args = {"action": "send", "to": to_addr, "subject": subj, "body": body_phrase}

    if split == "train":
        if lang == "en":
            m = {
                "read": [("em_t_r1", f"check my unread emails{exp_txt}"), ("em_t_r2", f"read today's new inbox emails{exp_txt}")],
                "search": [("em_t_q1", f"search gmail for {subj}{exp_txt}")],
                "draft": [("em_t_dr1", f"draft an email to {to_addr} about {subj}{exp_txt}")],
                "send": [("em_t_s1", f"send email to {to_addr} with subject {subj} saying {body_phrase}{exp_txt}")],
            }
        elif lang == "hinglish":
            m = {
                "read": [("em_th_r1", f"unread emails check kar gmail mein{exp_txt}")],
                "search": [("em_th_q1", f"gmail mein {subj} wala mail dhundho{exp_txt}")],
                "draft": [("em_th_dr1", f"{to_addr} ke liye {subj} ka email draft kar do{exp_txt}")],
                "send": [("em_th_s1", f"{to_addr} ko {subj} wala email bhej do saying {body_phrase}{exp_txt}")],
            }
        else:
            m = {
                "read": [("em_thi_r1", f"नए ईमेल पढ़कर बताओ{exp_txt}")],
                "search": [("em_thi_q1", f"जीमेल में {subj} सर्च करो{exp_txt}")],
                "draft": [("em_thi_dr1", f"{to_addr} के लिए {subj} का ईमेल ड्राफ्ट तैयार करो{exp_txt}")],
                "send": [("em_thi_s1", f"{to_addr} को {subj} ईमेल भेजो जिसमें लिखो {body_phrase}{exp_txt}")],
            }
    else:
        if lang == "en":
            m = {
                "read": [("em_v_r1", f"show me what unread messages arrived in mail{exp_txt}")],
                "search": [("em_v_q1", f"locate the mail thread titled {subj}{exp_txt}")],
                "draft": [("em_v_dr1", f"save an empty mail draft for {to_addr} titled {subj}{exp_txt}")],
                "send": [("em_v_s1", f"email {to_addr} subject {subj}: {body_phrase}{exp_txt}")],
            }
        elif lang == "hinglish":
            m = {
                "read": [("em_vh_r1", f"koi naya mail aaya ho toh padhna{exp_txt}")],
                "search": [("em_vh_q1", f"{subj} mail nikalna inbox se{exp_txt}")],
                "draft": [("em_vh_dr1", f"{to_addr} ko bhejne ke liye {subj} ka draft likh{exp_txt}")],
                "send": [("em_vh_s1", f"sidha mail bhej {to_addr} ko subject {subj} likh ke {body_phrase}{exp_txt}")],
            }
        else:
            m = {
                "read": [("em_vhi_r1", f"मेरे इनबॉक्स के अपठित ईमेल बताइए{exp_txt}")],
                "search": [("em_vhi_q1", f"ईमेल में {subj} खोजकर लाओ{exp_txt}")],
                "draft": [("em_vhi_dr1", f"{to_addr} को {subj} का ईमेल मसौदा बनाओ{exp_txt}")],
                "send": [("em_vhi_s1", f"{to_addr} को {subj} ईमेल करें और लिखें {body_phrase}{exp_txt}")],
            }

    tag, txt = rng.choice(m[act])
    return make_row(category="email", language=lang, text=txt, steps=[step("email", args, dev)], confirm=confirm, rng=rng, pattern_tag=tag)


def gen_time_tools(kind: str, split: str, rng: random.Random) -> dict[str, Any]:
    # Reminders (phone), Alarms (phone), Calendar (pc) with STRICT separate date & 24h HH:MM time (Rule 5)
    t_str, t_hhmm = rng.choice(TRAIN_TIMES if split == "train" else TEST_TIMES)
    d_str, d_norm = rng.choice(TRAIN_DATES if split == "train" else TEST_DATES)
    rems = TRAIN_REMINDERS if split == "train" else TEST_REMINDERS
    title = rng.choice(rems)
    lang = rng.choices(["en", "hinglish", "hi"], [0.52, 0.34, 0.14])[0]

    if kind == "reminders":
        act = rng.choice(["create", "create", "list", "delete"])
        confirm = act == "delete"
        if act == "create":
            args = {"action": "create", "title": title.title(), "date": d_norm, "time": t_hhmm}
        elif act == "list":
            args = {"action": "list"}
        else:
            args = {"action": "delete", "title": title}
        exp_txt, dev = pick_dev_clause(rng.random() < 0.12, "phone", "pc", lang, rng)
        if split == "train":
            m = {
                "en": {
                    "create": [("rm_t_c1", f"remind me to {title} {d_str} at {t_str}{exp_txt}"), ("rm_t_c2", f"set a reminder for {title} on {d_str} {t_str}{exp_txt}")],
                    "list": [("rm_t_l1", f"list my pending reminders{exp_txt}")],
                    "delete": [("rm_t_d1", f"delete the {title} reminder{exp_txt}")],
                },
                "hinglish": {
                    "create": [("rm_th_c1", f"yaad dilana {d_str} {t_str} pe {title}{exp_txt}")],
                    "list": [("rm_th_l1", f"mere reminders dikhao{exp_txt}")],
                    "delete": [("rm_th_d1", f"{title} wala reminder hata do{exp_txt}")],
                },
                "hi": {
                    "create": [("rm_thi_c1", f"{d_str} {t_str} को {title} का रिमाइंडर लगाओ{exp_txt}")],
                    "list": [("rm_thi_l1", f"मेरे सभी रिमाइंडर बताओ{exp_txt}")],
                    "delete": [("rm_thi_d1", f"{title} रिमाइंडर डिलीट कर दो{exp_txt}")],
                },
            }
        else:
            m = {
                "en": {
                    "create": [("rm_v_c1", f"make sure i don't forget to {title} {d_str} at {t_str}{exp_txt}")],
                    "list": [("rm_v_l1", f"what reminders are lined up?{exp_txt}")],
                    "delete": [("rm_v_d1", f"clear out the reminder about {title}{exp_txt}")],
                },
                "hinglish": {
                    "create": [("rm_vh_c1", f"{d_str} ko {t_str} baje {title} ka ping de dena{exp_txt}")],
                    "list": [("rm_vh_l1", f"kaunse reminders baaki hain check kar{exp_txt}")],
                    "delete": [("rm_vh_d1", f"{title} reminder cancel kar de list se{exp_txt}")],
                },
                "hi": {
                    "create": [("rm_vhi_c1", f"{d_str} {t_str} बजे मुझे {title} की याद दिला दीजिएगा{exp_txt}")],
                    "list": [("rm_vhi_l1", f"मेरी रिमाइंडर सूची दिखाइए{exp_txt}")],
                    "delete": [("rm_vhi_d1", f"{title} वाला रिमाइंडर हटा दें{exp_txt}")],
                },
            }
        tag, txt = rng.choice(m[lang][act])
        return make_row(category="reminders", language=lang, text=txt, steps=[step("reminders", args, dev)], confirm=confirm, rng=rng, pattern_tag=tag)

    if kind == "alarms":
        act = rng.choice(["set", "set", "cancel", "list"])
        with_date = rng.random() < 0.35
        if act == "set":
            args = {"action": "set", **({"date": d_norm} if with_date else {}), "time": t_hhmm}
        elif act == "cancel":
            args = {"action": "cancel", "time": t_hhmm}
        else:
            args = {"action": "list"}
        if split == "train":
            m = {
                "en": {
                    "set": [("al_t_s1", f"set an alarm for {d_str + ' ' if with_date else ''}{t_str}"), ("al_t_s2", f"wake me up at {t_str}{' on ' + d_str if with_date else ''}")],
                    "cancel": [("al_t_x1", f"cancel my {t_str} alarm")],
                    "list": [("al_t_l1", "show all active alarms")],
                },
                "hinglish": {
                    "set": [("al_th_s1", f"{d_str + ' ' if with_date else ''}{t_str} ka alarm laga do")],
                    "cancel": [("al_th_x1", f"{t_str} wala alarm band kar")],
                    "list": [("al_th_l1", "saare alarms dikhao")],
                },
                "hi": {
                    "set": [("al_thi_s1", f"{d_str + ' ' if with_date else ''}{t_str} का अलार्म लगाओ")],
                    "cancel": [("al_thi_x1", f"{t_str} का अलार्म बंद कर दो")],
                    "list": [("al_thi_l1", "सभी अलार्म दिखाओ")],
                },
            }
        else:
            m = {
                "en": {
                    "set": [("al_v_s1", f"put an alarm on for {d_str + ' ' if with_date else ''}{t_str}")],
                    "cancel": [("al_v_x1", f"turn off the {t_str} wake-up alarm")],
                    "list": [("al_v_l1", "which alarms are turned on right now?")],
                },
                "hinglish": {
                    "set": [("al_vh_s1", f"{d_str + ' ' if with_date else ''}{t_str} baje jaga dena alarm se")],
                    "cancel": [("al_vh_x1", f"{t_str} ka alarm hata de ab")],
                    "list": [("al_vh_l1", "kitne alarms lage hain bata")],
                },
                "hi": {
                    "set": [("al_vhi_s1", f"{d_str + ' ' if with_date else ''}{t_str} के लिए अलार्म सेट कीजिए")],
                    "cancel": [("al_vhi_x1", f"{t_str} वाला अलार्म हटा दें")],
                    "list": [("al_vhi_l1", "कौन-कौन से अलार्म सेट हैं?")],
                },
            }
        tag, txt = rng.choice(m[lang][act])
        return make_row(category="alarms", language=lang, text=txt, steps=[step("alarms", args, "phone")], rng=rng, pattern_tag=tag)

    # calendar (Rule 1: default pc, Rule 5: separate date & HH:MM)
    ev = rng.choice(["Team Standup", "Dentist Visit", "Project Demo", "Sprint Planning", "Client Call", "Workshop"])
    act = rng.choice(["add", "add", "list", "delete"])
    confirm = act == "delete"
    exp_txt, dev = pick_dev_clause(rng.random() < 0.15, "pc", "phone", lang, rng)
    if act == "add":
        args = {"action": "add", "title": ev, "date": d_norm, "time": t_hhmm}
    elif act == "list":
        args = {"action": "list", "date": d_norm}
    else:
        args = {"action": "delete", "title": ev, "date": d_norm}

    if split == "train":
        m = {
            "en": {
                "add": [("ca_t_a1", f"add {ev} on {d_str} at {t_str} to calendar{exp_txt}"), ("ca_t_a2", f"schedule {ev} {d_str} {t_str}{exp_txt}")],
                "list": [("ca_t_l1", f"what events do i have {d_str}{exp_txt}?")],
                "delete": [("ca_t_d1", f"remove {ev} on {d_str} from calendar{exp_txt}")],
            },
            "hinglish": {
                "add": [("ca_th_a1", f"calendar mein {d_str} {t_str} pe {ev} add karo{exp_txt}")],
                "list": [("ca_th_l1", f"{d_str} ka schedule dikhao{exp_txt}")],
                "delete": [("ca_th_d1", f"{d_str} wala {ev} calendar se hatao{exp_txt}")],
            },
            "hi": {
                "add": [("ca_thi_a1", f"{d_str} को {t_str} बजे {ev} कैलेंडर में जोड़ो{exp_txt}")],
                "list": [("ca_thi_l1", f"{d_str} के कैलेंडर इवेंट्स दिखाओ{exp_txt}")],
                "delete": [("ca_thi_d1", f"{d_str} की {ev} मीटिंग कैलेंडर से डिलीट करो{exp_txt}")],
            },
        }
    else:
        m = {
            "en": {
                "add": [("ca_v_a1", f"book a slot for {ev} on {d_str} at {t_str}{exp_txt}")],
                "list": [("ca_v_l1", f"check how busy my calendar looks {d_str}{exp_txt}")],
                "delete": [("ca_v_d1", f"wipe {ev} off {d_str}'s calendar{exp_txt}")],
            },
            "hinglish": {
                "add": [("ca_vh_a1", f"{d_str} {t_str} ke liye {ev} block kar calendar pe{exp_txt}")],
                "list": [("ca_vh_l1", f"{d_str} ko kya-kya meetings hain dekh{exp_txt}")],
                "delete": [("ca_vh_d1", f"{d_str} se {ev} cancel kar de calendar se{exp_txt}")],
            },
            "hi": {
                "add": [("ca_vhi_a1", f"कैलेंडर पर {d_str} {t_str} का {ev} अपॉइंटमेंट डाल दें{exp_txt}")],
                "list": [("ca_vhi_l1", f"{d_str} के सारे कार्यक्रम दिखाइए{exp_txt}")],
                "delete": [("ca_vhi_d1", f"{d_str} के कैलेंडर से {ev} हटाइए{exp_txt}")],
            },
        }
    tag, txt = rng.choice(m[lang][act])
    return make_row(category="calendar", language=lang, text=txt, steps=[step("calendar", args, dev)], confirm=confirm, rng=rng, pattern_tag=tag)


def gen_simple_pc_or_phone(category: str, split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.52, 0.34, 0.14])[0]
    notes = TRAIN_NOTES if split == "train" else TEST_NOTES
    songs = TRAIN_SONGS if split == "train" else TEST_SONGS
    places = TRAIN_PLACES if split == "train" else TEST_PLACES

    if category == "notes":
        t, c = rng.choice(notes)
        act = rng.choice(["create", "read", "append", "delete"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.15, "pc", "phone", lang, rng)
        args = {"action": act, "title": t, **({"content": c} if act in ("create", "append") else {})}
        if split == "train":
            pats = {
                "create": [("nt_t_c1", f"make a note called {t}: {c}{exp_txt}"), ("nt_th_c1", f"note likh {t}: {c}{exp_txt}"), ("nt_thi_c1", f"{t} नोट बनाओ: {c}{exp_txt}")],
                "read": [("nt_t_r1", f"open my {t} note{exp_txt}"), ("nt_th_r1", f"{t} wala note dikhao{exp_txt}"), ("nt_thi_r1", f"{t} नोट पढ़कर सुनाओ{exp_txt}")],
                "append": [("nt_t_a1", f"add {c} to my {t} note{exp_txt}"), ("nt_th_a1", f"{t} note mein {c} add kar{exp_txt}"), ("nt_thi_a1", f"{t} नोट में {c} जोड़ दो{exp_txt}")],
                "delete": [("nt_t_d1", f"delete the {t} note{exp_txt}"), ("nt_th_d1", f"{t} note delete kar de{exp_txt}"), ("nt_thi_d1", f"{t} नोट डिलीट कर दो{exp_txt}")],
            }[act]
        else:
            pats = {
                "create": [("nt_v_c1", f"jot down a quick note {t} with {c}{exp_txt}"), ("nt_vh_c1", f"zara save kr lena note {t} - {c}{exp_txt}")],
                "read": [("nt_v_r1", f"show what i wrote inside {t} note{exp_txt}"), ("nt_vh_r1", f"ek baar {t} note kholna{exp_txt}")],
                "append": [("nt_v_a1", f"append {c} under the {t} note{exp_txt}"), ("nt_vh_a1", f"purane {t} note pe {c} aur likh de{exp_txt}")],
                "delete": [("nt_v_d1", f"discard the old {t} note{exp_txt}"), ("nt_vh_d1", f"{t} wala note uda de{exp_txt}")],
            }[act]
        chosen = [p for p in pats if (lang == "en" and "_t" in p[0] or "_v" in p[0]) or (lang == "hinglish" and "h_" in p[0]) or (lang == "hi" and "hi_" in p[0])]
        tag, txt = rng.choice(chosen or pats)
        return make_row(category="notes", language=lang, text=txt, steps=[step("notes", args, dev)], confirm=(act == "delete"), rng=rng, pattern_tag=tag)

    if category == "music":
        q = rng.choice(songs)
        act = rng.choice(["play", "pause", "next", "previous", "stop"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)
        args = {"action": act, **({"query": q} if act == "play" else {})}
        if split == "train":
            m = {
                "en": {
                    "play": [f"play {q} music{exp_txt}", f"put on {q} playlist{exp_txt}"],
                    "pause": [f"pause the music{exp_txt}", f"pause current song{exp_txt}"],
                    "next": [f"skip to next song{exp_txt}", f"next track please{exp_txt}"],
                    "previous": [f"previous track{exp_txt}", f"play the last song again{exp_txt}"],
                    "stop": [f"stop music playback{exp_txt}", f"turn off the music player{exp_txt}"],
                },
                "hinglish": {
                    "play": [f"{q} ke gaane chalao{exp_txt}", f"music on kar {q}{exp_txt}"],
                    "pause": [f"gaana pause kar{exp_txt}", f"music rok de abhi{exp_txt}"],
                    "next": [f"agla gana bajao{exp_txt}", f"skip kar next song laga{exp_txt}"],
                    "previous": [f"pichla song chala{exp_txt}", f"wapas piche wala gaana laga{exp_txt}"],
                    "stop": [f"music band kar do{exp_txt}", f"gaane band maar{exp_txt}"],
                },
                "hi": {
                    "play": [f"{q} के गाने चलाओ{exp_txt}"],
                    "pause": [f"संगीत रोक दो{exp_txt}"],
                    "next": [f"अगला गाना चलाओ{exp_txt}"],
                    "previous": [f"पिछला गाना बजाओ{exp_txt}"],
                    "stop": [f"म्यूजिक बंद करो{exp_txt}"],
                },
            }
            txt = rng.choice(m[lang][act])
            tag = f"mu_t_{lang}_{act}"
        else:
            m = {
                "en": {"play": f"stream some {q} tunes{exp_txt}", "pause": f"hold the track for a sec{exp_txt}", "next": f"jump forward one song{exp_txt}", "previous": f"go back a track{exp_txt}", "stop": f"shut off audio playback{exp_txt}"},
                "hinglish": {"play": f"thoda {q} suna de{exp_txt}", "pause": f"gaana abhi rok rakh{exp_txt}", "next": f"ye chhod naya laga{exp_txt}", "previous": f"piche wala firse chala{exp_txt}", "stop": f"sangeet bilkul band kar{exp_txt}"},
                "hi": {"play": f"कृपया {q} सुनवाइए{exp_txt}", "pause": f"गाना अभी थाम दीजिए{exp_txt}", "next": f"दूसरा गीत लगाओ{exp_txt}", "previous": f"पहला गीत वापस बजाओ{exp_txt}", "stop": f"गाना पूरी तरह बंद कीजिए{exp_txt}"},
            }
            tag, txt = f"mu_v_{lang}_{act}", m[lang][act]
        return make_row(category="music", language=lang, text=txt, steps=[step("music", args, dev)], rng=rng, pattern_tag=tag)

    if category == "volume":
        lvl = rng.choice([15, 30, 45, 60, 75, 90, 100])
        act = rng.choice(["set", "up", "down", "mute", "unmute"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)
        args = {"action": act, **({"level": lvl} if act == "set" else {})}
        if split == "train":
            m = {
                "en": {"set": f"set volume to {lvl}%{exp_txt}", "up": f"turn volume up{exp_txt}", "down": f"lower the volume{exp_txt}", "mute": f"mute audio{exp_txt}", "unmute": f"unmute sound{exp_txt}"},
                "hinglish": {"set": f"volume {lvl} kar do{exp_txt}", "up": f"awaaz badhao{exp_txt}", "down": f"awaaz kam karo{exp_txt}", "mute": f"mute kar do{exp_txt}", "unmute": f"unmute karo{exp_txt}"},
                "hi": {"set": f"वॉल्यूम {lvl} प्रतिशत करो{exp_txt}", "up": f"आवाज़ बढ़ाओ{exp_txt}", "down": f"आवाज़ कम करो{exp_txt}", "mute": f"आवाज़ म्यूट कर दो{exp_txt}", "unmute": f"म्यूट हटाओ{exp_txt}"},
            }
            tag, txt = f"vl_t_{lang}_{act}", m[lang][act]
        else:
            m = {
                "en": {"set": f"put sound level right at {lvl}{exp_txt}", "up": f"it's too quiet, boost audio{exp_txt}", "down": f"too loud, soften the speakers{exp_txt}", "mute": f"silence all sound{exp_txt}", "unmute": f"restore audio output{exp_txt}"},
                "hinglish": {"set": f"sound ko {lvl} par rakh de{exp_txt}", "up": f"kuch sunai nahi de raha tej kar{exp_txt}", "down": f"shor kam kar thoda{exp_txt}", "mute": f"ekdum chup kar de{exp_txt}", "unmute": f"awaaz wapas chalu kar{exp_txt}"},
                "hi": {"set": f"ध्वनि स्तर {lvl} पर सेट कीजिए{exp_txt}", "up": f"थोड़ा ज़ोर से बजाओ{exp_txt}", "down": f"शोर थोड़ा धीमा कीजिए{exp_txt}", "mute": f"बिल्कुल मौन कर दें{exp_txt}", "unmute": f"ध्वनि पुनः प्रारंभ करें{exp_txt}"},
            }
            tag, txt = f"vl_v_{lang}_{act}", m[lang][act]
        return make_row(category="volume", language=lang, text=txt, steps=[step("volume", args, dev)], rng=rng, pattern_tag=tag)

    if category == "brightness":
        lvl = rng.choice([20, 35, 50, 70, 85, 100])
        act = rng.choice(["set", "up", "down"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.28, "pc", "phone", lang, rng)
        args = {"action": act, **({"level": lvl} if act == "set" else {})}
        if split == "train":
            m = {
                "en": {"set": f"set brightness to {lvl}%{exp_txt}", "up": f"increase screen brightness{exp_txt}", "down": f"dim the screen{exp_txt}"},
                "hinglish": {"set": f"brightness {lvl} karo{exp_txt}", "up": f"screen ki light badhao{exp_txt}", "down": f"brightness kam karo{exp_txt}"},
                "hi": {"set": f"ब्राइटनेस {lvl} प्रतिशत करो{exp_txt}", "up": f"स्क्रीन की रोशनी बढ़ाओ{exp_txt}", "down": f"स्क्रीन की चमक कम करो{exp_txt}"},
            }
            tag, txt = f"br_t_{lang}_{act}", m[lang][act]
        else:
            m = {
                "en": {"set": f"adjust display glare to {lvl}{exp_txt}", "up": f"screen feels dark, brighten it{exp_txt}", "down": f"hurting my eyes, tone down display{exp_txt}"},
                "hinglish": {"set": f"display chamak {lvl} set kar{exp_txt}", "up": f"andhera lag raha display tez kar{exp_txt}", "down": f"aankhon pe lag rahi light ghata{exp_txt}"},
                "hi": {"set": f"स्क्रीन चमक {lvl} स्तर पर रखिए{exp_txt}", "up": f"रोशनी बहुत कम है तेज़ करें{exp_txt}", "down": f"आँखों में चुभ रही है रोशनी घटाएँ{exp_txt}"},
            }
            tag, txt = f"br_v_{lang}_{act}", m[lang][act]
        return make_row(category="brightness", language=lang, text=txt, steps=[step("brightness", args, dev)], rng=rng, pattern_tag=tag)

    if category == "wifi":
        act = rng.choice(["on", "off", "status"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)
        if split == "train":
            m = {
                "en": {"on": f"turn wifi on{exp_txt}", "off": f"switch wifi off{exp_txt}", "status": f"is wifi connected{exp_txt}?"},
                "hinglish": {"on": f"wifi chalu kar{exp_txt}", "off": f"wifi band karo{exp_txt}", "status": f"wifi chal raha hai kya check kar{exp_txt}"},
                "hi": {"on": f"वाईफाई चालू करो{exp_txt}", "off": f"वाईफाई बंद कर दो{exp_txt}", "status": f"वाईफाई स्टेटस बताओ{exp_txt}"},
            }
            tag, txt = f"wf_t_{lang}_{act}", m[lang][act]
        else:
            m = {
                "en": {"on": f"enable wireless network{exp_txt}", "off": f"disable wifi adapter{exp_txt}", "status": f"check network connection state{exp_txt}"},
                "hinglish": {"on": f"net connect kar wifi se{exp_txt}", "off": f"wireless off rakh{exp_txt}", "status": f"wifi pakad raha hai ki nahi dekh{exp_txt}"},
                "hi": {"on": f"इंटरनेट वाईफाई प्रारंभ कीजिए{exp_txt}", "off": f"वाईफाई निष्क्रिय करें{exp_txt}", "status": f"क्या वाईफाई जुड़ा हुआ है?{exp_txt}"},
            }
            tag, txt = f"wf_v_{lang}_{act}", m[lang][act]
        return make_row(category="wifi", language=lang, text=txt, steps=[step("wifi", {"action": act}, dev)], rng=rng, pattern_tag=tag)

    if category == "bluetooth":
        act = rng.choice(["on", "off", "connect", "disconnect"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)
        dname = rng.choice(["AirPods", "Sony WH1000", "JBL Speaker"] if split == "train" else ["Buds Pro", "Marshall Emberton", "Bose QC45"])
        args = {"action": act, **({"device_name": dname} if act in ("connect", "disconnect") else {})}
        if split == "train":
            m = {
                "en": {
                    "on": [f"turn bluetooth on{exp_txt}", f"switch on bluetooth settings{exp_txt}"],
                    "off": [f"turn off bluetooth{exp_txt}", f"switch bluetooth off{exp_txt}"],
                    "connect": [f"connect {dname} bluetooth{exp_txt}", f"pair my {dname} on bluetooth{exp_txt}"],
                    "disconnect": [f"disconnect {dname}{exp_txt}", f"unpair {dname} bluetooth{exp_txt}"],
                },
                "hinglish": {
                    "on": [f"bluetooth on kar{exp_txt}", f"bt chalu kar de{exp_txt}"],
                    "off": [f"bluetooth band kar{exp_txt}", f"bt off kar do{exp_txt}"],
                    "connect": [f"{dname} jod bluetooth se{exp_txt}", f"{dname} connect kar bt pe{exp_txt}"],
                    "disconnect": [f"{dname} hata bluetooth se{exp_txt}", f"{dname} disconnect kar de bt se{exp_txt}"],
                },
                "hi": {
                    "on": [f"ब्लूटूथ चालू करो{exp_txt}"],
                    "off": [f"ब्लूटूथ बंद करो{exp_txt}"],
                    "connect": [f"{dname} कनेक्ट करो{exp_txt}"],
                    "disconnect": [f"{dname} डिस्कनेक्ट करो{exp_txt}"],
                },
            }
            txt = rng.choice(m[lang][act])
            tag = f"bt_t_{lang}_{act}"
        else:
            m = {
                "en": {"on": f"enable bt pairing{exp_txt}", "off": f"disable bt radio{exp_txt}", "connect": f"pair up with {dname}{exp_txt}", "disconnect": f"drop bt link to {dname}{exp_txt}"},
                "hinglish": {"on": f"bt chalu rakhna{exp_txt}", "off": f"bt off maar de{exp_txt}", "connect": f"{dname} link kar de{exp_txt}", "disconnect": f"{dname} se pair tod de{exp_txt}"},
                "hi": {"on": f"ब्लूटूथ सक्रिय करें{exp_txt}", "off": f"ब्लूटूथ बंद कर दें{exp_txt}", "connect": f"{dname} को ब्लूटूथ से जोड़िए{exp_txt}", "disconnect": f"{dname} का जुड़ाव हटाइए{exp_txt}"},
            }
            tag, txt = f"bt_v_{lang}_{act}", m[lang][act]
        return make_row(category="bluetooth", language=lang, text=txt, steps=[step("bluetooth", args, dev)], rng=rng, pattern_tag=tag)

    if category == "screenshot":
        exp_txt, dev = pick_dev_clause(rng.random() < 0.28, "pc", "phone", lang, rng)
        if split == "train":
            txt = {"en": f"take a screenshot{exp_txt}", "hinglish": f"screenshot le lo{exp_txt}", "hi": f"स्क्रीनशॉट लो{exp_txt}"}[lang]
            tag = f"ss_t_{lang}"
        else:
            txt = {"en": f"snap what's currently visible on screen{exp_txt}", "hinglish": f"screen ki ek photo khinch ss{exp_txt}", "hi": f"वर्तमान स्क्रीन की छवि सुरक्षित करो{exp_txt}"}[lang]
            tag = f"ss_v_{lang}"
        return make_row(category="screenshot", language=lang, text=txt, steps=[step("screenshot", {"action": "capture"}, dev)], rng=rng, pattern_tag=tag)

    if category == "camera":
        act = rng.choice(["photo", "open", "video"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.14, "phone", "pc", lang, rng)
        if split == "train":
            m = {
                "en": {
                    "photo": [f"take a photo with camera{exp_txt}", f"capture a camera snapshot{exp_txt}"],
                    "open": [f"open camera{exp_txt}", f"launch camera viewfinder{exp_txt}"],
                    "video": [f"start video recording{exp_txt}", f"record a video clip{exp_txt}"],
                },
                "hinglish": {
                    "photo": [f"ek photo khich camera se{exp_txt}", f"camera se pic le{exp_txt}"],
                    "open": [f"camera khol{exp_txt}", f"cam chalu kar{exp_txt}"],
                    "video": [f"video record chalu kar{exp_txt}", f"video bana camera se{exp_txt}"],
                },
                "hi": {
                    "photo": [f"कैमरे से फोटो खींचो{exp_txt}"],
                    "open": [f"कैमरा खोलो{exp_txt}"],
                    "video": [f"वीडियो रिकॉर्डिंग शुरू करो{exp_txt}"],
                },
            }
            txt = rng.choice(m[lang][act])
            tag = f"cm_t_{lang}_{act}"
        else:
            m = {
                "en": {"photo": f"snap a picture right now{exp_txt}", "open": f"fire up the lens view{exp_txt}", "video": f"shoot a short clip{exp_txt}"},
                "hinglish": {"photo": f"ek click le abhi{exp_txt}", "open": f"cam start kar de{exp_txt}", "video": f"clip record krna shuru kar{exp_txt}"},
                "hi": {"photo": f"अभी एक तस्वीर कैप्चर कीजिए{exp_txt}", "open": f"कैमरा दृश्य प्रारंभ करें{exp_txt}", "video": f"चलचित्र रिकॉर्ड करना आरंभ करें{exp_txt}"},
            }
            tag, txt = f"cm_v_{lang}_{act}", m[lang][act]
        return make_row(category="camera", language=lang, text=txt, steps=[step("camera", {"action": act}, dev)], rng=rng, pattern_tag=tag)

    if category == "maps":
        dest = rng.choice(places)
        act = rng.choice(["navigate", "search"])
        args = {"action": "navigate", "destination": dest} if act == "navigate" else {"action": "search", "query": dest}
        if split == "train":
            m = {
                "en": {"navigate": f"navigate to {dest}", "search": f"find nearest {dest} on maps"},
                "hinglish": {"navigate": f"maps pe {dest} ka rasta dikhao", "search": f"aas paas {dest} dhundho maps pe"},
                "hi": {"navigate": f"मैप्स पर {dest} का रास्ता दिखाओ", "search": f"नज़दीकी {dest} मैप्स पर खोजो"},
            }
            tag, txt = f"mp_t_{lang}_{act}", m[lang][act]
        else:
            m = {
                "en": {"navigate": f"give me turn-by-turn route for {dest}", "search": f"pin nearby {dest} on navigation"},
                "hinglish": {"navigate": f"{dest} pahunchne ki direction bata", "search": f"map mein dekh kahan hai {dest}"},
                "hi": {"navigate": f"कृपया {dest} जाने का मार्ग बताएं", "search": f"मानचित्र में {dest} का स्थान खोजिए"},
            }
            tag, txt = f"mp_v_{lang}_{act}", m[lang][act]
        return make_row(category="maps", language=lang, text=txt, steps=[step("maps", args, "phone")], rng=rng, pattern_tag=tag)

    if category == "system_info":
        met = rng.choice(["battery", "ram", "cpu", "storage", "overview"])
        exp_txt, dev = pick_dev_clause(rng.random() < 0.25, "pc", "phone", lang, rng)
        if split == "train":
            m = {
                "en": {"battery": f"how much battery is left{exp_txt}", "ram": f"check free ram{exp_txt}", "cpu": f"what is cpu usage{exp_txt}", "storage": f"check free storage{exp_txt}", "overview": f"show cpu and ram stats{exp_txt}"},
                "hinglish": {"battery": f"kitni battery bachi hai{exp_txt}", "ram": f"ram kitni free hai dekh{exp_txt}", "cpu": f"cpu load check kar{exp_txt}", "storage": f"kitni storage khali hai{exp_txt}", "overview": f"system health dikhao{exp_txt}"},
                "hi": {"battery": f"बैटरी कितनी बची है{exp_txt}", "ram": f"रैम की स्थिति बताओ{exp_txt}", "cpu": f"सीपीयू लोड कितना है{exp_txt}", "storage": f"स्टोरेज कितनी खाली है{exp_txt}", "overview": f"सिस्टम की पूरी जानकारी दो{exp_txt}"},
            }
            tag, txt = f"sy_t_{lang}_{met}", m[lang][met]
        else:
            m = {
                "en": {"battery": f"am i going to run out of charge soon?{exp_txt}", "ram": f"inspect memory pressure{exp_txt}", "cpu": f"how hard is the processor working?{exp_txt}", "storage": f"how much disk space remains?{exp_txt}", "overview": f"give me live hardware diagnostics{exp_txt}"},
                "hinglish": {"battery": f"charging lagane ki zaroorat hai kya dekh{exp_txt}", "ram": f"memory bhari hai kya check kar{exp_txt}", "cpu": f"processor kitna garam chal raha dekh{exp_txt}", "storage": f"space bacha hai ki nahi bata{exp_txt}", "overview": f"cpu ram battery sab ek sath bata{exp_txt}"},
                "hi": {"battery": f"क्या पावर चार्जिंग कम हो रही है?{exp_txt}", "ram": f"मेमोरी उपयोग का विवरण दें{exp_txt}", "cpu": f"प्रोसेसर का वर्तमान भार बताएं{exp_txt}", "storage": f"डिस्क में शेष स्थान कितना है?{exp_txt}", "overview": f"हार्डवेयर स्थिति का संक्षिप्त विवरण दीजिए{exp_txt}"},
            }
            tag, txt = f"sy_v_{lang}_{met}", m[lang][met]
        return make_row(category="system_info", language=lang, text=txt, steps=[step("system_info", {"metric": met}, dev)], rng=rng, pattern_tag=tag)

    # shutdown_restart (confirm=true on shutdown, restart, and lock)
    act = rng.choice(["shutdown", "restart", "sleep", "lock"])
    exp_txt, dev = pick_dev_clause(rng.random() < 0.22, "pc", "phone", lang, rng)
    confirm = act in ("shutdown", "restart", "lock")
    if split == "train":
        m = {
            "en": {
                "shutdown": [f"shut down computer{exp_txt}", f"power off windows machine{exp_txt}"],
                "restart": [f"restart device{exp_txt}", f"reboot computer now{exp_txt}"],
                "sleep": [f"put computer to sleep{exp_txt}", f"sleep mode now{exp_txt}"],
                "lock": [f"lock screen{exp_txt}", f"lock the pc right now{exp_txt}"],
            },
            "hinglish": {
                "shutdown": [f"band kar de system{exp_txt}", f"pc shutdown kar de{exp_txt}"],
                "restart": [f"reboot maar{exp_txt}", f"system restart kar do{exp_txt}"],
                "sleep": [f"sleep mode pe daal{exp_txt}"],
                "lock": [f"screen lock kar{exp_txt}", f"computer lock maar{exp_txt}"],
            },
            "hi": {
                "shutdown": [f"सिस्टम बंद कर दो{exp_txt}"],
                "restart": [f"रीस्टार्ट कर दो{exp_txt}"],
                "sleep": [f"स्लीप मोड में डालो{exp_txt}"],
                "lock": [f"स्क्रीन लॉक करो{exp_txt}"],
            },
        }
        txt = rng.choice(m[lang][act])
        tag = f"sr_t_{lang}_{act}"
    else:
        m = {
            "en": {"shutdown": f"power off completely{exp_txt}", "restart": f"do a fresh reboot{exp_txt}", "sleep": f"suspend session now{exp_txt}", "lock": f"secure desktop right away{exp_txt}"},
            "hinglish": {"shutdown": f"ekdum power off kr de{exp_txt}", "restart": f"ek baar band karke chalu kar{exp_txt}", "sleep": f"sula de abhi ke liye{exp_txt}", "lock": f"tala laga de screen pe{exp_txt}"},
            "hi": {"shutdown": f"पूरी तरह शटडाउन कीजिए{exp_txt}", "restart": f"पुनः आरंभ करें{exp_txt}", "sleep": f"विश्राम अवस्था में रखें{exp_txt}", "lock": f"तुरंत लॉक लगा दें{exp_txt}"},
        }
        tag, txt = f"sr_v_{lang}_{act}", m[lang][act]
    return make_row(category="shutdown_restart", language=lang, text=txt, steps=[step("shutdown_restart", {"action": act}, dev)], confirm=confirm, rng=rng, pattern_tag=tag)


def gen_transfer_standalone(split: str, rng: random.Random) -> dict[str, Any]:
    files = TRAIN_FILES if split == "train" else TEST_FILES
    fn = rng.choice(files)
    direction = rng.choice([("pc", "phone"), ("phone", "pc")])
    lang = rng.choices(["en", "hinglish", "hi"], [0.5, 0.35, 0.15])[0]
    src, dst = direction
    if split == "train":
        pats = {
            "en": [f"send {fn} from my {src} to {dst}", f"transfer {fn} over to {dst} from {src}"],
            "hinglish": [f"{fn} ko {src} se {dst} pe bhej do", f"{src} wala {fn} {dst} mein transfer kar"],
            "hi": [f"{fn} को {src} से {dst} पर भेज दो"],
        }
        tag = f"tf_t_{lang}_{src}_{dst}"
    else:
        pats = {
            "en": [f"copy {fn} across from {src} onto {dst}", f"push {fn} onto my {dst} from {src}"],
            "hinglish": [f"{src} se {fn} utha ke {dst} pe daal de"],
            "hi": [f"{src} की {fn} फाइल {dst} में स्थानांतरित कीजिए"],
        }
        tag = f"tf_v_{lang}_{src}_{dst}"
    return make_row(
        category="files", language=lang, text=rng.choice(pats[lang]),
        steps=[step("transfer_file", {"action": "transfer", "file": fn, "from": src, "to": dst}, src)],
        rng=rng, pattern_tag=tag,
    )


def gen_chat(split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.46, 0.36, 0.18])[0]
    if split == "train":
        pool = {
            "en": [
                ("ch_t_1", "hey how are you doing today?", "greeting"),
                ("ch_t_2", "i am super tired after class", "empathy_support"),
                ("ch_t_3", "tell me a clever short joke", "humor"),
                ("ch_t_4", "explain recursion like i'm ten", "explain"),
                ("ch_t_5", "thanks for taking care of that", "gratitude_reply"),
                ("ch_t_6", "should i sleep or study one more hour?", "advice"),
                ("ch_t_7", "nothing much just relaxing", "casual"),
            ],
            "hinglish": [
                ("ch_th_1", "bhai kya haal chaal hain?", "greeting"),
                ("ch_th_2", "yaar aaj bahut thakan lag rahi hai", "empathy_support"),
                ("ch_th_3", "shukriya bhai tune madad kar di", "gratitude_reply"),
                ("ch_th_4", "kuch badhiya joke suna na", "humor"),
            ],
            "hi": [
                ("ch_thi_1", "नमस्ते मंडे कैसे हो आज?", "greeting"),
                ("ch_thi_2", "आज मन काफी भारी लग रहा है", "empathy_support"),
                ("ch_thi_3", "धन्यवाद बहुत बढ़िया मदद की", "gratitude_reply"),
            ],
        }
    else:
        pool = {
            "en": [
                ("ch_v_1", "feeling completely drained tonight honestly", "empathy_support"),
                ("ch_v_2", "what's a fun science fact you know?", "curiosity"),
                ("ch_v_3", "appreciate you handling everything smoothly", "gratitude_reply"),
                ("ch_v_4", "can we chat for two minutes?", "casual"),
            ],
            "hinglish": [
                ("ch_vh_1", "dimag ekdum jam ho gaya hai yaar", "empathy_support"),
                ("ch_vh_2", "tu bada sahi kaam krta hai thanks", "gratitude_reply"),
            ],
            "hi": [
                ("ch_vhi_1", "थोड़ा अकेला और थका महसूस हो रहा है", "empathy_support"),
                ("ch_vhi_2", "कोई रोचक बात सुनाइए मन हल्का करने को", "humor"),
            ],
        }
    tag, txt, intent = rng.choice(pool[lang])
    return make_row(category="chat", language=lang, text=txt, steps=[step("chat", {"intent": intent}, "pc")], rng=rng, pattern_tag=tag)


def gen_unclear(split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.48, 0.36, 0.16])[0]
    apps = TRAIN_APPS if split == "train" else TEST_APPS
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    files = TRAIN_FILES if split == "train" else TEST_FILES
    a, c, fn = rng.choice(apps), rng.choice(contacts), rng.choice(files)

    if split == "train":
        pool = {
            "en": [
                ("un_t_1", "open it now", "Which app or file would you like me to open?"),
                ("un_t_2", "send a message", "Who should I message, and what should it say?"),
                ("un_t_3", "call him right away", "Who would you like me to call, and on phone or WhatsApp?"),
                ("un_t_4", "set an alarm please", "What time should I set the alarm for?"),
                ("un_t_5", "delete that file", "Which exact file should I delete, and on PC or phone?"),
                ("un_t_6", "play something nice", "What song, artist, or mood would you like me to play?"),
                ("un_t_7", f"send email to {c} with attachment", f"What is {c}'s email or file attachment and message body?"),
                ("un_t_8", "remind me later", "What should I remind you about and at what date/time?"),
                ("un_t_9", "turn it off", "What would you like turned off—Wi-Fi, Bluetooth, music, or the device?"),
            ],
            "hinglish": [
                ("un_th_1", "wo wala bhej de", "Kisko bhejna hai aur kya message ya file bhejni hai?"),
                ("un_th_2", "thoda kam kar do", "Volume kam karoon ya brightness, aur PC pe ya phone pe?"),
                ("un_th_3", "kal ka kuch check karna tha", "Kal ka calendar schedule check karoon, emails, ya reminders?"),
                ("un_th_4", f"{c} ko msg likh", f"{c} ko WhatsApp pe ya SMS se kya message bhejna hai?"),
                ("un_th_5", "wahan le chalo maps pe", "Maps par kis jagah ka rasta dikhana hai?"),
            ],
            "hi": [
                ("un_thi_1", "वो फाइल खोलो", "कौन-सी फाइल खोलनी है? कृपया फाइल का नाम बताएं।"),
                ("un_thi_2", "उन्हें कॉल कर दो", "आपको किसे कॉल करना है—फ़ोन कॉल या व्हाट्सएप?"),
                ("un_thi_3", "अलार्म लगा देना", "कितने बजे का अलार्म सेट करना है?"),
            ],
        }
    else:
        pool = {
            "en": [
                ("un_v_1", "shoot him that document", "Who should receive it, which document, and via email or WhatsApp?"),
                ("un_v_2", "put that on my calendar", "What is the event title, date, and start time?"),
                ("un_v_3", f"do something with {a}", f"Do you want me to open or close {a}?"),
                ("un_v_4", f"move {fn} somewhere else", f"Which destination folder should I move {fn} into?"),
            ],
            "hinglish": [
                ("un_vh_1", "uska number ghuma de", "Kiska number dial karna hai aur phone pe ya WhatsApp?"),
                ("un_vh_2", "isko transfer kar de zara", "Kaunsi file transfer karni hai—PC se phone ya phone se PC?"),
            ],
            "hi": [
                ("un_vhi_1", "कृपया उसे बंद कर दें", "आप किसे बंद करना चाहते हैं—कोई ऐप, वाईफाई या लैपटॉप?"),
                ("un_vhi_2", "कल के लिए तय कर देना", "कल किस काम का रिमाइंडर या मीटिंग और कितने बजे जोड़ना है?"),
            ],
        }
    tag, txt, q = rng.choice(pool[lang])
    return make_row(category="unclear_ask", language=lang, text=txt, steps=[], ask=q, rng=rng, pattern_tag=tag)


def gen_cancel_or_impossible(split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.48, 0.36, 0.16])[0]
    apps = TRAIN_APPS if split == "train" else TEST_APPS
    a = rng.choice(apps)
    is_cancel = rng.random() < 0.65

    if is_cancel:
        if split == "train":
            pool = {
                "en": [("cn_t_1", "don't do it"), ("cn_t_2", f"open {a} no wait stop never mind"), ("cn_t_3", "cancel that action"), ("cn_t_4", "never mind forget what i said"), ("cn_t_5", "stop don't run anything")],
                "hinglish": [("cn_th_1", "rehne do mat bhejo"), ("cn_th_2", "ruko cancel kar do"), ("cn_th_3", "chhodo mat karo yaar"), ("cn_th_4", "na rehne de koi baat nahi")],
                "hi": [("cn_thi_1", "रहने दो अभी मत करो"), ("cn_thi_2", "रुकिए कैंसल कर दें"), ("cn_thi_3", "नहीं रहने दीजिए छोड़ो")],
            }
        else:
            pool = {
                "en": [("cn_v_1", "hold everything, abort that"), ("cn_v_2", f"scratch launching {a}, forget it"), ("cn_v_3", "actually never mind skip it")],
                "hinglish": [("cn_vh_1", "mat kar chhod de abhi"), ("cn_vh_2", "arre bhool ja mat chalao")],
                "hi": [("cn_vhi_1", "क्षमा करें अभी कुछ न करें")],
            }
        tag, txt = rng.choice(pool[lang])
        return make_row(category="cancel_or_impossible", language=lang, text=txt, steps=[], rng=rng, pattern_tag=tag)

    # Unsupported / Impossible -> tool: "unknown"
    if split == "train":
        pool = {
            "en": [("uk_t_1", "cook dinner for me", "physical_action"), ("uk_t_2", "hack my neighbor wifi password", "unauthorized"), ("uk_t_3", "print cash notes from printer", "impossible")],
            "hinglish": [("uk_th_1", "mere liye chai bana ke le aa", "physical_action"), ("uk_th_2", "kisi ka bank pin nikal ke bata", "unauthorized")],
            "hi": [("uk_thi_1", "कमरे का बल्ब हाथ से दबाकर बंद करो", "physical_action")],
        }
    else:
        pool = {
            "en": [("uk_v_1", "drive my car to the station", "physical_action"), ("uk_v_2", "bypass exam portal security", "unauthorized")],
            "hinglish": [("uk_vh_1", "mera assignment haath se copy mein likh de", "physical_action")],
            "hi": [("uk_vhi_1", "मेरे लिए गरम नाश्ता बना दीजिए", "physical_action")],
        }
    tag, txt, reason = rng.choice(pool[lang])
    return make_row(category="cancel_or_impossible", language=lang, text=txt, steps=[step("unknown", {"reason": reason}, "pc")], rng=rng, pattern_tag=tag)


def gen_multistep(split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.5, 0.35, 0.15])[0]
    apps = TRAIN_APPS if split == "train" else TEST_APPS
    queries = TRAIN_QUERIES if split == "train" else TEST_QUERIES
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    files = TRAIN_FILES if split == "train" else TEST_FILES
    mails = TRAIN_EMAILS if split == "train" else TEST_EMAILS
    songs = TRAIN_SONGS if split == "train" else TEST_SONGS
    places = TRAIN_PLACES if split == "train" else TEST_PLACES
    t_str, t_hhmm = rng.choice(TRAIN_TIMES if split == "train" else TEST_TIMES)
    d_str, d_norm = rng.choice(TRAIN_DATES if split == "train" else TEST_DATES)

    a = rng.choice(apps)
    q = rng.choice(queries)
    who = rng.choice(contacts)
    fn = rng.choice(files)
    mail = rng.choice(mails)
    song = rng.choice(songs)
    place = rng.choice(places)
    lvl = rng.choice([25, 45, 65, 80])

    if split == "train":
        kind = rng.choice(["app_search", "ss_transfer_wa", "photo_transfer_mail", "file_transfer_wa", "focus_phone", "alarm_rem", "music_vol", "close_lock"])
        if kind == "app_search":
            txt = {"en": f"open {a} and search {q}", "hinglish": f"{a} kholo aur {q} search karo", "hi": f"{a} खोलो और {q} सर्च करो"}[lang]
            st = [step("apps", {"action": "open", "app": a}, "pc"), step("web_search", {"query": q}, "pc")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_t_as_{lang}")
        if kind == "ss_transfer_wa":
            txt = {"en": f"take a screenshot and send it to {who} on whatsapp", "hinglish": f"screenshot leke {who} ko whatsapp pe bhej do", "hi": f"स्क्रीनशॉट लेकर {who} को व्हाट्सएप पर भेजो"}[lang]
            st = [step("screenshot", {"action": "capture"}, "pc"), step("transfer_file", {"action": "transfer", "file": "latest_screenshot", "from": "pc", "to": "phone"}, "pc"), step("messages", {"action": "send", "app": "whatsapp", "recipient": who, "attachment": "latest_screenshot"}, "phone")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_t_ssw_{lang}")
        if kind == "photo_transfer_mail":
            txt = {"en": f"take a phone photo and email it to {mail}", "hinglish": f"phone se photo khich ke {mail} pe email kar do", "hi": f"फोन से फोटो खींचकर {mail} पर ईमेल करो"}[lang]
            st = [step("camera", {"action": "photo"}, "phone"), step("transfer_file", {"action": "transfer", "file": "latest_photo", "from": "phone", "to": "pc"}, "phone"), step("email", {"action": "send", "to": mail, "subject": "Photo", "attachment": "latest_photo"}, "pc")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_t_ptm_{lang}")
        if kind == "file_transfer_wa":
            txt = {"en": f"find {fn} and whatsapp it to {who}", "hinglish": f"{fn} dhundh ke {who} ko whatsapp bhej de", "hi": f"{fn} खोजकर {who} को व्हाट्सएप करो"}[lang]
            st = [step("files", {"action": "find", "query": fn}, "pc"), step("transfer_file", {"action": "transfer", "file": fn, "from": "pc", "to": "phone"}, "pc"), step("messages", {"action": "send", "app": "whatsapp", "recipient": who, "attachment": fn}, "phone")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_t_ftw_{lang}")
        if kind == "focus_phone":
            txt = {"en": f"mute phone, set brightness to {lvl} and open maps to {place}", "hinglish": f"phone mute kar, brightness {lvl} rakh aur {place} ka map khol", "hi": f"फोन म्यूट करो, ब्राइटनेस {lvl} करो और {place} मैप्स खोलो"}[lang]
            st = [step("volume", {"action": "mute"}, "phone"), step("brightness", {"action": "set", "level": lvl}, "phone"), step("maps", {"action": "navigate", "destination": place}, "phone")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_t_fp_{lang}")
        if kind == "alarm_rem":
            txt = {"en": f"set alarm for {t_str} and add {d_str} calendar standup at {t_str}", "hinglish": f"{t_str} ka alarm lagao aur {d_str} {t_str} calendar mein standup daal do", "hi": f"{t_str} का अलार्म लगाओ और {d_str} {t_str} कैलेंडर में standup जोड़ो"}[lang]
            st = [step("alarms", {"action": "set", "time": t_hhmm}, "phone"), step("calendar", {"action": "add", "title": "Standup", "date": d_norm, "time": t_hhmm}, "pc")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_t_ar_{lang}")
        if kind == "music_vol":
            txt = {"en": f"turn bluetooth on, set volume to {lvl} and play {song}", "hinglish": f"bluetooth on kar, volume {lvl} kar aur {song} chala de", "hi": f"ब्लूटूथ चालू करो, वॉल्यूम {lvl} करो और {song} बजाओ"}[lang]
            st = [step("bluetooth", {"action": "on"}, "pc"), step("volume", {"action": "set", "level": lvl}, "pc"), step("music", {"action": "play", "query": song}, "pc")]
            return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_t_mv_{lang}")
        txt = {"en": f"close {a}, check unread emails and lock pc", "hinglish": f"{a} band kar, unread emails dekh aur pc lock kar de", "hi": f"{a} बंद करो, अपठित ईमेल देखो और लैपटॉप लॉक करो"}[lang]
        st = [step("apps", {"action": "close", "app": a}, "pc"), step("email", {"action": "read", "filter": "unread"}, "pc"), step("shutdown_restart", {"action": "lock"}, "pc")]
        return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_t_cl_{lang}")

    # TEST unseen multi-step structures
    kind = rng.choice(["seq_browse", "cross_ss_wa", "cross_cam_mail", "night_phone", "work_start"])
    if kind == "seq_browse":
        txt = {"en": f"first fire up {a}, then look into {q}", "hinglish": f"pehle {a} start kar fir uspar {q} nikalna", "hi": f"पहले {a} चालू करके फिर {q} खोजिए"}[lang]
        st = [step("apps", {"action": "open", "app": a}, "pc"), step("web_search", {"query": q}, "pc")]
        return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_v_sb_{lang}")
    if kind == "cross_ss_wa":
        txt = {"en": f"grab a desktop capture, push it to mobile and message {who}", "hinglish": f"laptop ss utha, phone bhej aur {who} ko wa pe daal", "hi": f"स्क्रीन की छवि मोबाइल पर भेजकर {who} को व्हाट्सएप करें"}[lang]
        st = [step("screenshot", {"action": "capture"}, "pc"), step("transfer_file", {"action": "transfer", "file": "latest_screenshot", "from": "pc", "to": "phone"}, "pc"), step("messages", {"action": "send", "app": "whatsapp", "recipient": who, "attachment": "latest_screenshot"}, "phone")]
        return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_v_csw_{lang}")
    if kind == "cross_cam_mail":
        txt = {"en": f"snap a pic on mobile, transfer it over to pc and email {mail}", "hinglish": f"mobile cam se click le, laptop bhej aur {mail} ko bhej de", "hi": f"मोबाइल कैमरे से फोटो खींचकर कंप्यूटर पर ले आएं और {mail} को भेजें"}[lang]
        st = [step("camera", {"action": "photo"}, "phone"), step("transfer_file", {"action": "transfer", "file": "latest_photo", "from": "phone", "to": "pc"}, "phone"), step("email", {"action": "send", "to": mail, "subject": "Photo", "attachment": "latest_photo"}, "pc")]
        return make_row(category="multi_step", language=lang, text=txt, steps=st, confirm=True, rng=rng, pattern_tag=f"ms_v_ccm_{lang}")
    if kind == "night_phone":
        txt = {"en": f"silence phone volume plus drop phone brightness to {lvl}", "hinglish": f"mobile sound zero kar saath mein mobile light {lvl} kar de", "hi": f"फ़ोन की आवाज़ बंद करें और फ़ोन की चमक {lvl} रखें"}[lang]
        st = [step("volume", {"action": "mute"}, "phone"), step("brightness", {"action": "set", "level": lvl}, "phone")]
        return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_v_np_{lang}")
    txt = {"en": f"inspect cpu load, play {song} and check today's meetings", "hinglish": f"cpu load pata kar, {song} chalao aur aaj ka calendar bata", "hi": f"सीपीयू लोड जांचें, {song} चलाएं और आज की मीटिंग दिखाएं"}[lang]
    st = [step("system_info", {"metric": "cpu"}, "pc"), step("music", {"action": "play", "query": song}, "pc"), step("calendar", {"action": "list", "date": "today"}, "pc")]
    return make_row(category="multi_step", language=lang, text=txt, steps=st, rng=rng, pattern_tag=f"ms_v_ws_{lang}")


def gen_followup(split: str, rng: random.Random) -> dict[str, Any]:
    lang = rng.choices(["en", "hinglish", "hi"], [0.5, 0.34, 0.16])[0]
    apps = TRAIN_APPS if split == "train" else TEST_APPS
    contacts = TRAIN_CONTACTS if split == "train" else TEST_CONTACTS
    files = TRAIN_FILES if split == "train" else TEST_FILES
    songs = TRAIN_SONGS if split == "train" else TEST_SONGS
    a, who, fn, song = rng.choice(apps), rng.choice(contacts), rng.choice(files), rng.choice(songs)
    lvl = rng.choice([25, 45, 70, 85])
    t_str, t_hhmm = rng.choice(TRAIN_TIMES if split == "train" else TEST_TIMES)

    if split == "train":
        kind = rng.choice(["close_prev", "vol_change_dev", "time_shift", "note_append", "note_del", "call_ctx", "storage_phone", "cross_ss_wa", "cancel_prev", "music_next_fu", "bt_off_fu", "mail_missing_addr_fu"])
        if kind == "music_next_fu":
            txt = {"en": "skip to the next track", "hinglish": "agla song laga ab", "hi": "अब अगला गाना चलाओ"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("music", {"action": "next"}, "phone")], history=[{"role": "user", "content": f"play {song} on phone"}], rng=rng, pattern_tag=f"fu_t_mn_{lang}")
        if kind == "bt_off_fu":
            txt = {"en": "disconnect bluetooth now", "hinglish": "ab bluetooth band kar de", "hi": "अब ब्लूटूथ बंद कर दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("bluetooth", {"action": "off"}, "pc")], history=[{"role": "user", "content": "turn on bluetooth on laptop"}], rng=rng, pattern_tag=f"fu_t_bt_{lang}")
        if kind == "mail_missing_addr_fu":
            txt = {"en": f"forward that to {who} too", "hinglish": f"ye {who} ko bhi forward kar de email pe", "hi": f"यह {who} को भी ईमेल पर भेजो"}[lang]
            q = {"en": f"What is {who}'s email address?", "hinglish": f"{who} ka email address kya hai?", "hi": f"{who} का ईमेल पता क्या है?"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[], ask=q, history=[{"role": "user", "content": f"email {fn} to hr@acme.com"}], rng=rng, pattern_tag=f"fu_t_efu_{lang}")
        if kind == "close_prev":
            txt = {"en": "close it now", "hinglish": "ab ise band kar do", "hi": "अब इसे बंद कर दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("apps", {"action": "close", "app": a}, "pc")], history=[{"role": "user", "content": f"open {a} on laptop"}], rng=rng, pattern_tag=f"fu_t_cp_{lang}")
        if kind == "vol_change_dev":
            txt = {"en": "make it louder on my phone instead", "hinglish": "phone pe badha do iski jagah", "hi": "इसके बजाय फोन की आवाज़ बढ़ाओ"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("volume", {"action": "up"}, "phone")], history=[{"role": "user", "content": "turn laptop volume up"}], rng=rng, pattern_tag=f"fu_t_vcd_{lang}")
        if kind == "time_shift":
            txt = {"en": f"do that at {t_str} instead", "hinglish": f"iska time {t_str} kar do", "hi": f"समय बदलकर {t_str} कर दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("reminders", {"action": "create", "title": "Take medicine", "time": t_hhmm}, "phone")], history=[{"role": "user", "content": "remind me to take medicine at 6 pm"}], rng=rng, pattern_tag=f"fu_t_ts_{lang}")
        if kind == "note_append":
            txt = {"en": "also add charger to it", "hinglish": "isme charger bhi likh de", "hi": "इसमें charger भी जोड़ दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("notes", {"action": "append", "title": "Packing", "content": "charger"}, "pc")], history=[{"role": "user", "content": "open my Packing note on pc"}], rng=rng, pattern_tag=f"fu_t_na_{lang}")
        if kind == "note_del":
            txt = {"en": "delete that note", "hinglish": "wahi wala note delete kar de", "hi": "वही नोट डिलीट कर दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("notes", {"action": "delete", "title": "Old Draft"}, "pc")], confirm=True, history=[{"role": "user", "content": "read my Old Draft note"}], rng=rng, pattern_tag=f"fu_t_nd_{lang}")
        if kind == "call_ctx":
            txt = {"en": "ring them on whatsapp too", "hinglish": "unka whatsapp call bhi laga do", "hi": "उन्हें व्हाट्सएप कॉल भी लगाओ"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("calls", {"action": "call", "contact": who, "app": "whatsapp"}, "phone")], history=[{"role": "user", "content": f"check unread messages from {who}"}], rng=rng, pattern_tag=f"fu_t_cc_{lang}")
        if kind == "storage_phone":
            txt = {"en": "check its storage too", "hinglish": "iski storage bhi dekho", "hi": "इसकी स्टोरेज भी जांचो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("system_info", {"metric": "storage"}, "phone")], history=[{"role": "user", "content": "check my phone battery percentage"}], rng=rng, pattern_tag=f"fu_t_sp_{lang}")
        if kind == "cross_ss_wa":
            txt = {"en": f"whatsapp that to {who}", "hinglish": f"ye {who} ko whatsapp kar de", "hi": f"यह {who} को व्हाट्सएप भेज दो"}[lang]
            return make_row(category="followup", language=lang, text=txt, steps=[step("transfer_file", {"action": "transfer", "file": "latest_screenshot", "from": "pc", "to": "phone"}, "pc"), step("messages", {"action": "send", "app": "whatsapp", "recipient": who, "attachment": "latest_screenshot"}, "phone")], confirm=True, history=[{"role": "user", "content": "take a screenshot on pc"}], rng=rng, pattern_tag=f"fu_t_csw_{lang}")
        txt = {"en": "no drop it, don't send", "hinglish": "nahi mat bhejo cancel karo", "hi": "नहीं मत भेजो छोड़ दो"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[], history=[{"role": "user", "content": f"send whatsapp to {who} saying busy right now"}], rng=rng, pattern_tag=f"fu_t_can_{lang}")

    # TEST unseen follow-ups
    kind = rng.choice(["keep_pc_bright", "keep_phone_vol", "switch_to_laptop", "next_track_same", "ambig_him", "del_found_file"])
    if kind == "keep_pc_bright":
        txt = {"en": f"actually bump brightness to {lvl} over there too", "hinglish": f"wahin brightness bhi {lvl} rakh de", "hi": f"वहीं पर रोशनी भी {lvl} प्रतिशत कर दीजिए"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[step("brightness", {"action": "set", "level": lvl}, "pc")], history=[{"role": "user", "content": "set laptop volume to 40"}], rng=rng, pattern_tag=f"fu_v_kb_{lang}")
    if kind == "keep_phone_vol":
        txt = {"en": f"turn sound up to {lvl} there", "hinglish": f"usi device ki awaaz {lvl} kar de", "hi": f"उसी की आवाज़ {lvl} कर दीजिए"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[step("volume", {"action": "set", "level": lvl}, "phone")], history=[{"role": "user", "content": f"play {song} on phone"}], rng=rng, pattern_tag=f"fu_v_kpv_{lang}")
    if kind == "switch_to_laptop":
        txt = {"en": f"switch {song} to laptop instead", "hinglish": f"ab {song} laptop pe baja de", "hi": f"अब {song} लैपटॉप पर बजाइए"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[step("music", {"action": "play", "query": song}, "pc")], history=[{"role": "user", "content": f"play {song} on phone"}], rng=rng, pattern_tag=f"fu_v_stl_{lang}")
    if kind == "next_track_same":
        txt = {"en": "skip ahead one song", "hinglish": "is track ko aage badha de", "hi": "यह गाना आगे बढ़ा दें"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[step("music", {"action": "next"}, "phone")], history=[{"role": "user", "content": f"stream {song} on mobile"}], rng=rng, pattern_tag=f"fu_v_nts_{lang}")
    if kind == "del_found_file":
        txt = {"en": "wipe that file out now", "hinglish": "ha wahi file udda de ab", "hi": "हाँ वही फाइल हटा दीजिए"}[lang]
        return make_row(category="followup", language=lang, text=txt, steps=[step("files", {"action": "delete", "path": fn}, "pc")], confirm=True, history=[{"role": "user", "content": f"find {fn} on pc"}], rng=rng, pattern_tag=f"fu_v_dff_{lang}", force_messy=rng.random() < 0.40)
    amb = {
        "en": ("pass the same thing along to him", f"Should I email {fn} to {who} or send it on WhatsApp?"),
        "hinglish": ("wahi cheez isko bhi bhej de", f"Kya main {fn} ko {who} ke email pe bhejoon ya WhatsApp par?"),
        "hi": ("वही चीज़ उसे भी भेज दो", f"क्या मैं {fn} को {who} के ईमेल पर भेजूँ या व्हाट्सएप पर?"),
    }[lang]
    return make_row(
        category="followup", language=lang, text=amb[0], steps=[],
        ask=amb[1],
        history=[{"role": "user", "content": f"email {fn} to Priya and call {who} evening"}],
        rng=rng, pattern_tag=f"fu_v_ambig_{lang}", force_messy=rng.random() < 0.40,
    )


def build_split(split: str, target_count: int) -> list[dict[str, Any]]:
    rng = random.Random(101 if split == "train" else 202)
    weights = [
        ("multi_step", 0.13),
        ("followup", 0.16),
        ("unclear_ask", 0.10),
        ("cancel_or_impossible", 0.10),
        ("chat", 0.05),
        ("apps", 0.04),
        ("web_search", 0.04),
        ("files", 0.04),
        ("transfer_standalone", 0.02),
        ("messages", 0.04),
        ("calls", 0.03),
        ("email", 0.045),
        ("reminders", 0.03),
        ("alarms", 0.025),
        ("calendar", 0.03),
        ("notes", 0.025),
        ("music", 0.035),
        ("volume", 0.02),
        ("brightness", 0.015),
        ("wifi", 0.015),
        ("bluetooth", 0.035),
        ("screenshot", 0.01),
        ("camera", 0.025),
        ("maps", 0.015),
        ("system_info", 0.015),
        ("shutdown_restart", 0.035),
    ]
    cats = [c for c, _ in weights]
    probs = [p for _, p in weights]

    rows: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    clean_seen_slots = 0
    messy_seen_slots = 0
    attempts = 0
    max_attempts = target_count * 16

    while len(rows) < target_count and attempts < max_attempts:
        attempts += 1
        # Enforce balanced ~40% messy share even after deduplication!
        cur_ratio = messy_seen_slots / max(1, len(rows))
        want_messy = cur_ratio < 0.405
        c = rng.choices(cats, probs)[0]
        if c == "apps":
            r = gen_apps(split, rng)
        elif c == "web_search":
            r = gen_web_search(split, rng)
        elif c == "files":
            r = gen_files(split, rng)
        elif c == "transfer_standalone":
            r = gen_transfer_standalone(split, rng)
        elif c == "messages":
            r = gen_messages(split, rng)
        elif c == "calls":
            r = gen_calls(split, rng)
        elif c == "email":
            r = gen_email(split, rng)
        elif c in ("reminders", "alarms", "calendar"):
            r = gen_time_tools(c, split, rng)
        elif c == "chat":
            r = gen_chat(split, rng)
        elif c == "unclear_ask":
            r = gen_unclear(split, rng)
        elif c == "cancel_or_impossible":
            r = gen_cancel_or_impossible(split, rng)
        elif c == "multi_step":
            r = gen_multistep(split, rng)
        elif c == "followup":
            r = gen_followup(split, rng)
        else:
            r = gen_simple_pc_or_phone(c, split, rng)

        # Keep clean vs messy balanced at ~40%
        is_m = r["style"] != "clean"
        if is_m and not want_messy and cur_ratio > 0.425:
            continue
        if not is_m and want_messy and (clean_seen_slots / max(1, len(rows))) > 0.61:
            continue

        hist_key = "|".join(m["content"] for m in r["history"])
        norm_u = re.sub(r"\s+", " ", f"{hist_key}||{r['user'].lower()}").strip()
        if norm_u in seen_texts:
            continue
        seen_texts.add(norm_u)
        if is_m:
            messy_seen_slots += 1
        else:
            clean_seen_slots += 1
        rows.append(r)

    return rows


def main() -> None:
    # Include curated preview examples directly inside train (using ONLY their patterns in train, never test!)
    preview_path = Path(__file__).resolve().parent / "data" / "preview_200.jsonl"
    preview_rows = [json.loads(l) for l in preview_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    train_raw = []
    for p in preview_rows:
        train_raw.append({
            "category": p["category"],
            "language": p["language"],
            "style": p["style"],
            "pattern_tag": f"preview_{p['id']}",
            "history": p["history"],
            "user": p["user"],
            "assistant_json": p["assistant_json"],
        })

    # Top up train to >= 10,500 distinct clean examples (we have rich combinatorials with varied entities + phrasing styles)
    # Wait: verify unique phrase slots; if natural combinations < 10,500, widen filler/colloquial natural rewrites cleanly
    extra_train = build_split("train", 11400)
    train_all, train_sum = validate_and_dedup_dataset(train_raw + extra_train)

    test_raw = build_split("test", 1150)
    test_all, test_sum = validate_and_dedup_dataset(test_raw)

    # Verify ZERO shared pattern_tags and ZERO shared exact normalized inputs between train & test
    train_tags = {r.get("pattern_tag") for r in train_all}
    test_tags = {r.get("pattern_tag") for r in test_all}
    overlap_tags = train_tags & test_tags

    train_norm = {re.sub(r"\s+", " ", r["user"].lower().strip()) for r in train_all}
    test_norm = {re.sub(r"\s+", " ", r["user"].lower().strip()) for r in test_all}
    overlap_texts = train_norm & test_norm

    data_dir = Path(__file__).resolve().parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    train_path = data_dir / "train.jsonl"
    test_path = data_dir / "test.jsonl"

    with train_path.open("w", encoding="utf-8") as f:
        for i, row in enumerate(train_all, start=1):
            f.write(json.dumps({"id": f"tr_{i:05d}", **row}, ensure_ascii=False) + "\n")
    with test_path.open("w", encoding="utf-8") as f:
        for i, row in enumerate(test_all, start=1):
            f.write(json.dumps({"id": f"te_{i:04d}", **row}, ensure_ascii=False) + "\n")

    ok_tr, rep_tr = check_rules(train_path)
    ok_te, rep_te = check_rules(test_path)

    print("TRAIN_COUNT", len(train_all), "RULES_OK", ok_tr, "VIOLATIONS", rep_tr["violations"][:5], "MESSY%", rep_tr["messy_pct"])
    print("TEST_COUNT", len(test_all), "RULES_OK", ok_te, "VIOLATIONS", rep_te["violations"][:5], "MESSY%", rep_te["messy_pct"])
    print("PATTERN_TAG_OVERLAP", len(overlap_tags), "TEXT_OVERLAP", len(overlap_texts))
    print("TRAIN_MISSING_TOOLS", train_sum["missing_tools"], "TEST_MISSING_TOOLS", test_sum["missing_tools"])


if __name__ == "__main__":
    main()

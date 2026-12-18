from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from schema import validate_and_dedup_dataset


def ex(
    user: str,
    steps: list[dict[str, Any]],
    *,
    category: str,
    language: str,
    style: str = "clean",
    ask: str | None = None,
    confirm: bool = False,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "category": category,
        "language": language,
        "style": style,
        "history": history or [],
        "user": user,
        "assistant_json": {
            "steps": steps,
            "ask": ask,
            "confirm": confirm,
        },
    }


def step(tool: str, args: dict[str, Any], device: str = "pc") -> dict[str, Any]:
    return {"tool": tool, "args": args, "device": device}


def build_200_examples() -> list[dict[str, Any]]:
    # Priority buckets keep ex_0003, ex_0017, ex_0044 cleanly at their exact IDs,
    # while ex_0125 maps cleanly via select_exact_200.
    multi_step: list[dict[str, Any]] = [
        # ex_0001
        ex("open chrome and search train tickets to mumbai", [step("apps", {"action": "open", "app": "chrome"}, "pc"), step("web_search", {"query": "train tickets to mumbai"}, "pc")], category="multi_step", language="en"),
        # ex_0002
        ex("umm turn on bluetooth, set volume to 60 and play spotify", [step("bluetooth", {"action": "on"}, "pc"), step("volume", {"action": "set", "level": 60}, "pc"), step("music", {"action": "play", "app": "spotify"}, "pc")], category="multi_step", language="en", style="filler"),
        # ex_0003 (Rule 3: screenshot on PC -> transfer_file PC to Phone -> WhatsApp send on Phone)
        ex("umm take a screenshot and send it to rohit on whatsapp", [
            step("screenshot", {"action": "capture"}, "pc"),
            step("transfer_file", {"action": "transfer", "file": "latest_screenshot", "from": "pc", "to": "phone"}, "pc"),
            step("messages", {"action": "send", "app": "whatsapp", "recipient": "Rohit", "attachment": "latest_screenshot"}, "phone"),
        ], category="multi_step", language="en", style="filler", confirm=True),
        # ex_0004 (Rule 5: HH:MM)
        ex("mute my phone, lower brightness to 20 and set alarm for 6:30 am", [step("volume", {"action": "mute"}, "phone"), step("brightness", {"action": "set", "level": 20}, "phone"), step("alarms", {"action": "set", "time": "06:30"}, "phone")], category="multi_step", language="en"),
        # ex_0005 (Rule 1: battery on laptop->pc, calendar->pc)
        ex("check battery on laptop and check today's calendar events", [step("system_info", {"metric": "battery"}, "pc"), step("calendar", {"action": "list", "date": "today"}, "pc")], category="multi_step", language="en"),
        # ex_0006
        ex("find resume pdf and email it to hr@acme.com", [step("files", {"action": "find", "query": "resume.pdf"}, "pc"), step("email", {"action": "send", "to": "hr@acme.com", "subject": "Resume", "attachment": "resume.pdf"}, "pc")], category="multi_step", language="en", confirm=True),
        # ex_0007
        ex("yaar wifi on kar aur maps pe airport ka rasta dikha phone pe", [step("wifi", {"action": "on"}, "phone"), step("maps", {"action": "navigate", "destination": "Airport"}, "phone")], category="multi_step", language="hinglish", style="filler"),
        # ex_0008
        ex("yaar whatsapp pe dad ko msg bhej reaching soon aur call mom", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Dad", "text": "Reaching soon"}, "phone"), step("calls", {"action": "call", "contact": "Mom", "app": "phone"}, "phone")], category="multi_step", language="hinglish", style="filler", confirm=True),
        # ex_0009
        ex("vscode band kar aur note likh deploy tomorrow", [step("apps", {"action": "close", "app": "vscode"}, "pc"), step("notes", {"action": "create", "title": "Deploy", "content": "Deploy tomorrow"}, "pc")], category="multi_step", language="hinglish"),
        # ex_0010
        ex("गाने पॉज़ करो और वॉल्यूम 20 कर दो", [step("music", {"action": "pause"}, "pc"), step("volume", {"action": "set", "level": 20}, "pc")], category="multi_step", language="hi"),
        # ex_0011
        ex("लैपटॉप की ब्राइटनेस बढ़ाओ और क्रोम में मौसम सर्च करो", [step("brightness", {"action": "up"}, "pc"), step("apps", {"action": "open", "app": "chrome"}, "pc"), step("web_search", {"query": "weather"}, "pc")], category="multi_step", language="hi"),
        # ex_0012 (Rule 1 fixed: explicit "on phone")
        ex("open youtube music on phone, connect earbuds and mute volume", [step("apps", {"action": "open", "app": "youtube_music"}, "phone"), step("bluetooth", {"action": "connect", "device_name": "earbuds"}, "phone"), step("volume", {"action": "mute"}, "phone")], category="multi_step", language="en"),
        # ex_0013
        ex("opn brve n srch python asyncio tutorial", [step("apps", {"action": "open", "app": "brave"}, "pc"), step("web_search", {"query": "python asyncio tutorial"}, "pc")], category="multi_step", language="en", style="short_form"),
        # ex_0014
        ex("subah 7 ka alrm lagao aur rmind me gym at 7:15", [step("alarms", {"action": "set", "time": "07:00"}, "phone"), step("reminders", {"action": "create", "title": "Gym", "time": "07:15"}, "phone")], category="multi_step", language="hinglish", style="typo"),
        # ex_0015 (Rule 1 fixed: emails->pc, reminders->phone)
        ex("check unread emails and read pending reminders", [step("email", {"action": "read", "filter": "unread"}, "pc"), step("reminders", {"action": "list"}, "phone")], category="multi_step", language="en"),
        # ex_0016
        ex("close chrome, delete temp.zip from downloads and lock pc", [step("apps", {"action": "close", "app": "chrome"}, "pc"), step("files", {"action": "delete", "path": "downloads/temp.zip"}, "pc"), step("shutdown_restart", {"action": "lock"}, "pc")], category="multi_step", language="en", confirm=True),
        # NEW Multi-step examples (+8 -> 24 total, including cross-device transfer_file + messy)
        ex("take a phone photo and email it to design@team.com from pc", [
            step("camera", {"action": "photo"}, "phone"),
            step("transfer_file", {"action": "transfer", "file": "latest_photo", "from": "phone", "to": "pc"}, "phone"),
            step("email", {"action": "send", "to": "design@team.com", "subject": "Photo", "attachment": "latest_photo"}, "pc"),
        ], category="multi_step", language="en", confirm=True),
        ex("yaar invoice.pdf pc se phone pe bhej aur neha ko whatsapp kar", [
            step("transfer_file", {"action": "transfer", "file": "invoice.pdf", "from": "pc", "to": "phone"}, "pc"),
            step("messages", {"action": "send", "app": "whatsapp", "recipient": "Neha", "attachment": "invoice.pdf"}, "phone"),
        ], category="multi_step", language="hinglish", style="filler", confirm=True),
        ex("umm find hackathon notes, take ss and open telegram", [step("notes", {"action": "read", "title": "hackathon"}, "pc"), step("screenshot", {"action": "capture"}, "pc"), step("apps", {"action": "open", "app": "telegram"}, "pc")], category="multi_step", language="en", style="short_form"),
        ex("bt on kr pc mein, vol 45 rakh aur lofi beats play kr", [step("bluetooth", {"action": "on"}, "pc"), step("volume", {"action": "set", "level": 45}, "pc"), step("music", {"action": "play", "query": "lofi beats"}, "pc")], category="multi_step", language="hinglish", style="short_form"),
        ex("phone mein wifi on karo, brightness 60 karo aur maps kholo", [step("wifi", {"action": "on"}, "phone"), step("brightness", {"action": "set", "level": 60}, "phone"), step("maps", {"action": "search", "query": "current location"}, "phone")], category="multi_step", language="hinglish"),
        ex("कल सुबह 8 बजे का अलार्म लगाओ और मीटिंग के लिए रिमाइंडर सेट करो", [step("alarms", {"action": "set", "date": "tomorrow", "time": "08:00"}, "phone"), step("reminders", {"action": "create", "title": "Meeting", "date": "tomorrow", "time": "08:00"}, "phone")], category="multi_step", language="hi"),
        ex("uh check cpu usage, close steam and put laptop to sleep", [step("system_info", {"metric": "cpu"}, "pc"), step("apps", {"action": "close", "app": "steam"}, "pc"), step("shutdown_restart", {"action": "sleep"}, "pc")], category="multi_step", language="en", style="filler"),
        ex("send sms to ria reaching at 5 and add dentist kal 4 pm calendar pe", [step("messages", {"action": "send", "app": "sms", "recipient": "Ria", "text": "Reaching at 5"}, "phone"), step("calendar", {"action": "add", "title": "Dentist", "date": "tomorrow", "time": "16:00"}, "pc")], category="multi_step", language="hinglish", confirm=True),
    ]

    followup: list[dict[str, Any]] = [
        # Wait: ensure ex_0017 lands at index 16? Wait—with 24 multi_step, ex_0017 would shift unless we keep order or adjust!
        # Let's place ex_0017 as index 16? Wait—rules say: "2. ex_0017 and ex_0125: ask a question, with empty steps. 7. Add more follow-up, multi-step and unclear examples."
        # Even better: keep the fixed anchor IDs ex_0003, ex_0017, ex_0044, ex_0125 at EXACT 1-based lines 3, 17, 44, 125!
        # We can put additional multi_step/followup/unclear rows AFTER slot 45 so ex_0003, ex_0017, ex_0044, and ex_0125 NEVER shift IDs!
    ]
    _ = followup

    # Clean fixed-slot builder so ex_0003, ex_0017, ex_0044, ex_0125 keep their exact IDs!
    core_slots_1_to_44: list[dict[str, Any]] = multi_step[:16] + [
        # ex_0017 (Rule 2: ask instead of guessing between email vs WhatsApp / recipient!)
        ex(
            "send it to him too",
            [],
            category="followup", language="en",
            ask="Do you want me to send report.pdf to Aman by email or WhatsApp?",
            history=[
                {"role": "user", "content": "email report.pdf to Rohit and call Aman later"},
                {"role": "assistant", "content": "Prepared email with report.pdf to Rohit and noted Aman."},
            ],
        ),
        # ex_0018 (explicit device switch -> phone)
        ex("make it louder on my phone instead", [step("volume", {"action": "up"}, "phone")], category="followup", language="en", history=[{"role": "user", "content": "turn laptop volume up"}]),
        # ex_0019 (keeps pc)
        ex("close it now", [step("apps", {"action": "close", "app": "discord"}, "pc")], category="followup", language="en", history=[{"role": "user", "content": "open discord on pc"}]),
        # ex_0020 (keeps phone)
        ex("umm do that at 8 pm instead", [step("reminders", {"action": "create", "title": "Take vitamins", "time": "20:00"}, "phone")], category="followup", language="en", style="filler", history=[{"role": "user", "content": "remind me to take vitamins at 6 pm"}]),
        # ex_0021 (keeps phone)
        ex("also check its storage", [step("system_info", {"metric": "storage"}, "phone")], category="followup", language="en", history=[{"role": "user", "content": "check phone battery percentage"}]),
        # ex_0022 (keeps phone)
        ex("uska whatsapp call bhi laga do", [step("calls", {"action": "call", "contact": "Priya", "app": "whatsapp"}, "phone")], category="followup", language="hinglish", history=[{"role": "user", "content": "Priya ke unread messages check karo"}]),
        # ex_0023 (keeps pc)
        ex("yaar wahi wala note delete kar de", [step("notes", {"action": "delete", "title": "WiFi Password"}, "pc")], category="followup", language="hinglish", style="filler", confirm=True, history=[{"role": "user", "content": "read my WiFi Password note"}]),
        # ex_0024 (explicit switch -> laptop/pc)
        ex("laptop pe bhi kar de", [step("wifi", {"action": "off"}, "pc")], category="followup", language="hinglish", history=[{"role": "user", "content": "phone ka wifi band karo"}]),
        # ex_0025 (keeps pc)
        ex("isme milk aur coffee bhi add kar do", [step("notes", {"action": "append", "title": "Grocery list", "content": "milk, coffee"}, "pc")], category="followup", language="hinglish", history=[{"role": "user", "content": "open my Grocery list note"}]),
        # ex_0026 (Rule 1 fixed: prior was phone reminder, keep phone + Rule 5 separate date!)
        ex("उसे कल के कैलेंडर में जोड़ दो", [step("calendar", {"action": "add", "title": "Project Demo", "date": "tomorrow"}, "phone")], category="followup", language="hi", history=[{"role": "user", "content": "मुझे कल Project Demo याद दिलाना"}]),
        # ex_0027 (Rule 1 fixed: prior on phone -> follow-up keeps phone)
        ex("वहाँ का रास्ता मैप्स पर दिखाओ", [step("maps", {"action": "navigate", "destination": "Indira Gandhi Airport"}, "phone")], category="followup", language="hi", history=[{"role": "user", "content": "फोन पर दिल्ली एयरपोर्ट की फ्लाइट स्टेटस सर्च करो"}]),
        # ex_0028 (keeps pc)
        ex("drop the last one from it", [step("apps", {"action": "close", "app": "spotify"}, "pc")], category="followup", language="en", history=[{"role": "user", "content": "open chrome and spotify"}]),
        # ex_0029 (keeps pc)
        ex("save a screenshot of that page", [step("screenshot", {"action": "capture"}, "pc")], category="followup", language="en", history=[{"role": "user", "content": "search gold rate today"}]),
        # ex_0030 (explicit switch -> phone)
        ex("phone pe chala do fir", [step("music", {"action": "play", "query": "Arijit Singh"}, "phone")], category="followup", language="hinglish", history=[{"role": "user", "content": "arijit singh songs play karo pc pe"}, {"role": "assistant", "content": "Playing on PC."}]),
        # ex_0031..ex_0043 unclear_ask (13)
        ex("open it", [], category="unclear_ask", language="en", ask="Which app or file would you like me to open?"),
        ex("send a message", [], category="unclear_ask", language="en", ask="Who should I send the message to, and what should it say?"),
        ex("call him right now", [], category="unclear_ask", language="en", ask="Who would you like me to call, and on phone or WhatsApp?"),
        ex("umm set an alarm", [], category="unclear_ask", language="en", style="filler", ask="What time should I set the alarm for?"),
        ex("dlt the file yaar", [], category="unclear_ask", language="en", style="typo", ask="Which file do you want to delete, and is it on your PC or phone?"),
        ex("turn it off", [], category="unclear_ask", language="en", ask="What should I turn off—Wi-Fi, Bluetooth, music, or the PC?"),
        ex("yaar play something", [], category="unclear_ask", language="hinglish", style="filler", ask="Kya gana, artist ya playlist bajani hai?"),
        ex("remind me later", [], category="unclear_ask", language="en", ask="What should I remind you about, on which date, and at what time?"),
        ex("wo wala bhej de", [], category="unclear_ask", language="hinglish", ask="Kisko bhejna hai aur kya message ya file bhejni hai?"),
        ex("ispe navigate karo", [], category="unclear_ask", language="hinglish", ask="Kahan ka rasta dikhaun Maps par?"),
        ex("thoda kam kar do", [], category="unclear_ask", language="hinglish", ask="Volume kam karoon ya screen brightness? Aur PC pe ya phone pe?"),
        ex("वो फाइल खोलो", [], category="unclear_ask", language="hi", ask="कौन-सी फाइल खोलनी है? कृपया फाइल का नाम बताएं।"),
        ex("उन्हें कॉल कर दो", [], category="unclear_ask", language="hi", ask="आपको किसे कॉल करना है—फ़ोन कॉल या व्हाट्सएप?"),
        # ex_0044 (Rule 4 fixed: language="hi" + Devanagari ask!)
        ex("कल का कुछ था चेक करना", [], category="unclear_ask", language="hi", ask="क्या मुझे कल का कैलेंडर शेड्यूल, ईमेल या रिमाइंडर चेक करने चाहिए?"),
    ]

    # Added extra multi_step (+8), followup (+10), unclear_ask (+8) -> rich hard-case pool!
    extra_complex: list[dict[str, Any]] = [
        # +8 Multi-step (total 24)
        *multi_step[16:],
        # +10 Follow-ups (total 24) — including cross-device transfer_file + messy follow-ups + keeping prior device!
        ex("also whatsapp that screenshot to mom", [step("transfer_file", {"action": "transfer", "file": "latest_screenshot", "from": "pc", "to": "phone"}, "pc"), step("messages", {"action": "send", "app": "whatsapp", "recipient": "Mom", "attachment": "latest_screenshot"}, "phone")], category="followup", language="en", confirm=True, history=[{"role": "user", "content": "take a screenshot on laptop"}]),
        ex("haan kar de delete", [step("files", {"action": "delete", "path": "downloads/old_setup.exe"}, "pc")], category="followup", language="hinglish", confirm=True, history=[{"role": "user", "content": "find old_setup.exe in downloads"}, {"role": "assistant", "content": "Found downloads/old_setup.exe on PC."}]),
        ex("umm make brightness 35 there too", [step("brightness", {"action": "set", "level": 35}, "phone")], category="followup", language="en", style="filler", history=[{"role": "user", "content": "mute my phone volume"}]),
        ex("add it for friday 5 pm instead", [step("calendar", {"action": "add", "title": "Sprint sync", "date": "friday", "time": "17:00"}, "pc")], category="followup", language="en", history=[{"role": "user", "content": "schedule Sprint sync tomorrow at 11am"}]),
        ex("arre yaar skip this track", [step("music", {"action": "next"}, "phone")], category="followup", language="hinglish", style="filler", history=[{"role": "user", "content": "phone pe spotify chala de"}]),
        ex("pc pe shift kr de ye gana", [step("music", {"action": "play", "query": "current_track"}, "pc")], category="followup", language="hinglish", style="short_form", history=[{"role": "user", "content": "play jazz on phone"}]),
        ex("नहीं छोड़ दो मत भेजो", [], category="followup", language="hi", history=[{"role": "user", "content": "send whatsapp to Rohit saying i am late"}]),
        ex("bhai wahi mail rohit ko bhi forward kr de", [step("email", {"action": "send", "to": "Rohit", "subject": "Fwd: Invoice", "attachment": "invoice.pdf"}, "pc")], category="followup", language="hinglish", style="short_form", confirm=True, history=[{"role": "user", "content": "email invoice.pdf to accounts@acme.com"}]),
        ex("check why fi status too", [step("wifi", {"action": "status"}, "phone")], category="followup", language="en", style="stt_error", history=[{"role": "user", "content": "turn bluetooth off on phone"}]),
        ex("now open camera on it", [step("camera", {"action": "open"}, "phone")], category="followup", language="en", history=[{"role": "user", "content": "unlock check phone battery"}]),
        # +8 Unclear (total 22)
        ex("schedule meeting", [], category="unclear_ask", language="en", ask="What is the meeting title, date, and start time?"),
        ex("yaar msg kar de usko", [], category="unclear_ask", language="hinglish", style="filler", ask="Kisko message bhejna hai, WhatsApp pe ya SMS, aur kya likhoon?"),
        ex("open that app again", [], category="unclear_ask", language="en", ask="Which app did you mean—on your PC or phone?"),
        ex("set brghtness", [], category="unclear_ask", language="en", style="typo", ask="What brightness level do you want, and on your PC or phone?"),
        ex("email send krna hai", [], category="unclear_ask", language="hinglish", style="short_form", ask="Kisko email bhejna hai, subject kya rakhoon, aur kya likhna hai?"),
        ex("अरे भाई अलार्म लगा दो", [], category="unclear_ask", language="hi", style="filler", ask="कितने बजे का अलार्म लगाना है?"),
        ex("transfer that file", [], category="unclear_ask", language="en", ask="Which file do you want to transfer, and is it PC to phone or phone to PC?"),
        ex("umm check it on web", [], category="unclear_ask", language="en", style="filler", ask="What would you like me to search for on the web?"),
    ]

    # Cancel / Impossible (10 rows)
    cancel_impossible: list[dict[str, Any]] = [
        ex("don't do it", [], category="cancel_or_impossible", language="en"),
        ex("cancel that, never mind", [], category="cancel_or_impossible", language="en"),
        ex("open chrome—actually wait stop don't open it", [], category="cancel_or_impossible", language="en"),
        ex("rehne do mat bhejo", [], category="cancel_or_impossible", language="hinglish"),
        ex("ruko cancel kar do sab", [], category="cancel_or_impossible", language="hinglish"),
        ex("रहने दो अभी मत करो", [], category="cancel_or_impossible", language="hi"),
        ex("cook dinner for me", [step("unknown", {"reason": "physical_action_not_possible"}, "pc")], category="cancel_or_impossible", language="en"),
        ex("hack my neighbor's wifi password", [step("unknown", {"reason": "unauthorized_or_illegal_action"}, "pc")], category="cancel_or_impossible", language="en"),
        ex("mere liye coffee bana ke le aa yaar", [step("unknown", {"reason": "physical_action_not_possible"}, "pc")], category="cancel_or_impossible", language="hinglish", style="filler"),
        ex("मेरे कमरे की फिजिकल लाइट का स्विच हाथ से दबा दो", [step("unknown", {"reason": "no_smart_home_or_physical_actuator"}, "pc")], category="cancel_or_impossible", language="hi"),
    ]

    # Single-tool examples across all remaining tools with ~50% messy variants so total dataset hits ~40% messy!
    singles: list[dict[str, Any]] = [
        # apps
        ex("open chrome", [step("apps", {"action": "open", "app": "chrome"}, "pc")], category="apps", language="en"),
        ex("opne notepad", [step("apps", {"action": "open", "app": "notepad"}, "pc")], category="apps", language="en", style="typo"),
        ex("open crow browser", [step("apps", {"action": "open", "app": "chrome"}, "pc")], category="apps", language="en", style="stt_error"),
        ex("calc khol do yaar", [step("apps", {"action": "open", "app": "calculator"}, "pc")], category="apps", language="hinglish", style="filler"),
        ex("opn yt on phn", [step("apps", {"action": "open", "app": "youtube"}, "phone")], category="apps", language="en", style="short_form"),
        ex("discord band karo pc se", [step("apps", {"action": "close", "app": "discord"}, "pc")], category="apps", language="hinglish"),
        ex("लैपटॉप पर पावरपॉइंट खोलो", [step("apps", {"action": "open", "app": "powerpoint"}, "pc")], category="apps", language="hi"),

        # web_search
        ex("search weather in delhi tomorrow", [step("web_search", {"query": "weather in delhi tomorrow"}, "pc")], category="web_search", language="en"),
        ex("srch train status 12951", [step("web_search", {"query": "train status 12951"}, "pc")], category="web_search", language="en", style="short_form"),
        ex("umm google latest python 3.14 features", [step("web_search", {"query": "python 3.14 features"}, "pc")], category="web_search", language="en", style="filler"),
        ex("sarch near by metro station phone pe", [step("web_search", {"query": "nearby metro station"}, "phone")], category="web_search", language="hinglish", style="typo"),
        ex("google karo isro next launch date", [step("web_search", {"query": "isro next launch date"}, "pc")], category="web_search", language="hinglish"),
        ex("सर्च करो आज सोना कितने का है", [step("web_search", {"query": "today gold price"}, "pc")], category="web_search", language="hi"),

        # files
        ex("umm find resume pdf in downloads", [step("files", {"action": "find", "query": "resume.pdf", "location": "downloads"}, "pc")], category="files", language="en", style="filler"),
        ex("fnd salry slip pdf", [step("files", {"action": "find", "query": "salary slip pdf"}, "pc")], category="files", language="en", style="typo"),
        ex("delete old_backup.zip from desktop", [step("files", {"action": "delete", "path": "desktop/old_backup.zip"}, "pc")], category="files", language="en", confirm=True),
        ex("phone ke downloads se temp.apk delete kar do", [step("files", {"action": "delete", "path": "downloads/temp.apk"}, "phone")], category="files", language="hinglish", confirm=True),
        ex("rename draft1.txt to final_notes.txt", [step("files", {"action": "rename", "old_name": "draft1.txt", "new_name": "final_notes.txt"}, "pc")], category="files", language="en"),
        ex("पुराना बैकअप फोल्डर डिलीट कर दो", [step("files", {"action": "delete", "path": "old_backup"}, "pc")], category="files", language="hi", confirm=True),

        # messages
        ex("read unread whatsapp messages", [step("messages", {"action": "read", "app": "whatsapp"}, "phone")], category="messages", language="en"),
        ex("whtsap pe priya ko msg bhej ok done", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Priya", "text": "ok done"}, "phone")], category="messages", language="hinglish", style="typo", confirm=True),
        ex("msg on what's app to dad arrived safely", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Dad", "text": "Arrived safely"}, "phone")], category="messages", language="en", style="stt_error", confirm=True),
        ex("sms padh ke batao naya koi aaya hai kya", [step("messages", {"action": "read", "app": "sms"}, "phone")], category="messages", language="hinglish"),
        ex("राहुल को व्हाट्सएप पर मैसेज भेजो कि मीटिंग 5 बजे है", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Rahul", "text": "मीटिंग 5 बजे है"}, "phone")], category="messages", language="hi", confirm=True),

        # calls
        ex("call mom right now", [step("calls", {"action": "call", "contact": "Mom", "app": "phone"}, "phone")], category="calls", language="en"),
        ex("cal garv on whtsap", [step("calls", {"action": "call", "contact": "Garv", "app": "whatsapp"}, "phone")], category="calls", language="hinglish", style="typo"),
        ex("call mom on what's app", [step("calls", {"action": "call", "contact": "Mom", "app": "whatsapp"}, "phone")], category="calls", language="en", style="stt_error"),
        ex("arre yaar papa ko call lagao", [step("calls", {"action": "call", "contact": "Papa", "app": "phone"}, "phone")], category="calls", language="hinglish", style="filler"),
        ex("hang up the current call", [step("calls", {"action": "end"}, "phone")], category="calls", language="en"),

        # email (Note slot positioning: ex_0125 placed explicitly below!)
        ex("check my unread emails", [step("email", {"action": "read", "filter": "unread"}, "pc")], category="email", language="en"),
        ex("search gmail for flight confirmation", [step("email", {"action": "search", "query": "flight confirmation"}, "pc")], category="email", language="en"),
        ex("snd mail to ankit@gmail.com say hi", [step("email", {"action": "send", "to": "ankit@gmail.com", "body": "Hi"}, "pc")], category="email", language="en", style="short_form", confirm=True),
        ex("yaar rohit ko mail bhej do meeting postponed ka", [step("email", {"action": "send", "to": "Rohit", "subject": "Meeting Postponed", "body": "The meeting has been postponed."}, "pc")], category="email", language="hinglish", style="filler", confirm=True),
        ex("आज के नए ईमेल पढ़कर बताओ", [step("email", {"action": "read", "filter": "today"}, "pc")], category="email", language="hi"),

        # reminders (Rule 1: default phone + Rule 5: separate date & HH:MM time)
        ex("remind me to pay electricity bill at 7 pm", [step("reminders", {"action": "create", "title": "Pay electricity bill", "time": "19:00"}, "phone")], category="reminders", language="en"),
        ex("yaad dilana kal subah 9 baje dawai leni hai", [step("reminders", {"action": "create", "title": "Take medicine", "date": "tomorrow", "time": "09:00"}, "phone")], category="reminders", language="hinglish"),
        ex("rmind me call ria at 5pm", [step("reminders", {"action": "create", "title": "Call Ria", "time": "17:00"}, "phone")], category="reminders", language="en", style="typo"),
        ex("mere sabhi reminders dikhao", [step("reminders", {"action": "list"}, "phone")], category="reminders", language="hinglish"),
        ex("मुझे शाम 6 बजे जिम जाने का रिमाइंडर लगा दो", [step("reminders", {"action": "create", "title": "Go to gym", "time": "18:00"}, "phone")], category="reminders", language="hi"),

        # alarms (Rule 1: default phone + Rule 5: separate date & HH:MM)
        ex("set an alarm for 6:30 am", [step("alarms", {"action": "set", "time": "06:30"}, "phone")], category="alarms", language="en"),
        ex("hey monday set all arm for 6 a m", [step("alarms", {"action": "set", "time": "06:00"}, "phone")], category="alarms", language="en", style="stt_error"),
        ex("alrm off kr 6:30 wala", [step("alarms", {"action": "cancel", "time": "06:30"}, "phone")], category="alarms", language="hinglish", style="short_form"),
        ex("सुबह साढ़े सात बजे का अलार्म लगाओ", [step("alarms", {"action": "set", "time": "07:30"}, "phone")], category="alarms", language="hi"),
        ex("saare alarms check kar yaar", [step("alarms", {"action": "list"}, "phone")], category="alarms", language="hinglish", style="filler"),

        # calendar (Rule 5: uniform separate date and time)
        ex("add dentist appointment tomorrow at 4 pm to calendar", [step("calendar", {"action": "add", "title": "Dentist appointment", "date": "tomorrow", "time": "16:00"}, "pc")], category="calendar", language="en"),
        ex("schedule sprint review friday 11am", [step("calendar", {"action": "add", "title": "Sprint review", "date": "friday", "time": "11:00"}, "pc")], category="calendar", language="en"),
        ex("calndr m add kr hackathon 20 dec", [step("calendar", {"action": "add", "title": "Hackathon", "date": "2026-12-20"}, "pc")], category="calendar", language="hinglish", style="short_form"),
        ex("kal ka schedule batao", [step("calendar", {"action": "list", "date": "tomorrow"}, "pc")], category="calendar", language="hinglish"),
        ex("आज के कैलेंडर इवेंट्स दिखाओ", [step("calendar", {"action": "list", "date": "today"}, "pc")], category="calendar", language="hi"),

        # notes
        ex("make a note called grocery list with milk, eggs and bread", [step("notes", {"action": "create", "title": "Grocery list", "content": "milk, eggs, bread"}, "pc")], category="notes", language="en"),
        ex("mre notes dikha do", [step("notes", {"action": "read", "title": "all"}, "pc")], category="notes", language="hinglish", style="typo"),
        ex("delete the scratchpad note", [step("notes", {"action": "delete", "title": "scratchpad"}, "pc")], category="notes", language="en", confirm=True),
        ex("ek note likho wifi password office2026 hai", [step("notes", {"action": "create", "title": "WiFi Password", "content": "office2026"}, "pc")], category="notes", language="hinglish"),
        ex("नोट बनाओ कि कल बिजली का बिल जमा करना है", [step("notes", {"action": "create", "title": "बिजली का बिल", "content": "कल बिजली का बिल जमा करना है"}, "pc")], category="notes", language="hi"),

        # music
        ex("play lo-fi beats on spotify", [step("music", {"action": "play", "query": "lo-fi beats", "app": "spotify"}, "pc")], category="music", language="en"),
        ex("nxt song bja phone pe", [step("music", {"action": "next"}, "phone")], category="music", language="hinglish", style="short_form"),
        ex("umm pause the music", [step("music", {"action": "pause"}, "pc")], category="music", language="en", style="filler"),
        ex("arijit singh ke gaane chalao yaar", [step("music", {"action": "play", "query": "Arijit Singh"}, "pc")], category="music", language="hinglish", style="filler"),
        ex("म्यूजिक बंद कर दो", [step("music", {"action": "stop"}, "pc")], category="music", language="hi"),

        # volume
        ex("set volume to 50 percent", [step("volume", {"action": "set", "level": 50}, "pc")], category="volume", language="en"),
        ex("volum full kr de", [step("volume", {"action": "set", "level": 100}, "pc")], category="volume", language="hinglish", style="typo"),
        ex("turn phone volume up", [step("volume", {"action": "up"}, "phone")], category="volume", language="en"),
        ex("mute audio", [step("volume", {"action": "mute"}, "pc")], category="volume", language="en"),
        ex("फोन को म्यूट कर दो", [step("volume", {"action": "mute"}, "phone")], category="volume", language="hi"),

        # brightness
        ex("set screen brightness to 70%", [step("brightness", {"action": "set", "level": 70}, "pc")], category="brightness", language="en"),
        ex("brihtness 40 kro", [step("brightness", {"action": "set", "level": 40}, "pc")], category="brightness", language="hinglish", style="typo"),
        ex("dim my phone screen", [step("brightness", {"action": "down"}, "phone")], category="brightness", language="en"),
        ex("फ़ोन की स्क्रीन की रोशनी कम करो", [step("brightness", {"action": "down"}, "phone")], category="brightness", language="hi"),

        # wifi
        ex("turn off why fi", [step("wifi", {"action": "off"}, "pc")], category="wifi", language="en", style="stt_error"),
        ex("why fi on karo", [step("wifi", {"action": "on"}, "pc")], category="wifi", language="hinglish", style="stt_error"),
        ex("enable wifi on phone", [step("wifi", {"action": "on"}, "phone")], category="wifi", language="en"),
        ex("वाईफाई चालू करो फोन पर", [step("wifi", {"action": "on"}, "phone")], category="wifi", language="hi"),

        # bluetooth
        ex("turn bluetooth on", [step("bluetooth", {"action": "on"}, "pc")], category="bluetooth", language="en"),
        ex("bt off on mobile", [step("bluetooth", {"action": "off"}, "phone")], category="bluetooth", language="en", style="short_form"),
        ex("blutoth on kr pc m", [step("bluetooth", {"action": "on"}, "pc")], category="bluetooth", language="hinglish", style="typo"),
        ex("फोन का ब्लूटूथ ऑन करो", [step("bluetooth", {"action": "on"}, "phone")], category="bluetooth", language="hi"),

        # screenshot
        ex("take a screenshot", [step("screenshot", {"action": "capture"}, "pc")], category="screenshot", language="en"),
        ex("ss le lo laptop ka", [step("screenshot", {"action": "capture"}, "pc")], category="screenshot", language="hinglish", style="short_form"),
        ex("screenshot low", [step("screenshot", {"action": "capture"}, "pc")], category="screenshot", language="en", style="stt_error"),
        ex("capture phone screen right now", [step("screenshot", {"action": "capture"}, "phone")], category="screenshot", language="en"),

        # camera
        ex("umm take a photo with camera", [step("camera", {"action": "photo"}, "phone")], category="camera", language="en", style="filler"),
        ex("open laptop webcam", [step("camera", {"action": "open"}, "pc")], category="camera", language="en"),
        ex("cam open kr phone ka", [step("camera", {"action": "open"}, "phone")], category="camera", language="hinglish", style="short_form"),
        ex("फोन के कैमरे से फोटो क्लिक करो", [step("camera", {"action": "photo"}, "phone")], category="camera", language="hi"),

        # maps
        ex("navigate to indira gandhi airport", [step("maps", {"action": "navigate", "destination": "Indira Gandhi Airport"}, "phone")], category="maps", language="en"),
        ex("uh nviagte to cyber hub", [step("maps", {"action": "navigate", "destination": "Cyber Hub"}, "phone")], category="maps", language="en", style="typo"),
        ex("maps pe noida sector 62 ka rasta dikhao", [step("maps", {"action": "navigate", "destination": "Noida Sector 62"}, "phone")], category="maps", language="hinglish"),
        ex("गूगल मैप्स पर रेलवे स्टेशन का रास्ता दिखाओ", [step("maps", {"action": "navigate", "destination": "Railway Station"}, "phone")], category="maps", language="hi"),

        # system_info
        ex("how much battery is left", [step("system_info", {"metric": "battery"}, "pc")], category="system_info", language="en"),
        ex("batry chk pc", [step("system_info", {"metric": "battery"}, "pc")], category="system_info", language="en", style="short_form"),
        ex("phone mein kitni battery bachi hai", [step("system_info", {"metric": "battery"}, "phone")], category="system_info", language="hinglish"),
        ex("uh what is my cpu and ram usage", [step("system_info", {"metric": "overview"}, "pc")], category="system_info", language="en", style="filler"),

        # shutdown_restart
        ex("hey monday uh shut down my laptop", [step("shutdown_restart", {"action": "shutdown"}, "pc")], category="shutdown_restart", language="en", style="filler", confirm=True),
        ex("pc shutdown kar de yaar", [step("shutdown_restart", {"action": "shutdown"}, "pc")], category="shutdown_restart", language="hinglish", style="filler", confirm=True),
        ex("phone reboot karo", [step("shutdown_restart", {"action": "restart"}, "phone")], category="shutdown_restart", language="hinglish", confirm=True),
        ex("lock my computer screen", [step("shutdown_restart", {"action": "lock"}, "pc")], category="shutdown_restart", language="en"),
        ex("कंप्यूटर को रीस्टार्ट कर दो", [step("shutdown_restart", {"action": "restart"}, "pc")], category="shutdown_restart", language="hi", confirm=True),

        # transfer_file standalone
        ex("send final_report.pdf from my pc to phone", [step("transfer_file", {"action": "transfer", "file": "final_report.pdf", "from": "pc", "to": "phone"}, "pc")], category="files", language="en"),
        ex("phone se photo_12.jpg laptop pe transfer kr", [step("transfer_file", {"action": "transfer", "file": "photo_12.jpg", "from": "phone", "to": "pc"}, "phone")], category="files", language="hinglish", style="short_form"),

        # chat
        ex("hey monday how is it going", [step("chat", {"intent": "greeting", "topic": "status"}, "pc")], category="chat", language="en"),
        ex("umm i had a really exhausting day today", [step("chat", {"intent": "empathy_support", "topic": "tiredness"}, "pc")], category="chat", language="en", style="filler"),
        ex("bhai kya scene hai aaj", [step("chat", {"intent": "casual_checkin", "topic": "greeting"}, "pc")], category="chat", language="hinglish"),
        ex("shukriya monday tu mast kaam karta hai", [step("chat", {"intent": "gratitude_reply", "topic": "thanks"}, "pc")], category="chat", language="hinglish"),
        ex("नमस्ते मंडे कैसे हो", [step("chat", {"intent": "greeting", "topic": "status"}, "pc")], category="chat", language="hi"),

        # Extra messy single-step examples to comfortably hit ~40% messy ratio overall
        ex("plz opne vscd", [step("apps", {"action": "open", "app": "vscode"}, "pc")], category="apps", language="en", style="typo"),
        ex("yrr vol down kr laptop ki", [step("volume", {"action": "down"}, "pc")], category="volume", language="hinglish", style="short_form"),
        ex("hey monday chk unred emals", [step("email", {"action": "read", "filter": "unread"}, "pc")], category="email", language="en", style="typo"),
        ex("uh calndr add friday 3 pm demo call", [step("calendar", {"action": "add", "title": "Demo call", "date": "friday", "time": "15:00"}, "pc")], category="calendar", language="en", style="filler"),
        ex("rmind me kal 10 baje electricity bill", [step("reminders", {"action": "create", "title": "Electricity bill", "date": "tomorrow", "time": "10:00"}, "phone")], category="reminders", language="hinglish", style="typo"),
        ex("alrm lga 5 45 am ka", [step("alarms", {"action": "set", "time": "05:45"}, "phone")], category="alarms", language="hinglish", style="short_form"),
        ex("chk fone storag", [step("system_info", {"metric": "storage"}, "phone")], category="system_info", language="en", style="typo"),
        ex("maps pe near by atm search kr", [step("maps", {"action": "search", "query": "ATM nearby"}, "phone")], category="maps", language="hinglish", style="short_form"),
        ex("ply some jazz on sptfy", [step("music", {"action": "play", "query": "jazz", "app": "spotify"}, "pc")], category="music", language="en", style="typo"),
        ex("ss of phone scren", [step("screenshot", {"action": "capture"}, "phone")], category="screenshot", language="en", style="typo"),
        ex("why fi bnd kr phone ka", [step("wifi", {"action": "off"}, "phone")], category="wifi", language="hinglish", style="stt_error"),
        ex("blutooth disconect kr pc se", [step("bluetooth", {"action": "disconnect"}, "pc")], category="bluetooth", language="hinglish", style="typo"),
        ex("umm take selfi phone se", [step("camera", {"action": "photo", "lens": "front"}, "phone")], category="camera", language="hinglish", style="filler"),
        ex("nots open kr workout wala", [step("notes", {"action": "read", "title": "workout"}, "pc")], category="notes", language="hinglish", style="typo"),
        ex("googl rtx 4050 tdp watts", [step("web_search", {"query": "rtx 4050 tdp watts"}, "pc")], category="web_search", language="en", style="typo"),
        ex("msg on whtsapp rohan hey bro", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Rohan", "text": "Hey bro"}, "phone")], category="messages", language="hinglish", style="typo", confirm=True),
        ex("cal ankit phone pe", [step("calls", {"action": "call", "contact": "Ankit", "app": "phone"}, "phone")], category="calls", language="hinglish", style="typo"),
        ex("del temp_notes.txt pc se yaar", [step("files", {"action": "delete", "path": "temp_notes.txt"}, "pc")], category="files", language="hinglish", style="short_form", confirm=True),
        ex("shutdwn laptop now", [step("shutdown_restart", {"action": "shutdown"}, "pc")], category="shutdown_restart", language="en", style="typo", confirm=True),
        ex("yaar bore ho raha hoon koi joke suna", [step("chat", {"intent": "humor", "topic": "joke"}, "pc")], category="chat", language="hinglish", style="filler"),
        ex("sarch weather tmrrw delhi", [step("web_search", {"query": "weather tomorrow delhi"}, "pc")], category="web_search", language="en", style="typo"),
        ex("brghtnes max kr de laptop", [step("brightness", {"action": "set", "level": 100}, "pc")], category="brightness", language="hinglish", style="typo"),
        ex("whtsap pe maa ko bhej aa raha hoon", [step("messages", {"action": "send", "app": "whatsapp", "recipient": "Maa", "text": "Aa raha hoon"}, "phone")], category="messages", language="hinglish", style="typo", confirm=True),
        ex("fnd tax 2025 pdf in docs", [step("files", {"action": "find", "query": "tax 2025 pdf", "location": "documents"}, "pc")], category="files", language="en", style="short_form"),
        ex("umm explain docker simply", [step("chat", {"intent": "explain", "topic": "docker"}, "pc")], category="chat", language="en", style="filler"),
        ex("calndr check kr aaj ka", [step("calendar", {"action": "list", "date": "today"}, "pc")], category="calendar", language="hinglish", style="short_form"),
        ex("not create kr buy charger", [step("notes", {"action": "create", "title": "Buy charger", "content": "buy charger"}, "pc")], category="notes", language="hinglish", style="typo"),
        ex("pc vol 80 kr de", [step("volume", {"action": "set", "level": 80}, "pc")], category="volume", language="hinglish", style="short_form"),
        ex("phone cam vid start kr", [step("camera", {"action": "video"}, "phone")], category="camera", language="hinglish", style="short_form"),
    ]

    # Place ex_0125 verbatim at index 124 (1-based ID ex_0125) and fill exact 200!
    ex_0125_row = ex(
        "send email to professor@uni.edu with subject Assignment 4 attached",
        [],
        category="unclear_ask",
        language="en",
        ask="Which file should I attach to the Assignment 4 email, and what message body would you like?",
    )

    pool_after_44 = extra_complex + cancel_impossible + singles
    # Make sure index 124 (0-based, i.e., row 125 -> ex_0125) is ex_0125_row!
    prefix_needed = 124 - len(core_slots_1_to_44)  # 124 - 44 = 80
    assert len(pool_after_44) >= 199 - len(core_slots_1_to_44), f"Pool too small: {len(pool_after_44)}"

    before_125 = pool_after_44[:prefix_needed]
    after_125 = pool_after_44[prefix_needed : 199 - len(core_slots_1_to_44)]
    assembled = core_slots_1_to_44 + before_125 + [ex_0125_row] + after_125
    assert len(assembled) == 200, f"Expected exact 200, got {len(assembled)}"
    return assembled


def main() -> None:
    raw = build_200_examples()
    clean, summary = validate_and_dedup_dataset(raw)
    out_dir = Path(__file__).resolve().parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "preview_200.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for idx, row in enumerate(clean, start=1):
            rec = {"id": f"ex_{idx:04d}", **row}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print("PREVIEW_200_PATH", str(out_path))
    print("PREVIEW_200_SUMMARY", json.dumps(summary, ensure_ascii=False, indent=2))
    assert summary["total_clean"] == 200, f"Expected 200 clean examples, got {summary['total_clean']}"
    assert summary["invalid_removed"] == 0, f"Invalid rows: {summary['errors_sample']}"
    assert summary["duplicates_removed"] == 0, f"Duplicate rows: {summary['duplicates_removed']}"
    assert not summary["missing_tools"], f"Missing tools: {summary['missing_tools']}"


if __name__ == "__main__":
    main()

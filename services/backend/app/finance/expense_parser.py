from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso


_OTP_ONLY_RE = re.compile(
    r"\b(otp|one[- ]time password|verification code|do not share|login code|cvv)\b",
    re.IGNORECASE,
)
_DEBIT_WORDS_RE = re.compile(
    r"\b(debited|spent|paid|sent|charged|purchase|purchased|withdrawn|dr|upi|txn|transaction|order total|payment of)\b",
    re.IGNORECASE,
)
_CREDIT_WORDS_RE = re.compile(
    r"\b(credited|refund|refunded|cashback|received|cr|salary|deposited)\b",
    re.IGNORECASE,
)
_AMOUNT_RE = re.compile(
    r"(?:(rs\.?|inr|₹|\$|usd|eur|€)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?))|"
    r"(?:([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(rs\.?|inr|rupees|usd|dollars))",
    re.IGNORECASE,
)
_ACCOUNT_RE = re.compile(r"(?:a/c|acct|account|card(?:\s+ending)?)\s*(?:no\.?|xx+|x\*+)?\s*([a-z0-9]{2,4}\d{2,4}|\d{4})", re.IGNORECASE)

_MERCHANT_HINTS = [
    (re.compile(r"\b(?:to|at|for|via|from)\s+(?:vpa\s+)?([a-z0-9._-]+@[a-z]+|[A-Za-z0-9][A-Za-z0-9\s&.\-]{1,28})", re.IGNORECASE), 1),
]

_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Food & Dining", ("swiggy", "zomato", "zepto", "blinkit", "instamart", "dominos", "pizza", "mcdonalds", "starbucks", "cafe", "restaurant", "haldiram", "food", "coffee", "chai")),
    ("Transport", ("uber", "ola", "rapido", "metro", "irctc", "petrol", "fuel", "shell", "hpcl", "bpcl", "indigo", "flight", "cab", "parking")),
    ("Shopping", ("amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "croma", "reliance", "dmart", "store", "mall")),
    ("Subscriptions", ("netflix", "spotify", "youtube", "apple", "icloud", "google one", "prime", "chatgpt", "openai", "claude", "subscription")),
    ("Bills & Utilities", ("jio", "airtel", "vi ", "vodafone", "electricity", "bescom", "tata power", "water", "gas", "broadband", "act ", "wifi", "recharge", "bill")),
    ("Health", ("apollo", "pharmeasy", "1mg", "medplus", "pharmacy", "hospital", "clinic", "doctor")),
]


def infer_expense_category(merchant: str, text: str = "") -> str:
    combined = f"{merchant} {text}".lower()
    for cat, kws in _CATEGORY_RULES:
        if any(k in combined for k in kws):
            return cat
    return "Other"


def _normalize_currency(sym: str) -> str:
    s = (sym or "").strip().lower()
    if s in ("$", "usd", "dollars"):
        return "USD"
    if s in ("€", "eur"):
        return "EUR"
    return "INR"


def parse_expense_message(text: str, *, sender: str = "") -> dict[str, Any] | None:
    """
    Parse transactional SMS/notification/email messages into structured expense data.
    Returns None for OTPs or non-transactional messages so chat never pollutes expenses.
    """
    raw = (text or "").strip()
    if not raw or len(raw) < 6:
        return None
    if _OTP_ONLY_RE.search(raw) and not re.search(r"\b(debited|spent|paid|credited|refund)\b", raw, re.IGNORECASE):
        return None

    has_debit = bool(_DEBIT_WORDS_RE.search(raw))
    has_credit = bool(_CREDIT_WORDS_RE.search(raw))
    if not (has_debit or has_credit):
        return None

    amt_m = _AMOUNT_RE.search(raw)
    if not amt_m:
        return None

    if amt_m.group(2):
        curr_sym = amt_m.group(1) or "INR"
        amt_str = amt_m.group(2)
    else:
        amt_str = amt_m.group(3)
        curr_sym = amt_m.group(4) or "INR"

    try:
        amount = round(float(amt_str.replace(",", "")), 2)
    except Exception:
        return None
    if amount <= 0 or amount > 10_000_000:
        return None

    tx_type = "credit" if (has_credit and not has_debit) else "debit"

    merchant = ""
    # Look specifically for known brand keywords first
    low = raw.lower()
    known_brands = (
        "Swiggy", "Zomato", "Amazon Pay", "Amazon", "Flipkart", "Uber", "Ola", "Rapido",
        "Blinkit", "Zepto", "Netflix", "Spotify", "Myntra", "Airtel", "Jio", "Haldiram",
        "Starbucks", "IRCTC", "Google One", "Apple", "Apollo",
    )
    for kb in known_brands:
        if kb.lower() in low:
            merchant = kb
            break

    if not merchant:
        # Try explicit merchant preposition after transaction verbs
        tail = raw
        m_pre = re.search(r"\b(?:to|at|merchant|on)\s+(?:vpa\s+)?([A-Za-z0-9][A-Za-z0-9\s@._\-]{1,32})", tail, re.IGNORECASE)
        if m_pre:
            cand = m_pre.group(1).strip()
            cand = re.split(r"\b(?:on|via|using|ref|utr|avl|bal|available|not you)\b", cand, maxsplit=1, flags=re.IGNORECASE)[0].strip(" .,-:")
            if "@" in cand:
                cand = cand.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
            if cand and not re.match(r"^(?:a/c|account|card|your|my|\d+)$", cand, re.IGNORECASE):
                merchant = cand[:36]

    if not merchant:
        merchant = sender.strip()[:36] or "Merchant"

    acct_m = _ACCOUNT_RE.search(raw)
    account_hint = acct_m.group(1).upper() if acct_m else ""
    category = infer_expense_category(merchant, raw)

    return {
        "amount": amount,
        "currency": _normalize_currency(curr_sym),
        "tx_type": tx_type,
        "merchant": merchant,
        "category": category,
        "account_hint": account_hint,
        "raw_message": raw[:500],
    }


class ExpenseManager:
    """Manages financial transactions extracted from notifications, Gmail receipts, voice, and UI."""

    def __init__(self, *, db: Database, event_bus: EventBus) -> None:
        self.db = db
        self.event_bus = event_bus

    async def record_expense(
        self,
        *,
        amount: float,
        merchant: str,
        currency: str = "INR",
        tx_type: str = "debit",
        category: str = "",
        account_hint: str = "",
        note: str = "",
        source: str = "manual",
        raw_message: str = "",
        spent_at: str = "",
    ) -> tuple[dict[str, Any], bool]:
        now = utc_now_iso()
        spent_ts = spent_at.strip() or now
        clean_merchant = (merchant or "Expense").strip()[:60]
        cat = category.strip() or infer_expense_category(clean_merchant, f"{note} {raw_message}")
        dedup_src = f"{round(float(amount), 2)}|{currency.upper()}|{tx_type}|{clean_merchant.lower()}|{account_hint.lower()}|{spent_ts[:10]}"
        dedup_hash = hashlib.sha256(dedup_src.encode("utf-8")).hexdigest()[:24]

        if raw_message:
            existing = self.db.fetch_one("SELECT * FROM expenses WHERE dedup_hash = ? LIMIT 1", (dedup_hash,))
            if existing:
                return existing, False

        eid = str(uuid.uuid4())
        self.db.execute(
            """
            INSERT INTO expenses (id, amount, currency, tx_type, merchant, category, account_hint, note, source, raw_message, dedup_hash, spent_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                eid,
                round(float(amount), 2),
                currency.upper(),
                tx_type,
                clean_merchant,
                cat,
                account_hint,
                note.strip(),
                source,
                raw_message[:500],
                dedup_hash,
                spent_ts,
                now,
            ),
        )
        row = self.db.fetch_one("SELECT * FROM expenses WHERE id = ?", (eid,)) or {}
        await self.event_bus.emit("expense_recorded", {"expense": row, "summary": self.summary()})
        return row, True

    async def ingest_message_text(self, text: str, *, sender: str = "", source: str = "message") -> dict[str, Any] | None:
        parsed = parse_expense_message(text, sender=sender)
        if not parsed:
            return None
        row, created = await self.record_expense(
            amount=parsed["amount"],
            currency=parsed["currency"],
            tx_type=parsed["tx_type"],
            merchant=parsed["merchant"],
            category=parsed["category"],
            account_hint=parsed["account_hint"],
            note=f"Auto-parsed from {sender or source}",
            source=source,
            raw_message=parsed["raw_message"],
        )
        return {"expense": row, "created": created}

    async def scan_gmail_receipts(self, google_account: Any | None = None) -> dict[str, Any]:
        """Scan recent Gmail transaction receipts using connected Google Gmail OAuth or gmail CLI."""
        if google_account is not None:
            token = await google_account.get_valid_access_token("gmail")
            if token:
                import httpx
                try:
                    async with httpx.AsyncClient(timeout=12.0) as client:
                        resp = await client.get(
                            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                            headers={"Authorization": f"Bearer {token}"},
                            params={"q": "debited OR spent OR receipt OR order OR upi", "maxResults": 12},
                        )
                        if resp.status_code == 200:
                            msgs = (resp.json() or {}).get("messages") or []
                            imported = 0
                            scanned = 0
                            for item in msgs:
                                mid = item.get("id")
                                if not mid:
                                    continue
                                mr = await client.get(
                                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}",
                                    headers={"Authorization": f"Bearer {token}"},
                                    params={"format": "metadata", "metadataHeaders": ["Subject", "From"]},
                                )
                                if mr.status_code == 200:
                                    scanned += 1
                                    mdata = mr.json() or {}
                                    hdrs = {h.get("name", ""): h.get("value", "") for h in ((mdata.get("payload") or {}).get("headers") or [])}
                                    snippet = f"{hdrs.get('Subject', '')} {mdata.get('snippet', '')}".strip()
                                    res = await self.ingest_message_text(snippet, sender=str(hdrs.get("From") or "Gmail"), source="gmail")
                                    if res and res.get("created"):
                                        imported += 1
                            return {"ok": True, "scanned": scanned, "imported": imported}
                except Exception as exc:
                    return {"ok": False, "imported": 0, "reason": str(exc)}
        try:
            proc = subprocess.run(
                ["gmail", "search", "debited OR spent OR receipt OR order OR upi", "--max", "12", "--json"],
                capture_output=True,
                text=True,
                timeout=12.0,
            )
            if proc.returncode != 0:
                return {
                    "ok": False,
                    "imported": 0,
                    "reason": (proc.stderr or proc.stdout or "Gmail CLI not authenticated or unavailable").strip()[:240],
                }
            data = json.loads(proc.stdout or "{}")
            messages = data.get("messages") or data.get("threads") or (data if isinstance(data, list) else [])
            imported = 0
            scanned = 0
            for m in messages:
                scanned += 1
                snippet = f"{m.get('subject', '')} {m.get('snippet', '')} {m.get('body', '')}".strip()
                res = await self.ingest_message_text(snippet, sender=str(m.get("from", "Gmail")), source="gmail")
                if res and res.get("created"):
                    imported += 1
            return {"ok": True, "scanned": scanned, "imported": imported}
        except FileNotFoundError:
            return {"ok": False, "imported": 0, "reason": "Gmail plugin CLI ('gmail') not found on PATH."}
        except Exception as exc:
            return {"ok": False, "imported": 0, "reason": str(exc)}

    def list_expenses(self, *, limit: int = 100, category: str | None = None) -> list[dict[str, Any]]:
        if category:
            return self.db.fetch_all(
                "SELECT * FROM expenses WHERE LOWER(category) = ? ORDER BY spent_at DESC, created_at DESC LIMIT ?",
                (category.strip().lower(), limit),
            )
        return self.db.fetch_all(
            "SELECT * FROM expenses ORDER BY spent_at DESC, created_at DESC LIMIT ?",
            (limit,),
        )

    def delete_expense(self, eid: str) -> bool:
        self.db.execute("DELETE FROM expenses WHERE id = ?", (eid,))
        return True

    def summary(self) -> dict[str, Any]:
        rows = self.db.fetch_all("SELECT * FROM expenses ORDER BY spent_at DESC LIMIT 500")
        now_local = datetime.now()
        today_prefix = now_local.strftime("%Y-%m-%d")
        month_prefix = now_local.strftime("%Y-%m")

        today_spend = 0.0
        month_spend = 0.0
        month_credit = 0.0
        by_cat: dict[str, float] = {}
        msg_parsed_count = 0

        for r in rows:
            amt = float(r.get("amount") or 0.0)
            tx_type = str(r.get("tx_type") or "debit")
            spent_at = str(r.get("spent_at") or "")
            if r.get("source") in ("message", "notification", "sms", "gmail"):
                msg_parsed_count += 1
            if spent_at.startswith(month_prefix):
                if tx_type == "debit":
                    month_spend += amt
                    cat = str(r.get("category") or "Other")
                    by_cat[cat] = round(by_cat.get(cat, 0.0) + amt, 2)
                else:
                    month_credit += amt
            if spent_at.startswith(today_prefix) and tx_type == "debit":
                today_spend += amt

        categories = sorted(
            [{"category": k, "amount": round(v, 2)} for k, v in by_cat.items()],
            key=lambda x: x["amount"],
            reverse=True,
        )
        return {
            "today_spend": round(today_spend, 2),
            "month_spend": round(month_spend, 2),
            "month_credit": round(month_credit, 2),
            "total_transactions": len(rows),
            "message_parsed_count": msg_parsed_count,
            "categories": categories,
            "currency": rows[0]["currency"] if rows else "INR",
        }

"""
NavyBank AI Engine — Hybrid Local Intelligence + Optional LLM (Gemini / OpenAI).

Works 100% offline with zero API keys using statistical anomaly detection,
keyword-based smart categorization, financial health scoring, and an
intent-aware banking assistant. When GEMINI_API_KEY or OPENAI_API_KEY is
configured in the environment, chat responses seamlessly upgrade to the LLM
with live, anonymized account context and automatic fallback to local AI.
"""

from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import timedelta
from django.conf import settings
from django.db.models import Count, Sum
from django.utils import timezone

from .models import Transaction, User, money

# ---------------------------------------------------------------------------
# Engine Detection
# ---------------------------------------------------------------------------

def get_ai_status() -> dict:
    provider = getattr(settings, "AI_PROVIDER", "auto")
    gemini_key = getattr(settings, "GEMINI_API_KEY", "")
    openai_key = getattr(settings, "OPENAI_API_KEY", "")

    if provider == "local":
        return {"provider": "local", "label": "Smart Local AI", "llm_enabled": False}
    if provider == "gemini" and gemini_key:
        return {"provider": "gemini", "label": "Gemini AI", "llm_enabled": True}
    if provider == "openai" and openai_key:
        return {"provider": "openai", "label": "OpenAI", "llm_enabled": True}
    if provider == "auto":
        if gemini_key:
            return {"provider": "gemini", "label": "Gemini AI", "llm_enabled": True}
        if openai_key:
            return {"provider": "openai", "label": "OpenAI", "llm_enabled": True}
    return {"provider": "local", "label": "Smart Local AI", "llm_enabled": False}


# ---------------------------------------------------------------------------
# Smart Transaction Categorization
# ---------------------------------------------------------------------------

CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Groceries & Food", ("food", "grocery", "groceries", "swiggy", "zomato", "dinner", "lunch", "breakfast", "coffee", "restaurant", "milk", "supermarket", "cafe", "tea", "snack")),
    ("Bills & Utilities", ("rent", "bill", "electricity", "water", "gas", "wifi", "internet", "broadband", "recharge", "mobile", "phone", "emi", "insurance", "utility", "tax", "maintenance")),
    ("Travel & Transport", ("uber", "ola", "cab", "taxi", "flight", "train", "metro", "bus", "fuel", "petrol", "diesel", "travel", "trip", "hotel", "ticket", "parking")),
    ("Shopping", ("amazon", "flipkart", "shop", "shopping", "mall", "clothes", "shoes", "gift", "electronics", "gadget", "order", "purchase", "store")),
    ("Healthcare", ("hospital", "doctor", "medicine", "pharmacy", "medical", "clinic", "health", "checkup", "lab", "test", "apollo")),
    ("Education", ("school", "college", "tuition", "course", "book", "books", "exam", "fee", "fees", "university", "udemy", "coaching", "class")),
    ("Salary & Income", ("salary", "payroll", "bonus", "stipend", "freelance", "dividend", "interest", "refund", "cashback", "income")),
    ("Entertainment", ("movie", "cinema", "netflix", "spotify", "prime", "game", "gaming", "concert", "party", "subscription", "fun")),
    ("Savings & Investment", ("sip", "mutual fund", "stock", "fd", "rd", "invest", "investment", "gold", "ppf", "saving", "savings")),
    ("Family & Friends", ("mom", "dad", "mother", "father", "brother", "sister", "friend", "family", "home", "parents", "allowance")),
]


def categorize_transaction(tx_type: str, description: str = "", note: str = "") -> str:
    """Assign a human-friendly spending/income category using note & description."""
    text = f"{note} {description}".lower()
    if "opening balance" in text:
        return "Opening Balance"
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", text):
                return category
    if tx_type == "Deposit":
        return "Cash Deposit"
    if tx_type == "Withdrawal":
        return "ATM Cash"
    if tx_type in ("Transfer in", "Transfer out", "Transfer"):
        return "Transfer"
    return "General"


# ---------------------------------------------------------------------------
# AI Anomaly & Fraud Risk Scoring
# ---------------------------------------------------------------------------

def score_transaction_risk(
    user: User,
    tx_type: str,
    paise: int,
    status: str = "Success",
    receiver_account: str = "",
) -> tuple[int, str]:
    """
    Compute a fraud/anomaly risk score (0–100) and concise explanation flags.
    Uses statistical baseline (mean + std dev), velocity checks, daily limit
    proximity, new-recipient checks, and failure patterns.
    """
    score = 0
    reasons: list[str] = []
    now = timezone.localtime()

    recent_cutoff = now - timedelta(minutes=5)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # 1. Velocity: rapid burst of transactions in last 5 minutes
    recent_count = Transaction.objects.filter(
        account=user, transaction_date__gte=recent_cutoff
    ).count()
    if recent_count >= 5:
        score += 35
        reasons.append(f"High velocity ({recent_count} txns in 5 min)")
    elif recent_count >= 3:
        score += 18
        reasons.append(f"Rapid activity ({recent_count} txns in 5 min)")

    # 2. Failed attempt risk
    if status == "Failed":
        score += 20
        recent_fails = Transaction.objects.filter(
            account=user, status="Failed", transaction_date__gte=today_start
        ).count()
        if recent_fails >= 2:
            score += 25
            reasons.append(f"Repeated failures today ({recent_fails + 1})")
        else:
            reasons.append("Failed transaction attempt")

    # 3. Historical statistical anomaly (z-score on successful outgoing/similar txns)
    hist_amounts = list(
        Transaction.objects.filter(
            account=user, status="Success", transaction_type=tx_type
        ).values_list("amount", flat=True)[:30]
    )
    if len(hist_amounts) >= 3:
        mean = sum(hist_amounts) / len(hist_amounts)
        variance = sum((x - mean) ** 2 for x in hist_amounts) / len(hist_amounts)
        std = math.sqrt(variance)
        if std > 0:
            z = (paise - mean) / std
            if z >= 3.0 and paise >= 500000:
                score += 30
                reasons.append("Amount far above usual pattern")
            elif z >= 2.0 and paise >= 300000:
                score += 15
                reasons.append("Unusually high amount vs history")
        elif paise > mean * 3 and paise >= 500000:
            score += 25
            reasons.append("Spike above steady average")

    # 4. High value relative to balance or daily limit
    is_outgoing = tx_type in ("Withdrawal", "Transfer out", "Transfer")
    if is_outgoing:
        if user.balance > 0 and paise >= int(user.balance * 0.85) and paise >= 500000:
            score += 22
            reasons.append("Drains >=85% of balance")

        if tx_type == "Withdrawal":
            used_today = (
                Transaction.objects.filter(
                    account=user,
                    transaction_type="Withdrawal",
                    status="Success",
                    transaction_date__gte=today_start,
                ).aggregate(s=Sum("amount"))["s"]
                or 0
            )
            limit = getattr(settings, "DAILY_LIMIT", 2000000)
            if used_today + paise >= int(limit * 0.85) and paise > 0:
                score += 18
                reasons.append("Near daily withdrawal limit")

    # 5. Large absolute amount check
    if paise >= 5000000:  # >= ₹50,000
        score += 20
        reasons.append("Very high value transaction")
    elif paise >= 1500000:  # >= ₹15,000
        score += 10
        reasons.append("High value transaction")

    # 6. First-time transfer to a new recipient
    if tx_type in ("Transfer out", "Transfer") and receiver_account:
        last4 = receiver_account[-4:]
        seen_before = Transaction.objects.filter(
            account=user,
            transaction_type="Transfer out",
            status="Success",
            description__contains=last4,
        ).exists()
        if not seen_before and paise >= 500000:
            score += 18
            reasons.append("Large transfer to new recipient")

    # 7. Unusual hour (1 AM – 5 AM local time)
    if 1 <= now.hour < 5 and paise >= 200000:
        score += 15
        reasons.append("Late-night activity (1–5 AM)")

    # 8. Account previously had failed PIN attempts
    if user.failed_attempts >= 2:
        score += 18
        reasons.append("Recent failed PIN attempts")

    score = min(100, max(0, score))
    flag_text = "; ".join(reasons[:3])
    return score, flag_text


# ---------------------------------------------------------------------------
# Financial Health & Spending Insights
# ---------------------------------------------------------------------------

def get_daily_limit_stats(user: User) -> dict:
    today_start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    used = (
        Transaction.objects.filter(
            account=user,
            transaction_type="Withdrawal",
            status="Success",
            transaction_date__gte=today_start,
        ).aggregate(s=Sum("amount"))["s"]
        or 0
    )
    limit = getattr(settings, "DAILY_LIMIT", 2000000)
    remaining = max(0, limit - used)
    pct = min(100, round((used / limit) * 100)) if limit else 0
    return {
        "used": used,
        "used_display": money(used),
        "limit": limit,
        "limit_display": money(limit),
        "remaining": remaining,
        "remaining_display": money(remaining),
        "percent": pct,
    }


def compute_user_insights(user: User) -> dict:
    """Compute comprehensive financial analytics and AI recommendations for a customer."""
    all_tx = list(Transaction.objects.filter(account=user))
    success_tx = [t for t in all_tx if t.status == "Success"]
    failed_tx = [t for t in all_tx if t.status != "Success"]

    total_in = sum(t.amount for t in success_tx if t.is_credit)
    total_out = sum(t.amount for t in success_tx if not t.is_credit)
    net_flow = total_in - total_out

    # Category breakdown for outgoing spend (and overall)
    spend_by_cat: dict[str, int] = defaultdict(int)
    inflow_by_cat: dict[str, int] = defaultdict(int)
    for t in success_tx:
        if t.is_credit:
            inflow_by_cat[t.category] += t.amount
        else:
            spend_by_cat[t.category] += t.amount

    categories = []
    for cat, amt in sorted(spend_by_cat.items(), key=lambda kv: kv[1], reverse=True):
        pct = round((amt / total_out) * 100, 1) if total_out else 0
        categories.append({
            "name": cat,
            "amount": amt,
            "display": money(amt),
            "percent": pct,
        })

    # Recent 7-day daily activity sparkline
    now = timezone.localtime()
    daily_series = []
    max_day_val = 1
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        day_in = sum(
            t.amount for t in success_tx
            if t.is_credit and timezone.localtime(t.transaction_date).date() == day
        )
        day_out = sum(
            t.amount for t in success_tx
            if not t.is_credit and timezone.localtime(t.transaction_date).date() == day
        )
        max_day_val = max(max_day_val, day_in, day_out)
        daily_series.append({
            "label": day.strftime("%a"),
            "date": day.strftime("%d %b"),
            "inflow": day_in,
            "outflow": day_out,
            "inflow_display": money(day_in),
            "outflow_display": money(day_out),
        })
    for row in daily_series:
        row["in_pct"] = round((row["inflow"] / max_day_val) * 100)
        row["out_pct"] = round((row["outflow"] / max_day_val) * 100)

    # Savings ratio & Financial Health Score (0–100)
    savings_rate = round(((total_in - total_out) / total_in) * 100, 1) if total_in > 0 else 0.0
    score = 60  # neutral baseline

    # Balance cushion
    if user.balance >= 5000000:
        score += 18
    elif user.balance >= 1500000:
        score += 12
    elif user.balance >= 500000:
        score += 6
    elif user.balance == 0:
        score -= 15

    # Cashflow discipline
    if total_in > 0:
        if savings_rate >= 40:
            score += 18
        elif savings_rate >= 20:
            score += 10
        elif savings_rate >= 0:
            score += 4
        else:
            score -= 14

    # Security / risk health
    high_risk_tx = [t for t in all_tx if t.risk_score >= 70]
    med_risk_tx = [t for t in all_tx if 35 <= t.risk_score < 70]
    score -= min(20, len(high_risk_tx) * 8 + len(med_risk_tx) * 3)
    score -= min(10, user.failed_attempts * 4)
    score -= min(10, len(failed_tx) * 2)

    health_score = max(0, min(100, score))
    if health_score >= 80:
        health_label, health_tone = "Excellent", "success"
    elif health_score >= 60:
        health_label, health_tone = "Good", "primary"
    elif health_score >= 40:
        health_label, health_tone = "Fair", "warning"
    else:
        health_label, health_tone = "Needs Attention", "danger"

    # Largest single outflow / inflow
    outflows = [t for t in success_tx if not t.is_credit]
    biggest_out = max(outflows, key=lambda t: t.amount) if outflows else None

    # Actionable AI tips
    tips: list[dict] = []
    daily = get_daily_limit_stats(user)
    if daily["percent"] >= 80:
        tips.append({
            "icon": "bi-exclamation-triangle",
            "tone": "warning",
            "title": "Daily withdrawal limit almost reached",
            "text": f"You have used {daily['used_display']} ({daily['percent']}%) of your {daily['limit_display']} daily limit. Remaining today: {daily['remaining_display']}.",
        })
    if high_risk_tx:
        tips.append({
            "icon": "bi-shield-exclamation",
            "tone": "danger",
            "title": f"{len(high_risk_tx)} high-risk alert(s) detected",
            "text": "Review flagged transactions on your statement. If you did not initiate them, change your PIN immediately.",
        })
    if total_in > 0 and savings_rate >= 30:
        tips.append({
            "icon": "bi-graph-up-arrow",
            "tone": "success",
            "title": "Strong net savings rate",
            "text": f"You are keeping {savings_rate}% of your total inflows. Consider setting aside a monthly emergency target.",
        })
    elif total_out > total_in and total_out > 0:
        tips.append({
            "icon": "bi-piggy-bank",
            "tone": "warning",
            "title": "Outflows exceed inflows",
            "text": f"Your outgoing transactions ({money(total_out)}) are higher than deposits/transfers in ({money(total_in)}). Adding a memo to each transaction helps track spending.",
        })
    if categories:
        top = categories[0]
        tips.append({
            "icon": "bi-pie-chart",
            "tone": "primary",
            "title": f"Top spending category: {top['name']}",
            "text": f"{top['name']} accounts for {top['percent']}% ({top['display']}) of your total outgoing activity.",
        })
    if not tips:
        tips.append({
            "icon": "bi-stars",
            "tone": "primary",
            "title": "Build your AI profile",
            "text": "Make deposits, withdrawals, or transfers with short notes (like 'rent' or 'groceries') so NavyBank AI can automatically categorize and analyze your habits.",
        })

    flow_total = total_in + total_out
    in_ratio = round((total_in / flow_total) * 100) if flow_total else 50
    out_ratio = 100 - in_ratio if flow_total else 50

    return {
        "health_score": health_score,
        "health_label": health_label,
        "health_tone": health_tone,
        "total_transactions": len(all_tx),
        "success_count": len(success_tx),
        "failed_count": len(failed_tx),
        "total_in": total_in,
        "total_in_display": money(total_in),
        "total_out": total_out,
        "total_out_display": money(total_out),
        "net_flow": net_flow,
        "net_flow_display": money(net_flow),
        "savings_rate": savings_rate,
        "in_ratio": in_ratio,
        "out_ratio": out_ratio,
        "categories": categories,
        "daily_series": daily_series,
        "daily_limit": daily,
        "biggest_out": (
            {"amount": biggest_out.amount_display, "type": biggest_out.transaction_type, "category": biggest_out.category}
            if biggest_out else None
        ),
        "risk_summary": {
            "high": len(high_risk_tx),
            "medium": len(med_risk_tx),
            "flagged_rows": [
                {
                    "id": t.id,
                    "ref": t.reference_number,
                    "type": t.transaction_type,
                    "amount": t.amount_display,
                    "score": t.risk_score,
                    "level": t.risk_level,
                    "flag": t.risk_flag,
                }
                for t in all_tx if t.risk_score >= 35
            ][:5],
        },
        "tips": tips,
    }


# ---------------------------------------------------------------------------
# Admin AI Executive Brief
# ---------------------------------------------------------------------------

def compute_admin_brief() -> dict:
    customers = User.objects.filter(is_staff=False)
    total_customers = customers.count()
    active_count = customers.filter(account_status="active").count()
    locked_count = customers.filter(account_status="locked").count()
    blocked_count = customers.filter(account_status="blocked").count()
    total_liquidity = customers.aggregate(s=Sum("balance"))["s"] or 0

    all_tx = Transaction.objects.all()
    total_tx = all_tx.count()
    failed_tx = all_tx.filter(status="Failed").count()
    flagged_qs = all_tx.filter(risk_score__gte=35).select_related("account")
    high_risk_count = all_tx.filter(risk_score__gte=70).count()
    flagged_count = flagged_qs.count()

    top_categories = list(
        all_tx.filter(status="Success")
        .values("category")
        .annotate(total=Sum("amount"), cnt=Count("id"))
        .order_by("-total")[:4]
    )
    for c in top_categories:
        c["total_display"] = money(c["total"] or 0)

    failure_rate = round((failed_tx / total_tx) * 100, 1) if total_tx else 0.0

    # Generate concise executive summary lines
    highlights: list[str] = [
        f"Total customer liquidity stands at {money(total_liquidity)} across {total_customers} account(s) ({active_count} active)."
    ]
    if high_risk_count:
        highlights.append(
            f"Attention: {high_risk_count} high-risk transaction(s) flagged by AI anomaly detection. Review the Fraud Monitor below."
        )
    elif flagged_count:
        highlights.append(
            f"{flagged_count} medium-risk transaction(s) are flagged for review, with no critical alerts."
        )
    else:
        highlights.append("No suspicious transaction anomalies detected right now.")

    if locked_count:
        highlights.append(
            f"{locked_count} account(s) are currently locked due to repeated failed PIN attempts and may need admin unblock."
        )
    if blocked_count:
        highlights.append(f"{blocked_count} account(s) are administratively blocked.")
    if failure_rate >= 25 and total_tx >= 4:
        highlights.append(
            f"Transaction failure rate is elevated at {failure_rate}% ({failed_tx}/{total_tx} attempts)."
        )

    risk_status = "Critical" if high_risk_count else ("Watch" if flagged_count or locked_count else "Healthy")
    risk_tone = "danger" if high_risk_count else ("warning" if flagged_count or locked_count else "success")

    return {
        "total_customers": total_customers,
        "active_count": active_count,
        "locked_count": locked_count,
        "blocked_count": blocked_count,
        "total_liquidity": total_liquidity,
        "total_liquidity_display": money(total_liquidity),
        "total_tx": total_tx,
        "failed_tx": failed_tx,
        "failure_rate": failure_rate,
        "flagged_count": flagged_count,
        "high_risk_count": high_risk_count,
        "flagged_rows": list(flagged_qs[:8]),
        "top_categories": top_categories,
        "highlights": highlights,
        "risk_status": risk_status,
        "risk_tone": risk_tone,
    }


# ---------------------------------------------------------------------------
# Natural Language Action Parser & Banking Assistant
# ---------------------------------------------------------------------------

def _extract_amount(text: str) -> str | None:
    m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", text, re.I)
    if not m:
        return None
    return m.group(1).replace(",", "")


def detect_actions(prompt: str) -> list[dict]:
    """Safely parse banking navigation/prefill actions — NEVER executes money movement."""
    low = prompt.lower().strip()
    actions: list[dict] = []

    # Transfer: "transfer 500 to 1000000002"
    m_transfer = re.search(
        r"(?:transfer|send|pay)\s+(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d{1,2})?)\s+(?:to|account)\s+(\d{10})",
        low,
    )
    if m_transfer:
        amt, acc = m_transfer.group(1), m_transfer.group(2)
        actions.append({
            "label": f"Open Transfer (₹{amt} → ••••{acc[-4:]})",
            "url": f"/transfer/?amount={amt}&receiver={acc}",
            "icon": "bi-arrow-left-right",
        })
        return actions

    if re.search(r"\b(withdraw|take out|cash out|pull cash)\b", low):
        amt = _extract_amount(low)
        url = f"/withdraw/?amount={amt}" if amt else "/withdraw/"
        label = f"Go to Withdraw ₹{amt}" if amt else "Open Withdraw"
        actions.append({"label": label, "url": url, "icon": "bi-cash-stack"})
    elif re.search(r"\b(deposit|add money|put in|top up)\b", low):
        amt = _extract_amount(low)
        url = f"/deposit/?amount={amt}" if amt else "/deposit/"
        label = f"Go to Deposit ₹{amt}" if amt else "Open Deposit"
        actions.append({"label": label, "url": url, "icon": "bi-piggy-bank"})
    elif re.search(r"\b(transfer|send money|pay)\b", low):
        actions.append({"label": "Open Transfer", "url": "/transfer/", "icon": "bi-arrow-left-right"})
    if re.search(r"\b(pin|password|lock|security)\b", low):
        actions.append({"label": "Change PIN", "url": "/change-pin/", "icon": "bi-key"})
    if re.search(r"\b(statement|history|receipt|export|csv)\b", low):
        actions.append({"label": "View Full Statement", "url": "/statement/?all=1", "icon": "bi-receipt"})
    if re.search(r"\b(insight|score|health|analy[sz]|spend|budget|report)\b", low):
        actions.append({"label": "Open AI Insights", "url": "/insights/", "icon": "bi-bar-chart-line"})
    return actions[:2]


def _local_assistant_reply(user: User, prompt: str, insights: dict) -> str:
    low = prompt.lower().strip()
    daily = insights["daily_limit"]
    recent = list(Transaction.objects.filter(account=user)[:5])

    # Greeting
    if re.match(r"^(hi|hello|hey|namaste|good\s+(morning|afternoon|evening))\b", low):
        return (
            f"Hello {user.full_name}! I'm your NavyBank AI Assistant.\n\n"
            f"• Available Balance: {user.balance_display}\n"
            f"• Daily Withdrawal Left: {daily['remaining_display']} of {daily['limit_display']}\n"
            f"• Financial Health Score: {insights['health_score']}/100 ({insights['health_label']})\n\n"
            "You can ask about your balance, spending breakdown, recent transactions, security risks, "
            "or say something like \"transfer 500 to 1000000002\" to get a safe pre-filled link."
        )

    # Transfer / Withdraw / Deposit guidance
    m_transfer = re.search(
        r"(?:transfer|send|pay)\s+(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d{1,2})?)\s+(?:to|account)\s+(\d{10})",
        low,
    )
    if m_transfer:
        amt, acc = m_transfer.group(1), m_transfer.group(2)
        return (
            f"For your security, I never move money automatically. I've prepared a pre-filled transfer "
            f"of ₹{amt} to account ••••••{acc[-4:]}. Click the button below to review and confirm."
        )

    if re.search(r"\b(withdraw|cash out|take out)\b", low):
        amt = _extract_amount(low)
        hint = f" You can withdraw up to {daily['remaining_display']} more today (multiples of ₹100)."
        if amt:
            return f"I've prepared a withdrawal shortcut for ₹{amt}.{hint} Review and confirm on the Withdraw screen."
        return f"Your available balance is {user.balance_display}.{hint}"

    if re.search(r"\b(deposit|add money|put in)\b", low):
        amt = _extract_amount(low)
        if amt:
            return f"Ready to deposit ₹{amt}? Tap the button below to confirm on the Deposit page. Tip: add a note like \"salary\" or \"refund\" for smart categorization!"
        return f"You can deposit between ₹0.01 and ₹1,00,000 per transaction. Current balance: {user.balance_display}."

    # Balance / daily limit
    if re.search(r"\b(balance|how much|available|left|limit)\b", low):
        return (
            f"Account Summary ({user.masked_account}):\n"
            f"• Available Balance: {user.balance_display}\n"
            f"• Account Status: {user.account_status.title()}\n"
            f"• Daily Withdrawal Used: {daily['used_display']} / {daily['limit_display']} ({daily['percent']}%)\n"
            f"• Remaining Today: {daily['remaining_display']}"
        )

    # Fraud / risk / security
    if re.search(r"\b(fraud|risk|suspicious|alert|flag|safe|security|pin|lock)\b", low):
        rs = insights["risk_summary"]
        lines = [
            f"Security & Risk Check for {user.masked_account}:",
            f"• High-risk transactions: {rs['high']}",
            f"• Medium-risk transactions: {rs['medium']}",
            f"• Failed PIN attempts on file: {user.failed_attempts}/3",
        ]
        if rs["flagged_rows"]:
            lines.append("\nRecent flagged activity:")
            for r in rs["flagged_rows"][:3]:
                lines.append(f"  - {r['type']} {r['amount']} ({r['level']} risk, score {r['score']}): {r['flag']}")
        else:
            lines.append("\nYour account looks clean with no flagged anomalies.")
        lines.append("\nTip: Never share your 4-digit PIN. Change it immediately if you notice unfamiliar activity.")
        return "\n".join(lines)

    # Spending / categories / insights / score / savings
    if re.search(r"\b(spend|spent|expense|category|categories|insight|score|health|save|saving|summary|report|analy[sz])\b", low):
        lines = [
            f"AI Financial Insights ({insights['health_score']}/100 — {insights['health_label']}):",
            f"• Total Inflows: {insights['total_in_display']}",
            f"• Total Outflows: {insights['total_out_display']}",
            f"• Net Flow: {insights['net_flow_display']} (Savings rate: {insights['savings_rate']}%)",
        ]
        if insights["categories"]:
            lines.append("\nTop spending categories:")
            for c in insights["categories"][:4]:
                lines.append(f"  - {c['name']}: {c['display']} ({c['percent']}%)")
        if insights["tips"]:
            lines.append(f"\nAI Tip: {insights['tips'][0]['text']}")
        return "\n".join(lines)

    # Recent transactions / history
    if re.search(r"\b(recent|last|transaction|history|statement|activity|transfer|receipt)\b", low):
        if not recent:
            return "You don't have any transactions yet. Make a deposit to get started!"
        lines = ["Your latest transactions:"]
        for t in recent:
            sign = "+" if t.is_credit else "-"
            risk_tag = f" [⚠ {t.risk_level}]" if t.risk_score >= 35 else ""
            lines.append(f"  - {t.transaction_type} ({t.category}): {sign}{t.amount_display} • {t.status}{risk_tag} • {t.reference_number}")
        return "\n".join(lines)

    # Help
    if "help" in low or "what can you do" in low:
        return (
            "Here's what I can help you with:\n"
            "• Check your balance & daily withdrawal limit\n"
            "• Summarize spending, categories & Financial Health Score\n"
            "• Review recent transactions & search history\n"
            "• Inspect AI fraud/risk alerts & account security\n"
            "• Prepare safe shortcuts like \"withdraw 1000\" or \"transfer 500 to 1000000002\"\n"
            "• Explain banking rules (₹20,000 daily withdrawal limit, multiples of ₹100, 3 wrong PINs lock account)"
        )

    # Helpful contextual fallback
    return (
        f"Right now your balance is {user.balance_display} with {daily['remaining_display']} left in today's "
        f"withdrawal limit and a Financial Health Score of {insights['health_score']}/100 ({insights['health_label']}).\n\n"
        "Try asking: \"Summarize my spending\", \"Any suspicious alerts?\", \"Show recent transactions\", "
        "or \"Withdraw 1000\"."
    )


def _build_llm_context(user: User, insights: dict) -> str:
    recent = list(Transaction.objects.filter(account=user)[:8])
    tx_lines = [
        f"- {t.transaction_date.strftime('%Y-%m-%d %H:%M')} | {t.transaction_type} | {t.category} | "
        f"{t.amount_display} | {t.status} | risk={t.risk_score}/100 | note={t.note or '-'}"
        for t in recent
    ]
    cat_lines = [f"- {c['name']}: {c['display']} ({c['percent']}%)" for c in insights["categories"][:5]]
    daily = insights["daily_limit"]
    return (
        "You are NavyBank AI, a concise, helpful, security-conscious ATM banking assistant.\n"
        "Never ask for or accept a user's PIN. Never claim to have executed a financial transaction — "
        "tell the user to confirm via the UI button when they want to deposit, withdraw, or transfer.\n"
        f"Customer: {user.full_name} (masked {user.masked_account}, status {user.account_status})\n"
        f"Balance: {user.balance_display}\n"
        f"Daily withdrawal limit: {daily['used_display']} used / {daily['limit_display']} limit ({daily['remaining_display']} remaining)\n"
        f"Health score: {insights['health_score']}/100 ({insights['health_label']}), "
        f"Inflows: {insights['total_in_display']}, Outflows: {insights['total_out_display']}, "
        f"Savings rate: {insights['savings_rate']}%\n"
        f"Flagged alerts: {insights['risk_summary']['high']} high, {insights['risk_summary']['medium']} medium\n"
        "Top spending categories:\n" + ("\n".join(cat_lines) or "- None yet") + "\n"
        "Recent transactions:\n" + ("\n".join(tx_lines) or "- None yet")
    )


def _call_gemini(system_prompt: str, user_prompt: str, api_key: str, model: str, timeout: int) -> str | None:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
            or None
        )


def _call_openai(system_prompt: str, user_prompt: str, api_key: str, model: str, timeout: int) -> str | None:
    url = "https://api.openai.com/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 400,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
            or None
        )


def generate_chat_response(user: User, prompt: str) -> dict:
    """
    Generate an AI reply + safe navigation actions + engine metadata.
    Uses configured LLM (Gemini/OpenAI) if available and reachable, otherwise
    falls back smoothly to the built-in Smart Local AI engine.
    """
    clean_prompt = (prompt or "").strip()[:600]
    insights = compute_user_insights(user)
    actions = detect_actions(clean_prompt)
    status = get_ai_status()
    timeout = getattr(settings, "AI_REQUEST_TIMEOUT", 12)

    reply: str | None = None
    used_engine = "local"

    if status["llm_enabled"]:
        sys_ctx = _build_llm_context(user, insights)
        try:
            if status["provider"] == "gemini":
                reply = _call_gemini(
                    sys_ctx, clean_prompt,
                    settings.GEMINI_API_KEY, settings.GEMINI_MODEL, timeout
                )
                if reply:
                    used_engine = "gemini"
            elif status["provider"] == "openai":
                reply = _call_openai(
                    sys_ctx, clean_prompt,
                    settings.OPENAI_API_KEY, settings.OPENAI_MODEL, timeout
                )
                if reply:
                    used_engine = "openai"
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            reply = None

    if not reply:
        reply = _local_assistant_reply(user, clean_prompt, insights)
        used_engine = "local"

    return {
        "reply": reply,
        "actions": actions,
        "engine": used_engine,
        "engine_label": {"gemini": "Gemini AI", "openai": "OpenAI", "local": "Smart Local AI"}[used_engine],
    }

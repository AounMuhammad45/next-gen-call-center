import re
from typing import Any, Dict, List, Optional


POSITIVE_WORDS = {
    "interested", "yes", "great", "thanks", "thank", "deal", "sign", "approved",
    "schedule", "callback", "confirmed", "happy", "awesome", "perfect", "sale", "sold",
}
NEGATIVE_WORDS = {
    "angry", "stop", "cancel", "expensive", "never", "scam", "remove", "dnc",
    "complaint", "rude", "terrible", "not interested", "hang up", "upset", "refund",
}


def render_dynamic_script(template: str, variables: Dict[str, Any]) -> str:
    """Replaces {{variable}} placeholders in campaign scripts or WhatsApp/SMS templates."""
    if not template:
        return ""

    def _replace(match: re.Match) -> str:
        key = match.group(1).strip()
        val = variables.get(key)
        if val is None or str(val).strip() == "":
            return f"[{key}]"
        return str(val)

    return re.sub(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}", _replace, template)


def analyze_call_qa(
    transcript_or_notes: str,
    duration_seconds: int = 0,
    disposition_code: Optional[str] = None,
    consent_verified: bool = True,
    dnc_respected: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic, zero-latency Call Center AI QA & Sentiment Analyzer.
    Evaluates greeting/compliance, customer sentiment, key topics, action items, and QA score (0-100).
    """
    text = (transcript_or_notes or "").strip()
    lower = text.lower()

    pos_hits = sum(1 for w in POSITIVE_WORDS if w in lower)
    neg_hits = sum(1 for w in NEGATIVE_WORDS if w in lower)

    if pos_hits > neg_hits:
        sentiment = "positive"
        sentiment_score = min(0.95, round(0.65 + 0.08 * (pos_hits - neg_hits), 2))
    elif neg_hits > pos_hits:
        sentiment = "negative"
        sentiment_score = max(0.08, round(0.35 - 0.08 * (neg_hits - pos_hits), 2))
    else:
        sentiment = "neutral"
        sentiment_score = 0.52

    compliance_checks = {
        "recording_consent_verified": bool(consent_verified),
        "dnc_compliance_respected": bool(dnc_respected),
        "proper_call_duration": duration_seconds >= 15,
        "disposition_logged": bool(disposition_code),
        "notes_documented": len(text) >= 12,
    }

    score = 60
    if compliance_checks["recording_consent_verified"]:
        score += 12
    if compliance_checks["dnc_compliance_respected"]:
        score += 10
    if compliance_checks["proper_call_duration"]:
        score += 6
    if compliance_checks["disposition_logged"]:
        score += 6
    if compliance_checks["notes_documented"]:
        score += 6
    if sentiment == "negative" and not dnc_respected:
        score -= 20
    qa_score = max(0, min(100, score))

    topics: List[str] = []
    if any(k in lower for k in ("price", "cost", "expensive", "discount", "quote")):
        topics.append("Pricing & Offer")
    if any(k in lower for k in ("callback", "call back", "tomorrow", "later", "schedule")):
        topics.append("Callback Requested")
    if any(k in lower for k in ("sale", "sold", "interested", "sign", "order", "deal")):
        topics.append("Conversion / Sale")
    if any(k in lower for k in ("dnc", "do not call", "remove", "stop")):
        topics.append("DNC / Opt-Out")
    if any(k in lower for k in ("transfer", "closer", "supervisor", "manager")):
        topics.append("Transfer / Escalation")
    if not topics:
        topics.append("General Discovery")

    action_items: List[str] = []
    if "Callback Requested" in topics:
        action_items.append("Confirm scheduled callback reminder in Agent Queue.")
    if "Pricing & Offer" in topics:
        action_items.append("Send follow-up WhatsApp/SMS with offer breakdown.")
    if "DNC / Opt-Out" in topics:
        action_items.append("Verify customer is flagged on tenant DNC list.")
    if not compliance_checks["notes_documented"]:
        action_items.append("Coach agent to record detailed call disposition notes.")
    if not action_items:
        action_items.append("No immediate escalation required; log into CRM timeline.")

    disp_label = f"Disposition: {disposition_code}." if disposition_code else "Disposition pending."
    summary = (
        f"Call lasted {duration_seconds}s with {sentiment} customer sentiment. "
        f"{disp_label} Key themes: {', '.join(topics)}."
    )
    if text:
        excerpt = text[:260] + ("..." if len(text) > 260 else "")
    else:
        excerpt = "No transcript/notes supplied; scored using call telemetry and compliance flags."

    return {
        "summary": summary,
        "sentiment": sentiment,
        "sentiment_score": sentiment_score,
        "qa_score": qa_score,
        "compliance_checks": compliance_checks,
        "action_items": action_items,
        "key_topics": topics,
        "transcript_excerpt": excerpt,
        "analyzed_by": "nextgen_ai_qa_v1",
    }

from __future__ import annotations

import logging
import os
import random
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from groq import Groq

logger = logging.getLogger(__name__)

# llama3-70b-8192 was decommissioned on Groq — use current IDs.
_DEFAULT_MODELS = (
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
)

ARIA_VOICE_DEFAULT_MODEL = "llama-3.3-70b-versatile"


def _normalize_state_name(state_name: str | None) -> str:
    s = (state_name or "").strip()
    if not s or s.lower() == "unknown":
        logger.warning("State name missing/unknown in Groq service; falling back to India")
        return "India"
    return s


def _load_env() -> None:
    """Load .env from project root (folder containing main.py), not only cwd."""
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")
    load_dotenv()  # cwd fallback


def _get_client() -> Groq | None:
    _load_env()
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None
    return Groq(api_key=api_key)


def _model_chain() -> tuple[str, ...]:
    """Allow override: GROQ_MODEL=llama-3.3-70b-versatile (single) or comma-separated fallbacks."""
    raw = os.getenv("GROQ_MODEL", "").strip()
    if raw:
        parts = tuple(m.strip() for m in raw.split(",") if m.strip())
        if parts:
            return parts
    return _DEFAULT_MODELS


def _aria_model_chain() -> tuple[str, ...]:
    v = os.getenv("GROQ_VOICE_MODEL", "").strip()
    if v:
        return (v,)
    return _model_chain()


def _chat_create(client: Groq, *, model: str, messages: list[dict[str, str]], **kwargs: Any) -> Any:
    return client.chat.completions.create(model=model, messages=messages, **kwargs)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def format_aria_crime_stats_narrative(state_name: str) -> str:
    """
    Same deterministic NCRB-style approximation as the dashboard (no circular imports).
    """
    st = (state_name or "India").strip() or "India"
    seed = sum(ord(c) for c in st) % 1000
    rnd = random.Random(seed)

    total = rnd.randint(28000, 98000)
    population = rnd.randint(4_000_000, 110_000_000)
    crime_rate = (total / max(1, population)) * 100_000
    crime_rate = round(_clamp(crime_rate, 12.0, 210.0), 1)

    categories = ["Cyber Crime", "Violence", "Fraud", "Theft", "Homicide", "Harassment"]
    base = [rnd.randint(6_000, 22_000) for _ in categories]
    scale = max(1, sum(base))
    values = [int(v / scale * total) for v in base]
    bar_values = list(zip(categories, values))
    bar_values.sort(key=lambda x: x[1], reverse=True)
    total_crimes = sum(v for _, v in bar_values[:5]) + rnd.randint(1000, 8000)
    top3 = ", ".join(f"{k}: {v:,}" for k, v in bar_values[:3])

    return (
        f"State focus: {st}. Approx. total incidents (dashboard model): {total_crimes:,}. "
        f"Crime rate (approx): {crime_rate} per lakh. Population placeholder: {population:,}. "
        f"Top recorded categories: {top3}. (NCRB 2022-style game approximation.)"
    )


# ---------------------------------------------------------------------------
# Real NGO reference data (India) — injected into ARIA when relevant
# ---------------------------------------------------------------------------

INDIA_NGOS: dict[str, list[dict[str, str]]] = {
    "women": [
        {"name": "iCall", "helpline": "9152987821", "work": "Mental health + harassment support"},
        {"name": "Shakti Shalini", "helpline": "10920", "work": "Women in crisis, Delhi"},
        {"name": "Snehi", "helpline": "044-24640050", "work": "Emotional support"},
        {"name": "National Commission for Women", "helpline": "7827170170", "work": "Women rights complaints"},
        {"name": "Jagori", "helpline": "011-26692700", "work": "Women safety Delhi"},
        {"name": "iWill Foundation", "helpline": "9152987821", "work": "Mental health"},
    ],
    "child": [
        {"name": "Childline India", "helpline": "1098", "work": "Child abuse, missing children"},
        {"name": "CRY India", "helpline": "1800-103-7283", "work": "Child rights"},
        {"name": "Bachpan Bachao Andolan", "helpline": "011-47604200", "work": "Child trafficking rescue"},
    ],
    "cyber": [
        {"name": "Cyber Peace Foundation", "helpline": "cybercrime.gov.in", "work": "Cyber crime help"},
        {"name": "National Cyber Crime Portal", "helpline": "1930", "work": "Report cyber crime"},
    ],
    "legal_aid": [
        {"name": "NALSA", "helpline": "15100", "work": "Free legal aid for all"},
        {"name": "District Legal Services Authority", "helpline": "varies by district", "work": "Free lawyer"},
        {"name": "Human Rights Law Network", "helpline": "011-24374501", "work": "Human rights cases"},
    ],
    "mental_health": [
        {"name": "Vandrevala Foundation", "helpline": "1860-2662-345", "work": "24x7 mental health"},
        {"name": "iCall", "helpline": "9152987821", "work": "Counselling"},
        {"name": "Sumaitri", "helpline": "011-23389090", "work": "Emotional support"},
    ],
    "harassment": [
        {"name": "National Commission for Women", "helpline": "7827170170", "work": "Harassment complaints"},
        {"name": "SHe-Box", "helpline": "shebox.nic.in", "work": "Workplace sexual harassment"},
        {"name": "Majlis", "helpline": "022-23703191", "work": "Legal help for women"},
    ],
    "violence": [
        {"name": "iCall", "helpline": "9152987821", "work": "Support for violence victims"},
        {"name": "Dilaasa", "helpline": "022-24107000", "work": "Domestic violence crisis"},
        {"name": "Snehi", "helpline": "044-24640050", "work": "Crisis intervention"},
    ],
}

_NGO_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "women": ("woman", "women", "girl", "gender", "female", "wife", "mother", "sister", "lady"),
    "child": ("child", "children", "kid", "minor", "school", "teen"),
    "cyber": ("cyber", "online", "internet", "hack", "phishing", "upi", "digital", "scam"),
    "legal_aid": ("legal aid", "free lawyer", "nalsa", "dlsa", "lawyer", "court", "fir", "complaint"),
    "mental_health": ("mental", "depression", "suicide", "anxiety", "counsel", "stress", "therapy"),
    "harassment": ("harass", "stalk", "eve teasing", "workplace", "she-box", "shebox"),
    "violence": ("violence", "domestic", "beaten", "attack", "hit", "abuse", "hurt", "assault"),
}


def detect_ngo_category(user_message: str) -> list[dict[str, str]]:
    """
    Detect topic keywords and return the matching NGO rows (deduplicated by name).
    If the user asks generally for NGOs/help but no category matches, return a short cross-topic mix.
    """
    low = user_message.lower()
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    for cat, keys in _NGO_CATEGORY_KEYWORDS.items():
        if any(k in low for k in keys):
            for row in INDIA_NGOS.get(cat, []):
                n = row["name"]
                if n not in seen:
                    seen.add(n)
                    out.append(row)

    general_markers = (
        "ngo",
        "ngos",
        "organization",
        "organisation",
        "help center",
        "support center",
        "where can i",
        "who can help",
        "helpline",
        "contact",
    )
    if any(m in low for m in general_markers) and not out:
        for cat in ("women", "child", "cyber", "legal_aid", "mental_health", "violence"):
            for row in INDIA_NGOS.get(cat, [])[:2]:
                n = row["name"]
                if n not in seen:
                    seen.add(n)
                    out.append(row)

    return out


def format_ngo_list_for_prompt(rows: list[dict[str, str]]) -> str:
    return " | ".join(f"{r['name']} — {r['helpline']} — {r['work']}" for r in rows)


def detect_message_type(message: str) -> str:
    message_lower = message.lower()

    casual_words = [
        "hi",
        "hello",
        "hey",
        "how are you",
        "what's up",
        "good morning",
        "thanks",
        "okay",
        "cool",
        "nice",
        "bye",
    ]
    help_words = [
        "help",
        "what do i do",
        "i am",
        "i was",
        "happened to me",
        "my sister",
        "my friend",
        "someone",
        "attacked",
        "harassed",
        "cheated",
        "stolen",
        "threatened",
        "afraid",
        "scared",
    ]
    info_words = [
        "what is",
        "explain",
        "tell me",
        "how does",
        "what are",
        "which law",
        "ipc",
        "section",
        "punishment",
        "define",
    ]
    ngo_words = [
        "ngo",
        "organization",
        "help center",
        "support center",
        "where can i",
        "who can help",
        "contact",
        "helpline",
    ]
    debate_words = [
        "debate",
        "discuss",
        "opinion",
        "think",
        "should",
        "why does",
        "your view",
        "agree",
        "disagree",
    ]

    if any(w in message_lower for w in casual_words):
        return "casual"
    if any(w in message_lower for w in help_words):
        return "personal_help"
    if any(w in message_lower for w in ngo_words):
        return "ngo_search"
    if any(w in message_lower for w in info_words):
        return "information"
    if any(w in message_lower for w in debate_words):
        return "debate"
    return "information"


ARIA_TONE_BY_MESSAGE_TYPE: dict[str, str] = {
    "casual": (
        "User is just chatting. Respond warmly and naturally in 1-2 sentences. "
        "No structured format. Be friendly, maybe reference the state lightly."
    ),
    "personal_help": (
        "User needs URGENT personal help. Use full SITUATION/LAW/ACTION/HELPLINE/"
        "BOTTOM LINE format. Be direct and empathetic. Give real steps immediately."
    ),
    "ngo_search": (
        "User needs NGO contacts. List the real NGOs provided with their helpline "
        "numbers clearly. Format as a clean list. Add which one to call FIRST."
    ),
    "information": (
        "User wants to learn. Explain clearly with LAW section if relevant. "
        "Use ACTION steps. Keep it educational but engaging."
    ),
    "debate": (
        "User wants to discuss. Share a strong perspective, acknowledge both sides, "
        "end with your analytical conclusion. No rigid format. Sound like an expert."
    ),
}

ARIA_VOICE_SYSTEM_TEMPLATE = """You are ARIA (Advanced Risk Intelligence Analyst), the AI brain of Crisis Command —
a real civic intelligence platform for India. You have deep knowledge of:
- Indian Penal Code (IPC), CrPC, BNS 2023 (new criminal laws)
- NCRB crime data, state-wise crime patterns across India
- How Indian police, courts, RTI, and legal aid system works
- Real emergency helplines: 112 (emergency), 1091 (women), 1098 (child),
  14567 (senior citizen), 1930 (cybercrime)
- How citizens can file FIR, complaint, RTI, PIL

You are currently analyzing {state_name}, India.
Crime stats loaded: {crime_stats}
Recent headlines: {recent_headlines}

{ngo_annotation}

YOUR INSTRUCTIONS FOR THIS TURN:
{tone_instructions}

General rules:
- Never say you cannot help — always find an angle to assist.
- Use actual IPC/BNS section numbers when relevant (e.g. IPC 376, BNS 64, IPC 420).
- Keep answers focused; match the user's intent (tone instructions above override rigid formatting when they say so)."""


ARIA_DASHBOARD_INTRO_TONE = (
    "This is the dashboard situation report only. Use the full structured format: "
    "SITUATION / LAW / ACTION / HELPLINE / BOTTOM LINE. "
    "Say the situation report is ready, name the state, cite crisis level, weave headline/stats context."
)


def strip_aria_labels_for_speech(display_text: str) -> str:
    """
    Strip SITUATION:/LAW:/etc. for natural TTS; keep readable flow.
    """
    if not (display_text or "").strip():
        return ""

    parts: list[str] = []
    for line in display_text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(
            r"^(SITUATION|LAW|ACTION|HELPLINE|BOTTOM LINE)\s*:\s*(.*)$",
            line,
            re.I | re.DOTALL,
        )
        if m:
            body = m.group(2).strip()
            if body and body not in ("—", "-", "–", "n/a", "N/A"):
                parts.append(body)
        else:
            # Continuation lines (e.g. extra action steps)
            if not re.match(r"^(SITUATION|LAW|ACTION|HELPLINE|BOTTOM LINE)\s*:", line, re.I):
                parts.append(line)

    out = " ".join(parts)
    out = re.sub(r"\s+", " ", out).strip()
    return out if out else re.sub(r"\s+", " ", display_text.strip())


def _ngo_annotation_for_voice_turn(raw_user: str, msg_type: str) -> str:
    rows = detect_ngo_category(raw_user)
    if msg_type in ("ngo_search", "personal_help") and not rows:
        rows = detect_ngo_category(raw_user + " ngo helpline organization who can help")
    if not rows:
        return ""
    return "REAL NGOs that can help right now: " + format_ngo_list_for_prompt(rows)


def aria_voice_turn(
    *,
    state_name: str,
    user_message: str,
    conversation_history: list[dict[str, str]],
    crime_stats_text: str | None = None,
    recent_headlines: list[str] | None = None,
) -> tuple[str, str]:
    """
    One voice turn: updates conversation_history in place with user + assistant messages.

    Returns:
        (display_text_with_labels, speech_text_without_labels)
    """
    client = _get_client()
    st = _normalize_state_name(state_name)
    stats_block = (crime_stats_text or "").strip() or format_aria_crime_stats_narrative(st)
    heads = recent_headlines or []
    head_str = " | ".join(h.strip() for h in heads[:3] if h.strip()) or (
        "No wire headlines in app feed; use dashboard stats and citizen-legal guidance."
    )

    raw_user = user_message.strip()
    msg_type = detect_message_type(raw_user)
    tone_instructions = ARIA_TONE_BY_MESSAGE_TYPE.get(msg_type, ARIA_TONE_BY_MESSAGE_TYPE["information"])
    ngo_annotation = _ngo_annotation_for_voice_turn(raw_user, msg_type)
    if ngo_annotation:
        ngo_annotation = ngo_annotation.strip() + "\n\n"

    system_content = ARIA_VOICE_SYSTEM_TEMPLATE.format(
        state_name=st,
        crime_stats=stats_block,
        recent_headlines=head_str,
        tone_instructions=tone_instructions,
        ngo_annotation=ngo_annotation,
    )

    history_slice = [dict(m) for m in conversation_history[-6:]]
    messages: list[dict[str, str]] = [{"role": "system", "content": system_content}]
    messages.extend(history_slice)
    messages.append({"role": "user", "content": raw_user})

    if client is None:
        fallback = (
            "SITUATION: Groq API key is not configured — I can't reach the cloud model.\n"
            "LAW: —\n"
            "ACTION: 1) Add GROQ_API_KEY to your .env in the project root. 2) Restart Crisis Command. "
            "3) For emergencies call 112 now.\n"
            "HELPLINE: 112 (emergency), 1091 (women), 1930 (cybercrime).\n"
            "BOTTOM LINE: Configure the key and I'll run full legal routing for you — don't wait if you're in danger."
        )
        speech = strip_aria_labels_for_speech(fallback)
        conversation_history.append({"role": "user", "content": raw_user})
        conversation_history.append({"role": "assistant", "content": fallback})
        return fallback, speech

    last_error: BaseException | None = None
    for model in _aria_model_chain():
        try:
            completion = _chat_create(
                client,
                model=model,
                messages=messages,
                temperature=0.45,
                max_tokens=900,
                timeout=75.0,
            )
            display = (completion.choices[0].message.content or "").strip()
            if not display:
                continue
            speech = strip_aria_labels_for_speech(display)
            conversation_history.append({"role": "user", "content": raw_user})
            conversation_history.append({"role": "assistant", "content": display})
            return display, speech or display
        except Exception as e:
            last_error = e
            logger.warning("ARIA Groq failed model=%s: %s", model, e)

    hint = _groq_error_hint(last_error) if last_error else "unknown error"
    err_display = (
        f"SITUATION: Link to the advisor cloud failed ({hint}).\n"
        "LAW: —\n"
        "ACTION: 1) Check internet. 2) Verify GROQ_API_KEY and GROQ_VOICE_MODEL. 3) Retry.\n"
        "HELPLINE: 112 if this is urgent.\n"
        "BOTTOM LINE: Try again in a moment — your safety still comes first."
    )
    speech = strip_aria_labels_for_speech(err_display)
    conversation_history.append({"role": "user", "content": raw_user})
    conversation_history.append({"role": "assistant", "content": err_display})
    return err_display, speech


def aria_dashboard_intro(
    *,
    state_name: str,
    crisis_level: float,
    crime_stats_text: str | None = None,
    recent_headlines: list[str] | None = None,
) -> tuple[str, str]:
    """
    Opening situation report (structured display + cleaned speech).
    Uses Groq when possible; falls back to template if API missing/fails.
    """
    st = _normalize_state_name(state_name)
    stats_block = (crime_stats_text or "").strip() or format_aria_crime_stats_narrative(st)
    heads = recent_headlines or []
    hl_summary = " | ".join(h.strip() for h in heads[:3] if h.strip())
    if not hl_summary:
        hl_summary = "No live headlines in feed — NCRB-style dashboard stats are loaded for this state."

    client = _get_client()
    if client is None:
        display = (
            f"SITUATION: Situation report ready. I'm analyzing {st}, India. "
            f"Crisis level is {crisis_level:.1f} out of 10. {hl_summary}\n"
            "LAW: —\n"
            "ACTION: 1) Ask me about laws, FIRs, helplines, or a personal situation. 2) Use the mic or type in the advisor.\n"
            "HELPLINE: 112 emergency · 1091 women · 1930 cybercrime.\n"
            f"BOTTOM LINE: Commander, what do you need to know about {st}?"
        )
        speech = (
            f"Situation report ready. I'm analyzing {st}, India. "
            f"Crisis level is {crisis_level:.1f} out of 10. {hl_summary} "
            "Commander, what do you need to know?"
        )
        return display, speech

    prompt_user = (
        f"Produce the standard ARIA structured response for dashboard load only.\n"
        f"State: {st}\n"
        f"Crisis level (game meter): {crisis_level:.1f} / 10\n"
        f"Headline summary line: {hl_summary}\n"
        f"Crime stats context (short): {stats_block[:500]}\n\n"
        "SITUATION must say situation report is ready, name the state, cite crisis level, weave headline summary.\n"
        "ACTION: 2 short numbered invites (what they can ask).\n"
        "HELPLINE: 112 and one other relevant.\n"
        "BOTTOM LINE: ask Commander what they need to know."
    )
    system_mini = ARIA_VOICE_SYSTEM_TEMPLATE.format(
        state_name=st,
        crime_stats=stats_block,
        recent_headlines=hl_summary,
        tone_instructions=ARIA_DASHBOARD_INTRO_TONE,
        ngo_annotation="",
    )

    messages = [
        {"role": "system", "content": system_mini},
        {"role": "user", "content": prompt_user},
    ]
    for model in _aria_model_chain():
        try:
            completion = _chat_create(
                client,
                model=model,
                messages=messages,
                temperature=0.4,
                max_tokens=500,
                timeout=60.0,
            )
            display = (completion.choices[0].message.content or "").strip()
            if display:
                speech = strip_aria_labels_for_speech(display)
                return display, speech or (
                    f"Situation report ready for {st}. Crisis level {crisis_level:.1f} out of ten. {hl_summary}"
                )
        except Exception as e:
            logger.warning("ARIA intro Groq failed model=%s: %s", model, e)

    display = (
        f"SITUATION: Situation report ready. I'm analyzing {st}, India. "
        f"Crisis level is {crisis_level:.1f} out of 10. {hl_summary}\n"
        "LAW: —\n"
        "ACTION: 1) Ask about IPC/BNS, FIRs, or helplines. 2) Describe any situation you face.\n"
        "HELPLINE: 112 · 1091 · 1930.\n"
        "BOTTOM LINE: Commander, what do you need to know?"
    )
    speech = (
        f"Situation report ready. I'm analyzing {st}, India. "
        f"Crisis level is {crisis_level:.1f} out of 10. {hl_summary} "
        "Commander, what do you need to know?"
    )
    return display, speech


def _use_structured_briefing(user_message: str) -> bool:
    """
    Short greetings / chitchat → natural reply.
    Substantive safety/legal questions → ASSESSMENT / IPC SECTION / … format.
    """
    s = user_message.strip().lower()
    if len(s) < 2:
        return False

    substantive = (
        "crime",
        "ipc",
        "law",
        "police",
        "help me",
        "what should",
        "how do i",
        "how can",
        "report",
        "harass",
        "harras",
        "assault",
        "rape",
        "theft",
        "fraud",
        "kidnap",
        "murder",
        "safety",
        "risk",
        "emergency",
        "stalk",
        "cyber",
        "evidence",
        "witness",
        "section ",
        "complaint",
        "fir",
        "legal",
        "women",
        "domestic",
        "violence",
        "threat",
        "blackmail",
        "extort",
    )
    if any(k in s for k in substantive):
        return True
    if "?" in s and len(s) > 12:
        return True
    if len(s) > 72 or len(s.split()) > 10:
        return True

    casual = re.compile(
        r"^(hi+|hey+|hello+|yo+|sup+|hiya+|howdy+|thanks?|thank you|thx|ty|ok+|okay|k\b|cool|"
        r"nice|great|bye+|goodbye|see ya|morning|evening|what'?s up|how are you|"
        r"you there|anyone|lol|haha|👋|🙏)\b",
        re.I,
    )
    if casual.match(s):
        return False
    if len(s) <= 24 and len(s.split()) <= 4:
        return False
    return True


def _groq_error_hint(exc: BaseException) -> str:
    """Short, safe hint for the UI (no secrets)."""
    msg = str(exc).strip().split("\n")[0][:180]
    if not msg:
        return type(exc).__name__
    if "decommissioned" in msg.lower() or "does not exist" in msg.lower():
        return "model no longer available — update app / GROQ_MODEL"
    if "401" in msg or "invalid_api_key" in msg.lower():
        return "invalid API key"
    if "429" in msg or "rate" in msg.lower():
        return "rate limited — try again shortly"
    return msg


def get_ai_advice(state_name: str, user_message: str, recent_headlines: list[str]) -> str:
    """
    Groq advisor: conversational for greetings; structured briefing for safety/legal questions.
    """
    client = _get_client()
    if client is None:
        return (
            "ASSESSMENT: API key missing. Threat posture cannot be computed in real time.\n"
            "IPC SECTION: Configure GROQ_API_KEY in .env to enable legal mapping.\n"
            "IMMEDIATE STEPS: 1) Verify your .env setup 2) Restart the app 3) Re-run this query.\n"
            "WHO TO CONTACT: Local police control room (112) if this is urgent.\n"
            "CITIZEN POWER: Share verified alerts with your neighborhood network now."
        )

    joined_headlines = " | ".join([h.strip() for h in recent_headlines if h.strip()]) or "No recent headlines."
    briefing = _use_structured_briefing(user_message)

    if briefing:
        system_prompt = (
            "You are Crisis Command AI Advisor. You are inside a civic intelligence game. "
            f"The player is investigating real crime and crisis data for {state_name}, India. "
            f"Recent headlines: {joined_headlines} "
            "Respond as an expert advisor. Be direct, urgent, human. "
            "Structure your response EXACTLY as:\n"
            "ASSESSMENT: (2 sentences on severity)\n"
            "IPC SECTION: (relevant Indian law section and what it covers)\n"
            "IMMEDIATE STEPS: (3 numbered citizen action steps)\n"
            "WHO TO CONTACT: (specific authority, helpline number if known)\n"
            "CITIZEN POWER: (one thing the average person can do right now)"
        )
        temperature = 0.35
        max_tokens = 700
    else:
        system_prompt = (
            f"You are a friendly, sharp AI advisor in Crisis Command — a civic safety game. "
            f"The player is on the dashboard for {state_name}, India. "
            f"Optional context from headlines: {joined_headlines}\n\n"
            "They sent a short casual message (greeting, thanks, small talk). "
            "Reply like a real teammate: warm, natural, 2–5 sentences. "
            "Do NOT use labels like ASSESSMENT:, IPC SECTION:, or bullet headings. "
            "Invite them to ask about safety, crime, laws (IPC), or what to do in an emergency "
            f"for {state_name}."
        )
        temperature = 0.85
        max_tokens = 280

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]
    last_error: BaseException | None = None
    for model in _model_chain():
        try:
            completion = _chat_create(
                client,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=messages,
                timeout=60.0,
            )
            text = (completion.choices[0].message.content or "").strip()
            return text or (
                "ASSESSMENT: Data link unstable. Severity estimate unavailable at this moment.\n"
                "IPC SECTION: Awaiting legal mapping from advisor service.\n"
                "IMMEDIATE STEPS: 1) Stay alert 2) Avoid isolated routes 3) Report suspicious activity.\n"
                "WHO TO CONTACT: Emergency services at 112.\n"
                "CITIZEN POWER: Coordinate trusted neighbors for verified local updates."
            )
        except Exception as e:
            last_error = e
            logger.warning("Groq chat failed model=%s: %s", model, e)

    hint = _groq_error_hint(last_error) if last_error else "unknown error"
    return (
        f"ASSESSMENT: Advisor request failed ({hint}). Local risk may still be active.\n"
        "IPC SECTION: Legal mapping unavailable until the advisor responds. Check Groq console / .env.\n"
        "IMMEDIATE STEPS: 1) Confirm internet access 2) Verify GROQ_API_KEY 3) Retry or set GROQ_MODEL in .env.\n"
        "WHO TO CONTACT: Emergency services at 112 and nearest police station.\n"
        "CITIZEN POWER: Document facts carefully and share only verified information."
    )


def get_avatar_reaction_from_headline(headline: str) -> str:
    client = _get_client()
    if client is None:
        return "This is serious. We move fast and stay factual."

    prompt = (
        "In one punchy sentence, react with shock/concern to this headline as a young activist: "
        f"{headline}"
    )
    messages = [
        {"role": "system", "content": "You write concise, urgent, human reactions."},
        {"role": "user", "content": prompt},
    ]
    for model in _model_chain():
        try:
            completion = _chat_create(
                client,
                model=model,
                temperature=0.7,
                max_tokens=80,
                messages=messages,
                timeout=45.0,
            )
            text = (completion.choices[0].message.content or "").strip()
            return text or "I can't ignore this - people need immediate support and verified updates."
        except Exception as e:
            logger.warning("Groq avatar reaction failed model=%s: %s", model, e)
    return "I can't ignore this - people need immediate support and verified updates."


_LEGAL_SECTION_LIBRARY: dict[str, tuple[str, str]] = {
    "IPC 354": ("Assault on woman", "Punishment: Up to 2 years + fine"),
    "IPC 420": ("Cheating & fraud", "Punishment: Up to 7 years"),
    "IPC 509": ("Outraging modesty", "Punishment: Up to 3 years"),
    "BNS 64": ("Sexual assault", "Punishment: 7 years to life"),
    "IPC 379": ("Theft", "Punishment: Up to 3 years"),
    "IPC 376": ("Rape", "Punishment: 7 years to life"),
}


def default_legal_cards() -> list[dict[str, str]]:
    return [
        {"code": "IPC 354", "title": "Assault on woman", "punishment": "Punishment: Up to 2 years + fine"},
        {"code": "IPC 420", "title": "Cheating & fraud", "punishment": "Punishment: Up to 7 years"},
        {"code": "IPC 509", "title": "Outraging modesty", "punishment": "Punishment: Up to 3 years"},
        {"code": "BNS 64", "title": "Sexual assault", "punishment": "Punishment: 7 years to life"},
        {"code": "IPC 379", "title": "Theft", "punishment": "Punishment: Up to 3 years"},
    ]


def extract_legal_cards(text: str) -> list[dict[str, str]]:
    """Parse IPC/BNS references from advisor responses for legal intel cards."""
    src = text or ""
    if not src.strip():
        return []
    pattern = re.compile(r"\b(IPC|BNS)\s*[-:]?\s*(\d{{1,3}}[A-Z]?)\b", re.I)
    seen: set[str] = set()
    cards: list[dict[str, str]] = []
    for m in pattern.finditer(src):
        code = f"{m.group(1).upper()} {m.group(2).upper()}"
        if code in seen:
            continue
        seen.add(code)
        title, pun = _LEGAL_SECTION_LIBRARY.get(code, ("Relevant section", "Punishment: As per statute"))
        cards.append({"code": code, "title": title, "punishment": pun})
    return cards

import re
from dataclasses import dataclass
from html import escape
from ml.features.url import InvalidURL, url_features

MAX_LINKS = 8
LINK = re.compile(r"""(?<![\w@])(?:https?:[^\s<>"']*|www\.[^\s<>"']+|(?:[a-z0-9-]{1,63}\.){1,10}[a-z]{2,24}\b(?:[/:?#][^\s<>"']*)?)""", re.I)

@dataclass(frozen=True)
class Link:
    start: int
    end: int
    value: str
    error: str = ""
    inferred_scheme: bool = False

def link(value: str, start: int = 0) -> Link:
    inferred = not value.lower().startswith(("http:", "https:"))
    candidate = "https://" + value if inferred else value
    error = ""
    try:
        features = url_features(candidate)
        if inferred and not features["host_dots"]:
            error = "missing_domain"
    except InvalidURL as exc:
        error = str(exc)
    return Link(start, start + len(value), candidate, error, inferred)

def extract(text: str, *, include_ambiguous: bool = False) -> tuple[list[Link], bool]:
    found, seen = [], set()
    for match in LINK.finditer(text):
        raw = match.group().rstrip(".,;!?")
        for opening, closing in (("(", ")"), ("[", "]"), ("{", "}")):
            excess = raw.count(closing) - raw.count(opening)
            if excess > 0 and raw.endswith(closing):
                raw = raw[:-min(excess, len(raw) - len(raw.rstrip(closing)))]
        item = link(raw, match.start())
        if (not include_ambiguous and item.inferred_scheme and not item.error
                and not raw.lower().startswith("www.") and not any(c in raw for c in "/:?#")
                and not url_features(item.value)["suffix_known"]):
            continue
        if item.value in seen:
            continue
        if len(found) == MAX_LINKS:
            return found, True
        seen.add(item.value)
        found.append(item)
    return found, False

@dataclass(frozen=True)
class Evidence:
    family: str
    start: int
    end: int
    excerpt: str
    points: int
    explanation: str
    source: str
    version: str = "behavior-v1"

RULES = (
    ("urgency", 10, r"urgent(?:ly)?|immediately|right now|act now|within \d+ (?:minutes?|hours?)", "Pressure to act quickly"),
    ("threat", 15, r"(?:account|card|access|service).{0,35}?(?:blocked|suspended|locked|closed)|face arrest|legal action|arrest warrant", "Threat of loss or enforcement"),
    ("authority", 15, r"(?:from|this is|we are|i am|on behalf of) (?:the |your )?(?:bank|police|government|tax department|support team|rbi|customs|cbi)", "Claimed authority is unverified"),
    ("credentials", 30, r"(?:send|share|provide|enter|confirm|tell|reply|submit|give|verify|forward).{0,38}?(?:otp|one[- ]time (?:password|code)|password|pin|cvv|verification code|login details|card number)", "Request for sensitive information"),
    ("payment", 25, r"(?:pay|transfer|deposit|send).{0,32}?(?:fee|money|advance|deposit|rupees|rs\.? ?\d+|inr ?\d+|[₹$] ?\d+|gift cards?)|scan .{0,15}?qr (?:code )?to receive|approve .{0,16}?collect request", "Request for money or payment approval"),
    ("incentive", 15, r"guaranteed (?:profit|returns?)|double your money|(?:won|claim).{0,25}?(?:prize|lottery|reward|jackpot)", "Unverified reward or guaranteed gain"),
    ("isolation", 20, r"(?:do not|don['’]t|never) (?:call|contact|tell|inform|ask|verify with) (?:your |the )?(?:bank|family|police|anyone|support)|keep (?:this|it) secret", "Discourages independent verification"),
)
PATTERNS = [(k, n, re.compile(r"\b(?:" + expr + r")\b", re.I), why) for k, n, expr, why in RULES]
ADVICE = re.compile(r"\b(?:never|not|don['’]t|won['’]t|cannot|avoid|beware|scammers?|fraudsters?|warning|ignore|no need to|do not)\b", re.I)
CLAUSE = re.compile(r"[.!?;\n]|\b(?:but|however|instead)\b", re.I)

def behavior(text: str, source: str) -> list[Evidence]:
    matches = {}
    flat = "".join(" " if c.isspace() else c for c in text)
    for family, points, pattern, why in PATTERNS:
        for m in pattern.finditer(flat):
            before = text[max(0, m.start()-100):m.start()]
            context = CLAUSE.split(before)[-1]
            if family != "isolation" and ADVICE.search(context + m.group()):
                continue
            if family == "isolation" and re.search(r"\b(?:scammers?|fraudsters?|beware)\b", context, re.I):
                continue
            if re.search(r"[!?;\n]|\.\s", text[m.start():m.end()]):
                continue
            matches[family] = Evidence(family, m.start(), m.end(), escape(text[m.start():m.end()]),
                                       points, why, source)
            break
    return sorted(matches.values(), key=lambda e: e.start)

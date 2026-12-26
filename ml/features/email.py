import re

LIMIT = 100_000
TOKENS = re.compile(
    r"\[(?:PGP|EMOJI|SYMBOL|NAME|USERNAME|INITIALS|EMAIL_ADDRESS|PHONE_NUMBER|ADDRESS|"
    r"ORGANIZATION|URL|IP_ADDRESS|FILE_PATH|FILE_NAME|FILE|DATE|TIME|FINANCIAL_INFO|"
    r"PRODUCT|REFERENCE_NUMBER)\]", re.I)
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
MARKER = re.compile(r"\b(?:trec(?:0[567])?|nazario|spamassassin|meajor|enron)\b", re.I)
HEADER = re.compile(r"(?im)^(?:x-[\w-]+|message-id|received|return-path|delivered-to|"
                    r"content-type|mime-version|content-transfer-encoding):[^\n]*")

class InvalidEmail(ValueError):
    pass

def normalize(value: str) -> str:
    value = HEADER.sub(" ", value)
    value = TOKENS.sub(" ", LINK.sub(" ", value))
    value = " ".join(word for word in value.split() if "@" not in word)
    value = MARKER.sub(" ", value.casefold())
    value = re.sub(r"\d+", "0", value)
    return " ".join(re.findall(r"[^\W_]+", value))

def fields(subject: str, body: str) -> tuple[str, str]:
    if not isinstance(subject, str) or not isinstance(body, str):
        raise InvalidEmail("type")
    if len(subject) + len(body) > LIMIT:
        raise InvalidEmail("oversized")
    if "\x00" in subject or "\x00" in body:
        raise InvalidEmail("malformed")
    title = normalize(subject)[:300]
    message = normalize(body)
    if not any(c.isalpha() for c in title + message):
        raise InvalidEmail("empty")
    return title, message[:2000]

def email_text(subject: str, body: str) -> str:
    return " ".join(fields(subject, body)).strip()
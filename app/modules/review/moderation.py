import json
import re
import unicodedata
from urllib.parse import urlsplit


BANNED_WORDS = re.compile(r"(?<!\w)(đồ ngu|ngu ngốc|địt mẹ|đụ má|con chó)(?!\w)", re.IGNORECASE)


def moderation_status(text):
    normalized = " ".join(unicodedata.normalize("NFKC", text or "").split())
    return "PENDING" if BANNED_WORDS.search(normalized) else "PUBLIC"


def safe_photo_urls(raw):
    if not raw:
        return []
    try:
        values = json.loads(raw)
    except ValueError:
        values = raw.split(",")
    if not isinstance(values, list):
        return []
    urls = []
    for value in values:
        if not isinstance(value, str):
            continue
        value = value.strip()
        try:
            parsed = urlsplit(value)
        except ValueError:
            continue
        if (value.startswith(("/static/uploads/", "/static/catalog/")) and not parsed.netloc
                and not any(c in value for c in ("..", "\\"))):
            urls.append(value)
        elif parsed.scheme in ("http", "https") and parsed.hostname:
            urls.append(value)
    return urls

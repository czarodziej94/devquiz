"""Nickname moderation: a small deny-list, applied when a nick is chosen.

Nicks are public (leaderboard), so obvious slurs and look-alikes of staff names must not get in.
This is a first line, not a filter that catches everything: the admin panel can reset a nick
that slips through (``POST /api/admin/users/reset-nickname``). The list needs a human's review
and will need extending once real nicks appear; keep entries rare in innocent words, because a
fragment is matched anywhere inside the nick ("Scunthorpe problem").
"""

import re
import unicodedata

# Fragments matched inside the normalized nick. Polish and English; ASCII, lowercase.
BLOCKED_FRAGMENTS = (
    "kurw",
    "chuj",
    "huj",
    "pierdol",
    "jebac",
    "jebn",
    "pizd",
    "ciota",
    "kutas",
    "fiut",
    "szmat",
    "dziwk",
    "fuck",
    "shit",
    "bitch",
    "cunt",
    "nigg",
    "fagg",
    "nazi",
    "hitler",
)

# Matched against the whole normalized nick: names that imply the site's own staff.
RESERVED_NAMES = frozenset(
    {
        "admin",
        "administrator",
        "moderator",
        "mod",
        "support",
        "root",
        "system",
        "devquiz",
        "staff",
        "official",
        "null",
        "undefined",
        "anonymous",
    }
)

_LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
)
_SEPARATORS = re.compile(r"[_\-\s.]+")


def normalize(nick: str) -> str:
    """Lowercase, strip diacritics, undo common digit/symbol swaps, drop separators."""
    text = nick.lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return _SEPARATORS.sub("", text.translate(_LEET))


def is_allowed(nick: str) -> bool:
    flat = normalize(nick)
    if flat in RESERVED_NAMES:
        return False
    return not any(fragment in flat for fragment in BLOCKED_FRAGMENTS)

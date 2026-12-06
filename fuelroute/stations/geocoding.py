import re

_SUFFIX = re.compile(
    r"\s+(city and borough|consolidated government|metropolitan government|unified government|"
    r"urban county|municipality|comunidad|zona urbana|village|borough|town|city|cdp|township)"
    r"(\s*\(balance\))?$", re.I)
_ABBREV = {"st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount", "mtn": "mountain", "pt": "point"}


def normalize_place_name(name: str, strip_suffix: bool = False) -> str:
    s = name.strip()
    if strip_suffix:
        s = _SUFFIX.sub("", s)
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9\s-]", " ", s)         
    words = [_ABBREV.get(w, w) for w in s.replace("-", " ").split()]
    return " ".join(words)

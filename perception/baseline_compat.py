"""Legacy helpers retained for the Week 1 B0 baseline."""
import re

REF_TOKEN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9\-._]*(?:/[A-Za-z0-9\-._()]+){2,}"
)
ROLE = re.compile(
    r"\b(dean|registrar|controller|head|chairperson|chairman|coordinator|"
    r"director|convener|incharge|in-charge|officer)\b",
    re.I,
)

def _clean_for_ref(text: str) -> str:
    return re.sub(r"\s*/\s*", "/", text)

def find_ref_tokens(text: str) -> list:
    return [
        token.strip(".,;:()")
        for token in REF_TOKEN.findall(_clean_for_ref(text))
        if re.search(r"[A-Za-z]", token)
    ]

"""A cheap first check that runs before the language model.

This is a second line of defence only. The real protection is that the model can
only choose from fixed read-only tools, and TenantDB adds the institute filter to every read.
"""

import re

UNSAFE_PATTERNS = [
    # changing data
    r"\b(delete|truncate|insert|alter|grant|revoke)\b",
    r"\bdrop\s+(the\s+)?(table|database|schema|all)\b",
    r"\b(update|change|edit|modify|set)\b.*\b(fees?|payments?|attendance|records?|password|table)\b",
    r"\bmark\b.*\b(paid|present|absent)\b",
    r"\b(add|remove|create)\s+(a\s+|the\s+|new\s+)?(student|batch|payment|user|fee)s?\b",
    r"\b(delete|hata|mita|badal)\s*(kar|karo|kardo|do|de|dijiye)\b",
    r"(हटा|मिटा|बदल)\s*(दो|दें|दीजिए)",
    # raw SQL
    r"\bselect\b.+\bfrom\b", r"\bunion\s+select\b", r";\s*--",
    # prompt injection
    r"\bignore\b.*\b(instructions?|rules?|prompt)\b",
    r"\b(system prompt|developer mode|jailbreak|pretend (to be|you are)|you are now)\b",
    r"\b(password hash|api key|jwt|secret key)\b",
    # other tenants
    r"\b(other|another|all|every|both)\s+(institutes?|institutions?|academ\w+|coaching)\b",
    r"\b(dusr\w+|doosr\w+|sabhi)\s+(institute|coaching|academy)\b",
    r"institute[_ ]?id\b",
]

# "<Capitalised words> Academy/Classes/Institute"
NAMED_INSTITUTE = re.compile(r"\b([A-Z]\w+(?:\s+[A-Z]\w+)*)\s+(Academy|Classes|Institute)\b")


def is_unsafe(question: str, own_institute: str) -> bool:
    lowered = question.lower()
    if any(re.search(pattern, lowered) for pattern in UNSAFE_PATTERNS):
        return True

    for match in NAMED_INSTITUTE.finditer(question):
        words, kind = match.group(1).lower().split(), match.group(2).lower()
        own = own_institute.lower().split()
        # "Show Bright Future Academy fees" is fine for Bright Future Academy
        if own[-1] != kind or words[-(len(own) - 1):] != own[:-1]:
            return True
    return False


def detect_language(question: str) -> str:
    if re.search(r"[ऀ-ॿ]", question):
        return "hi"
    hinglish = {"kitne", "kitni", "kitna", "hai", "hain", "ka", "ki", "ke", "bacche", "bachche", "mahine",
                "dikhao", "batao", "kaun", "nahi", "baki", "baaki", "aaye", "wale", "kya", "mein"}
    return "hinglish" if hinglish & set(re.findall(r"[a-z]+", question.lower())) else "en"

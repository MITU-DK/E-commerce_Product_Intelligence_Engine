"""Extract aspect mentions from submitted review text. Keep evidence auditable."""

import re

ASPECTS = {
    "Battery": r"battery|charge|charging",
    "Display": r"display|screen|brightness",
    "Speed": r"performance|speed|processor|lag",
    "Sound": r"sound|music|bass|audio",
    "Build": r"hinge|build|keyboard|body",
    "Camera": r"camera|photos?",
    "Comfort": r"comfort|fit|padding",
}
POLARITY = re.compile(
    r"\b(?:(not|never|no)\s+(?:very\s+)?)?(great|good|excellent|fast|long|clear|comfortable|bright|strong|durable|smooth|bad|poor|short|slow|weak|dim|uncomfortable|blurry|broken|terrible|disappointing)\b"
)
POSITIVE = set("great good excellent fast long clear comfortable bright strong durable smooth".split())


def summarize(raw):
    texts = raw if isinstance(raw, list) else str(raw or "").split("|")
    result = {}
    for text in texts[:500]:
        if not isinstance(text, str):
            continue
        for clause in re.split(r"[.!?;\n]|\b(?:but|however|although)\b", text[:2000], flags=re.I):
            terms = list(POLARITY.finditer(clause.lower()))
            if not terms:
                continue
            for aspect, pattern in ASPECTS.items():
                match = re.search(r"\b(?:" + pattern + r")\b", clause.lower())
                if not match:
                    continue
                term = min(terms, key=lambda t: abs(t.start() - match.start()))
                positive = (term[2] in POSITIVE) != bool(term[1])
                key = "positive" if positive else "negative"
                row = result.setdefault(aspect, {"positive": 0, "negative": 0, "examples": {}})
                row[key] += 1
                row["examples"].setdefault(key, clause.strip()[:160])
    return result

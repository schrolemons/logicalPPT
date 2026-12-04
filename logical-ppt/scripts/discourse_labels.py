"""A purpose states what this unit establishes. A handoff asks what is still open."""
import re

def question_key(text):
    text = re.sub(r"^(?:本项|本页)?(?:回答|说明|解释|交代)?[“「『\s]*", "", text or "")
    return re.sub(r"[\W_]+", "", text)

def echo_goal(goal, questions=()):
    if not goal:
        return False
    return bool(re.match(r"^回答\s*[“「『]",goal) or
                any(question_key(goal) == question_key(q) for question in questions for q in re.split("[；;]", question or "") if question_key(q)))

def stitched(text):
    return bool(re.search(r"由[“「].*?[”」]接到[“「]|[”」].*?回答[“「]|回答[“「].*?[”」]所用", text or ""))

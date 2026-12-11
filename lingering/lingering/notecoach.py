"""테이스팅 노트 코치. 말로 쓴 느낌 → 바디·산도·타닌·당도, 향, 음식, 다듬은 노트.

Claude 키가 있으면 agent.note_coach, 없거나 실패하면 낱말 규칙으로 채운다 (노트 문장은 그대로 둔다).
"""
from __future__ import annotations

import re

from lingering.personal import DIMS, NOTE_AROMA, NOTE_TASTE

FOOD_PAT = (r"스테이크|소고기|갈비|불고기|양고기|삼겹살|돼지고기|족발|보쌈|치킨|닭\S*|오리\S*|(?:광어|우럭|참치|연어|생선|육)?회|초밥|스시|생선\S*|연어|굴|"
            r"새우|해산물|조개|랍스터|게|파스타|피자|리조또|치즈|샐러드|떡볶이|과일|케이크|디저트|초콜릿|타코|버거|햄버거|"
            r"카레|짜장면|탕수육|라면|전|김치\S*|육회|훠궈|마라\S*|바베큐|BBQ|하몽|살라미|햄")
FOOD_NEAR = r"(와|과|이랑|랑|하고|에|에다가|곁들|안주)"


def rule_coach(text: str) -> dict:
    t = text or ""
    out: dict = {d: None for d in DIMS}
    for dim, val, pat in NOTE_TASTE:
        if out[dim] is not None:
            continue
        for m in re.finditer(pat, t):
            if re.match(r"\S{0,2}\s?(않|안 |않았|없)", t[m.end():m.end() + 5]):
                continue   # '떫진 않고', '달지 않아' 같은 부정
            out[dim] = int(round(val))
            break
    out["aromas"] = [code for code, pat in NOTE_AROMA.items() if re.search(pat, t)]
    foods = []
    for m in re.finditer(FOOD_PAT, t):
        w = m.group(0)
        if w == "회" and not re.match(FOOD_NEAR, t[m.end():m.end() + 3]) and not re.search(r"(생|광어|참치)회", t):
            continue   # '회사', '회색' 같은 말 거르기
        if w not in foods:
            foods.append(w)
    out["food"] = ", ".join(foods[:4])
    note = re.sub(r"\s+", " ", t).strip()
    if note and note[-1] not in ".!?…~)":
        note += "."
    out["note"] = note
    out["source"] = "rule"
    return out


def coach(text: str) -> dict:
    from lingering import agent
    r = agent.note_coach(text)
    if r is None:
        return rule_coach(text)
    rule = rule_coach(text)    # AI가 빠뜨린 음식은 규칙으로 보충
    r["food"] = r.get("food") or rule["food"]
    r["note"] = r.get("note") or rule["note"]
    r["source"] = "ai"
    return r

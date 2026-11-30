#!/usr/bin/env python3
"""Derive test inputs from the shipped example: a launch-readiness run in Ukrainian with
previous findings, decisions and integer depends (must be coerced), plus broken copies
that the validator must reject. Usage: python make_variant.py example.json OUTDIR"""
import copy
import json
import os
import sys

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
a = json.load(open(src, encoding="utf-8"))


def dump(name, obj):
    with open(os.path.join(out, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


v = copy.deepcopy(a)
v["lang"] = "uk"
v["kpis"][0]["v"] = "{done} / {tasks}"
v["launch"] = {"candidate": "new.parcelly.example", "baseline": "parcelly.example", "ready": False,
               "blockers": ["Ціни на етикетки видно лише після реєстрації", "Нескінченний спінер під час імпорту"]}
v["prev"] = [{"id": "UX01", "t": "Немає цін на сторінці тарифів", "st": "open", "src": "аудит 2026-08"},
             {"id": "UX04", "t": "Пароль без підказок", "st": "fixed", "src": "аудит 2026-08"},
             {"id": "UX07", "t": "Чат закриває кнопку", "st": "partial", "note": "лише на iOS"},
             {"id": "UX09", "t": "Порівняння з іншими сервісами", "st": "decided"}]
v["glossary"]["шорткод"] = {"g": "код вставки", "d": "Тег WordPress у квадратних дужках.", "aliases": ["шорткоди", "шорткодом"]}
v["detail"]["2"]["depends"] = [1]
dump("variant-uk-launch.json", v)

b = copy.deepcopy(a)
b["sources"][0]["url"] = "https://example.test/data?api_key=SECRET"
dump("broken-secret.json", b)
b = copy.deepcopy(a)
b["detail"]["2"]["depends"] = ["UX99"]
dump("broken-depends.json", b)
b = copy.deepcopy(a)
b["launch"] = {"candidate": "new.parcelly.example", "ready": True}
dump("broken-launch.json", b)
b = copy.deepcopy(a)
b["testplan"]["tasks"] = b["testplan"]["tasks"][:4]
dump("broken-testplan.json", b)
b = copy.deepcopy(a)
b["prev"] = [{"t": "x", "st": "maybe"}]
dump("broken-prev.json", b)
b = copy.deepcopy(a)
b["sources"][-1].pop("name", None)  # a "no" source without a name crashed the hand-off
dump("broken-source-name.json", b)
b = copy.deepcopy(a)
b["sources"][0]["url"] = "https://user:pass@example.test/data"
dump("broken-secret-userinfo.json", b)

# malformed shapes: the validator must report errors, never a traceback
bad = {
    "lang-xss": {"lang": '"><script>alert(1)</script>'},
    "entry-item": {"entry": ["home"]},
    "persona-src-item": {"persona_src": [["role", "owner"]]},
    "prev-shape": {"prev": "UX01 fixed"},
    "attachments-item": {"attachments": [42]},
    "sources-item": {"sources": ["GA4"]},
    "kpis-item": {"kpis": [["{done}", "of", "{tasks}"]]},
    "kpi-src-list": {"kpis": [{"v": "42%", "l": "x", "src": ["GA4"]}]},
    "source-date": {"audited": "2026-13-45"},
    "step-type": {"ops": None},
    "depends-range": {"detail": None},
    "glossary-empty-key": {"glossary": None},
    "steps-shape": {"tasks": None},
}
for name, patch in bad.items():
    b = copy.deepcopy(a)
    b.update({k: v for k, v in patch.items() if v is not None})
    if name == "step-type":
        b["ops"][0]["step"] = "2"
    if name == "depends-range":
        b["detail"]["2"]["depends"] = [99]
    if name == "glossary-empty-key":
        b["glossary"][""] = {"g": "x", "d": "y"}
    if name == "steps-shape":
        b["tasks"][0]["steps"] = "open, click, done"
    dump(f"broken-{name}.json", b)

# a KPI that mentions {tasks} but is not the completion KPI must not get "(+N stopped)"
k = copy.deepcopy(v)
k["kpis"][1] = {"v": "{tasks}", "l": "tasks walked"}
dump("variant-kpi-tasks.json", k)

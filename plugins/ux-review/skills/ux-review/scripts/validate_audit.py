#!/usr/bin/env python3
"""Check a ux-review audit.json before it becomes a report.

Usage: python validate_audit.py audit.json [--top3]

Errors (exit 1) break the report or the skill's rules; warnings (exit 0)
are worth a look. --top3 also prints the three issues that need full plans
(plans, alt, rtype, thr, pm), computed the same way as the report.
Standard library only.
"""
import datetime
import json
import re
import urllib.parse
import sys

# Tuples, not sets: `x in tuple` never raises on an unhashable value (a list where a string belongs).
ICONS = ("heur", "walk", "ia", "copy", "form", "state", "trust", "dec", "a11y", "mob")
GROUPS = ("base", "find", "act", "decide", "reach")
LANGS = ("uk", "en")
STATUSES = ("ok", "demo", "no")
OUTCOMES = ("ok", "hard", "fail", "stop")
CW = ("y", "p", "n", None)
HEUR = tuple(f"H{i}" for i in range(1, 11))
TOKENS = re.compile(r"\{(health|qw|n|conf|done|tasks|blockers)\}")
TEXT_KEYS = ["headline", "lead", "lensesH", "walkH", "heurH", "matrixH", "opsH", "nextH", "planH", "testH", "dataH"]
PREV_ST = ("fixed", "partial", "open", "new", "na", "decided")
VIA = ("opened", "api", "export", "snippet", "snapshot", "lab")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PERIOD = re.compile(r"^\d{4}-\d{2}-\d{2}\.\.\d{4}-\d{2}-\d{2}$")
# query / fragment parameter names that carry credentials (compared lowercased); see credential_param
SECRET_PARAMS = {
    "key", "api_key", "apikey", "api-key", "token", "access_token", "refresh_token", "id_token", "auth_token",
    "client_secret", "secret", "password", "passwd", "pass", "pwd", "sig", "signature", "auth", "authorization",
    "sessionid", "session_id", "jwt", "bearer", "private_key", "access_key", "secret_key", "credential", "credentials",
    "x-amz-signature", "x-amz-credential", "x-amz-security-token", "x-goog-signature", "x-goog-credential",
}
SECRET_SUFFIXES = ("_token", "-token", "_secret", "-secret", "_api_key", "-api-key", "_password", "_signature")
DEP = re.compile(r"^UX\d{2,}$")
SUBMIT = re.compile(r"\b(submit|send|book|sign ?up|register|pay|checkout|відправ|надісл|оплат|зареєстр)", re.I)


def credential_param(url):
    """Name of the first credential-like part of a URL (query, fragment or user:password@), else None."""
    try:
        u = urllib.parse.urlsplit(str(url))
        if u.password is not None or (u.username and "@" in u.netloc):
            return "user:password@"
    except ValueError:
        return None
    for part in (u.query, u.fragment):
        for name, _ in urllib.parse.parse_qsl(part, keep_blank_values=True):
            n = name.strip().lower()
            if n in SECRET_PARAMS or n.endswith(SECRET_SUFFIXES):
                return name
    return None


def ice(o):
    try:
        return int(o.get("I", 0)) * int(o.get("C", 0)) * int(o.get("E", 0))
    except (TypeError, ValueError, AttributeError):
        return 0


def sevn(o):
    v = o.get("sev") if isinstance(o, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def ranked(ops):
    """Issue ids (1-based) by ICE, then severity, then position: the report's order."""
    return sorted(range(1, len(ops) + 1), key=lambda j: (-ice(ops[j - 1]), -sevn(ops[j - 1]), j))


def top3(a):
    ops = a.get("ops") or []
    return [(j, ice(ops[j - 1]), ops[j - 1].get("t", "")) for j in ranked(ops)[:3]]


def as_date(v):
    """A YYYY-MM-DD string as a date, else None (never raises)."""
    if not isinstance(v, str) or not DATE.match(v):
        return None
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:
        return None


LISTS = ("lenses", "tasks", "ops", "sources", "kpis", "answers", "prev", "decisions", "attachments", "entry", "persona_src")
DICTS = ("text", "detail", "plans", "glossary", "testplan", "arrival")
# keys that are compared, joined or looked up: a list or an object there would crash later checks
STRS = {"tasks": ("id",), "sources": ("name", "id", "date", "period", "url"), "kpis": ("src",), "persona_src": ("src",),
        "decisions": ("id",), "ops": ("task", "key"), "entry": ("page",)}


def kind(v):
    return {dict: "an object", list: "a list", str: "a string", bool: "true/false", type(None): "null"}.get(type(v), "a number")


def structure(a):
    """Shape errors that would make the other checks meaningless; reported first, on their own."""
    err = []
    E = err.append
    for k in ("title", "site", "persona", "audited", "next_audit"):
        if a.get(k) is not None and not isinstance(a[k], str):
            E(f"{k} must be a string, not {kind(a[k])}")
    for k in LISTS:
        v = a.get(k)
        if v is None:
            continue
        if not isinstance(v, list):
            E(f"{k} must be a list, not {kind(v)}")
            continue
        for i, x in enumerate(v):
            if not isinstance(x, dict):
                E(f"{k}[{i}] must be an object, not {kind(x)}")
                continue
            for f in STRS.get(k, ()):
                if x.get(f) is not None and not isinstance(x[f], str):
                    E(f"{k}[{i}].{f} must be a string, not {kind(x[f])}")
    for k in DICTS:
        v = a.get(k)
        if v is not None and not isinstance(v, dict):
            E(f"{k} must be an object, not {kind(v)}")
    for k in ("detail", "plans", "glossary"):
        for key, v in (a.get(k) if isinstance(a.get(k), dict) else {}).items():
            if not isinstance(v, dict):
                E(f"{k}[\"{key}\"] must be an object, not {kind(v)}")
    def strlist(v, where):
        if v is not None and (not isinstance(v, list) or not all(isinstance(x, str) for x in v)):
            E(f"{where} must be a list of strings")

    for key, d in (a.get("detail") if isinstance(a.get("detail"), dict) else {}).items():
        if isinstance(d, dict):
            if d.get("depends") is not None and not isinstance(d["depends"], list):
                E(f"detail[\"{key}\"].depends must be a list, not {kind(d['depends'])}")
            for f in ("steps", "accept", "alt", "copy"):
                strlist(d.get(f), f"detail[\"{key}\"].{f}")
            if d.get("test") is not None and not isinstance(d["test"], dict):
                E(f"detail[\"{key}\"].test must be an object, not {kind(d['test'])}")
    for i, t in enumerate(a.get("tasks") if isinstance(a.get("tasks"), list) else []):
        if isinstance(t, dict) and t.get("steps") is not None:
            if not isinstance(t["steps"], list):
                E(f"tasks[{i}].steps must be a list, not {kind(t['steps'])}")
            else:
                for j, st in enumerate(t["steps"]):
                    if not isinstance(st, dict):
                        E(f"tasks[{i}].steps[{j}] must be an object, not {kind(st)}")
    for i, o in enumerate(a.get("ops") if isinstance(a.get("ops"), list) else []):
        if isinstance(o, dict) and o.get("step") is not None and (not isinstance(o["step"], int) or isinstance(o["step"], bool)):
            E(f"ops[{i}].step must be a whole number (the step's position in its task), not {kind(o['step'])}")
    for i, o in enumerate(a.get("ops") if isinstance(a.get("ops"), list) else []):
        if isinstance(o, dict):
            strlist(o.get("h"), f"ops[{i}].h")
    strlist(a.get("rules"), "rules")
    if isinstance(a.get("text"), dict):
        strlist(a["text"].get("how"), "text.how")
    if isinstance(a.get("arrival"), dict):
        for k, v in a["arrival"].items():
            if v is not None and not isinstance(v, str):
                E(f"arrival.{k} must be a string, not {kind(v)}")
    tp = a.get("testplan")
    if isinstance(tp, dict):
        strlist(tp.get("measure"), "testplan.measure")
        if tp.get("tasks") is not None:
            if not isinstance(tp["tasks"], list) or not all(isinstance(x, dict) for x in tp["tasks"]):
                E("testplan.tasks must be a list of objects")
            else:
                for i, x in enumerate(tp["tasks"]):
                    strlist(x.get("ask"), f"testplan.tasks[{i}].ask")
    if a.get("launch") is not None and not isinstance(a["launch"], dict):
        E(f"launch must be an object, not {kind(a['launch'])}")
    return err


def validate(a):
    """(errors, warnings). Never raises: malformed data comes back as errors."""
    if not isinstance(a, dict):
        return ["the file is not a JSON object"], []
    try:
        json.dumps(a, allow_nan=False)
    except ValueError:  # Python reads NaN/Infinity; the page's JSON.parse cannot
        return ["the file contains NaN or Infinity: use a number or null (no data); the page cannot parse them"], []
    shape = structure(a)
    if shape:
        return shape, []
    try:
        return _validate(a)
    except Exception as e:  # a shape the checks above did not foresee: an error, not a traceback
        return [f"malformed audit.json ({type(e).__name__}: {e}); check the types against references/audit.schema.json"], []


def _validate(a):
    err, warn = [], []
    E, W = err.append, warn.append

    if a.get("lang") not in LANGS:
        E(f"lang {a.get('lang')!r} is not supported: use one of {', '.join(sorted(LANGS))} (another language needs an "
          "entry in the template's UI and HEUR dictionaries and in LANGS in validate_audit.py)")

    text = a.get("text") or {}
    for k in TEXT_KEYS:
        if not str(text.get(k, "")).strip():
            E(f"text.{k} is missing: every section needs a heading that states its point")
    if "<" in json.dumps(text, ensure_ascii=False):
        W("text contains '<': HTML is shown as plain text; use [[...]] to highlight words in the headline")
    if not a.get("persona"):
        W("persona is missing: say whose tasks were walked (role, company size, device)")

    # lenses
    lenses = a.get("lenses") or []
    if len(lenses) != 10:
        W(f"{len(lenses)} lenses instead of 10")
    for i, l in enumerate(lenses):
        p = f"lenses[{i}]"
        if l.get("i") not in ICONS:
            E(f"{p}.i '{l.get('i')}' is not an icon id ({', '.join(sorted(ICONS))})")
        if l.get("g") not in GROUPS:
            E(f"{p}.g '{l.get('g')}' is not a group ({', '.join(sorted(GROUPS))})")
        s = l.get("s")
        if s is not None and (not isinstance(s, (int, float)) or isinstance(s, bool) or not 0 <= s <= 100):
            E(f"{p}.s must be a number 0-100, or null when the lens was not scored")
        if not l.get("k"):
            E(f"{p}.k (short name) is missing")

    unscored = [l.get("k") or l.get("i") for l in lenses if isinstance(l, dict) and not (isinstance(l.get("s"), (int, float)) and not isinstance(l.get("s"), bool))]
    if not lenses or unscored or len(lenses) < 10:
        why = ("no lens has a score" if len(unscored) == len(lenses) else f"lenses without a score: {', '.join(map(str, unscored))}") if unscored or not lenses else f"only {len(lenses)} of 10 lenses are scored"
        uses = [k for k in ("kpis", "text") if "{health}" in json.dumps(a.get(k) or "", ensure_ascii=False)]
        if uses:
            E(f"{why}, so {{health}} has no value: leave it out of {' and '.join(uses)}")
        if isinstance(a.get("launch"), dict) and a["launch"].get("ready") is True:
            E(f"launch.ready is true, but {why}: not everything was checked, so set ready to false")

    # tasks (header picture + walkthrough)
    tasks = a.get("tasks") or []
    if not tasks:
        E("tasks is empty: walk at least one key task step by step")
    elif not 3 <= len(tasks) <= 7:
        W(f"{len(tasks)} key tasks; 3-7 keeps the header readable")
    tids = set()
    for i, t in enumerate(tasks):
        p = f"tasks[{i}]"
        if not t.get("id") or not t.get("t"):
            E(f"{p} needs id (e.g. T1) and t (task in the persona's words)")
        tids.add(t.get("id"))
        if t.get("out") not in OUTCOMES:
            E(f"{p}.out must be ok, hard, fail or stop")
        steps = t.get("steps") or []
        if len(steps) < 2:
            E(f"{p} needs at least 2 steps")
        for j, s in enumerate(steps):
            q = f"{p}.steps[{j}]"
            if not s.get("s"):
                E(f"{q}.s (what the person does) is missing")
            f = s.get("f")
            if f is not None and f not in (0, 1, 2, 3):
                E(f"{q}.f must be 0-3 or null (not tested)")
            for k in ("k", "see", "rec"):
                if s.get(k) not in CW:
                    E(f"{q}.{k} must be y, p, n or null")
            if f in (2, 3) and not str(s.get("note", "")).strip():
                E(f"{q} has friction {f} but no note: say what you saw")
        if t.get("out") == "ok" and any(s.get("f") == 3 for s in steps):
            W(f"{p} has a blocker step but outcome ok")
        if t.get("out") == "stop" and steps and steps[-1].get("f") is not None and SUBMIT.search(str(steps[-1].get("s", ""))):
            W(f"{p} stopped before submit, but the last step has a friction score: use f: null for the step you did not perform")

    # opportunities / issues
    ops = a.get("ops") or []
    if not ops:
        E("ops is empty")
    seen_pts = {}
    detail = a.get("detail") or {}
    for i, o in enumerate(ops):
        p, oid = f"ops[{i}] (#{i + 1})", i + 1
        for k in ("I", "C", "E"):
            v = o.get(k)
            if not isinstance(v, int) or not 1 <= v <= 10:
                E(f"{p}.{k} must be a whole number 1-10")
        sev = o.get("sev")
        if sev not in (1, 2, 3, 4):
            E(f"{p}.sev must be 1 cosmetic, 2 minor, 3 major or 4 blocker")
        elif isinstance(o.get("I"), int):
            if sev == 4 and o["I"] < 7:
                W(f"{p} is a blocker (sev 4) with impact {o['I']}: impact should be 7 or more")
            if sev == 1 and o["I"] > 5:
                W(f"{p} is cosmetic (sev 1) with impact {o['I']}: check the scores")
        if o.get("x") not in ("opt", "ex"):
            E(f"{p}.x must be opt (fix) or ex (rethink)")
        if o.get("ev") not in ("obs", "hyp"):
            E(f"{p}.ev must be obs (observed) or hyp (hypothesis)")
        if o.get("l") not in ICONS:
            E(f"{p}.l '{o.get('l')}' is not a lens icon id")
        if not o.get("t") or not o.get("ln"):
            E(f"{p} needs t (title) and ln (lens label)")
        hs = o.get("h") or []
        bad = [h for h in hs if h not in HEUR]
        if bad:
            E(f"{p}.h has unknown heuristics {bad}: use H1-H10")
        if not hs:
            W(f"{p} names no heuristic (h): most UX issues break at least one")
        if o.get("task") and tids and o["task"] not in tids:
            E(f"{p}.task '{o['task']}' is not a task id")
        if o.get("task") and o.get("step"):
            t = next((t for t in tasks if t.get("id") == o["task"]), None)
            if t and not 1 <= o["step"] <= len(t.get("steps") or []):  # step is an int (structure())
                E(f"{p}.step {o['step']} is outside task {o['task']}")
        if isinstance(o.get("I"), int) and isinstance(o.get("E"), int):
            seen_pts.setdefault((o["E"], o["I"]), []).append(oid)
        d = detail.get(str(oid))
        if not d:
            E(f"{p} has no detail[\"{oid}\"]: every issue needs its evidence and steps")
            continue
        if not str(d.get("why", "")).strip():
            E(f"detail[\"{oid}\"].why is empty: every finding must point to evidence")
        if not str(d.get("change", "")).strip():
            E(f"detail[\"{oid}\"].change is empty: say what the new experience is")
        if len(d.get("steps") or []) < 2:
            E(f"detail[\"{oid}\"].steps needs at least 2 concrete steps")
        for k in ("metric", "effort", "risk"):
            if not str(d.get(k, "")).strip():
                E(f"detail[\"{oid}\"].{k} is missing")
        v = d.get("test") or {}
        if not v.get("task") or not v.get("success"):
            E(f"detail[\"{oid}\"].test needs task and success: how a real user will confirm the fix")
        for dep in d.get("depends") or []:
            # schema: a string "UX01" (preferred) or an issue number 1..n, which build_handoff reads as "UX01"
            if isinstance(dep, int) and not isinstance(dep, bool):
                if not 1 <= dep <= len(ops):
                    E(f"detail[\"{oid}\"].depends {dep} is not an issue number (1-{len(ops)})")
                elif dep == oid:
                    E(f"detail[\"{oid}\"].depends names the issue itself")
                else:
                    W(f"detail[\"{oid}\"].depends {dep} is a number: write \"UX{dep:02d}\" (build_handoff reads it that way)")
            elif not isinstance(dep, str):
                E(f"detail[\"{oid}\"].depends item {dep!r} must be a string like \"UX01\" or an issue number")
            elif not DEP.match(dep) or not 1 <= int(dep[2:]) <= len(ops):
                E(f"detail[\"{oid}\"].depends '{dep}' is not an issue id (UX01-UX{len(ops):02d})")
            elif int(dep[2:]) == oid:
                E(f"detail[\"{oid}\"].depends names the issue itself")
        if o.get("ev") == "hyp" and isinstance(o.get("C"), int) and o["C"] > 7:
            W(f"{p} is a hypothesis with confidence {o['C']}: confidence above 7 needs evidence")
    for pt, ids in seen_pts.items():
        if len(ids) >= 4:
            W(f"issues {ids} share one matrix point (effort {11 - pt[0]}, impact {pt[1]}); the dots are spread, but check the scores")
    for k in detail:
        if not k.isdigit() or not 1 <= int(k) <= len(ops):
            E(f"detail[\"{k}\"] does not match any issue")

    order = ranked(ops)
    if len(order) > 3:
        third, fourth = ops[order[2] - 1], ops[order[3] - 1]
        if ice(third) == ice(fourth) and sevn(third) == sevn(fourth):
            W(f"ICE tie across rank 3: #{order[2]} and #{order[3]} both have ICE {ice(third)} and severity {third.get('sev')}; "
              "list order decides which one gets a full plan, so check the scores")
    for oid in order[:3]:
        pl = (a.get("plans") or {}).get(str(oid))
        if not pl or not all(str(pl.get(k, "")).strip() for k in ("h", "m", "t")):
            E(f"top-3 issue #{oid} needs plans[\"{oid}\"] with h (hypothesis), m (metric), t (cheapest check)")
        d = detail.get(str(oid)) or {}
        for k in ("alt", "rtype", "thr", "pm"):
            if not d.get(k):
                E(f"top-3 issue #{oid} needs detail.{k} (alternatives, risk type, threshold, pre-mortem)")

    # usability-test plan
    tp = a.get("testplan")
    if not tp:
        E("testplan is missing: the review ships a 5-task usability-test plan")
    else:
        tt = tp.get("tasks") or []
        if len(tt) != 5:
            E(f"testplan.tasks has {len(tt)} tasks; the plan has exactly 5")
        for i, t in enumerate(tt):
            for k in ("t", "success"):
                if not str(t.get(k, "")).strip():
                    E(f"testplan.tasks[{i}].{k} is missing")
            if re.search(r"\b(click|press|tap|натисн|клікн)\b", str(t.get("t", "")), re.I):
                W(f"testplan.tasks[{i}] tells the participant what to click; describe the goal, not the UI")
        if not tp.get("who"):
            E("testplan.who is missing: say who to recruit")

    # sources and numbers
    sources = a.get("sources") or []
    names = {s.get("name") for s in sources} | {s.get("id") for s in sources if s.get("id")}
    if not sources:
        E("sources is empty: list what was used and what was missing")
    audited = as_date(a.get("audited"))  # None for a malformed value; reported below
    if a.get("audited") and not audited:
        E(f"audited '{a.get('audited')}' must be a date YYYY-MM-DD")
    # every source field the builders join or print must be a string (a number there crashes them)
    for _i, _s in enumerate(a.get("sources") if isinstance(a.get("sources"), list) else []):
        if not isinstance(_s, dict):
            continue
        if not (isinstance(_s.get("name"), str) and _s["name"].strip()):
            E(f"sources[{_i}].name must be a non-empty string")
        for _k in ("note", "url", "period", "date", "via"):
            if _s.get(_k) is not None and not isinstance(_s[_k], str):
                E(f"sources[{_i}].{_k} must be a string")
    for i, s in enumerate(sources):
        if s.get("status") not in STATUSES:
            E(f"sources[{i}].status must be ok, demo or no")
        if s.get("via") is not None and s.get("via") not in VIA:
            E(f"sources[{i}].via '{s.get('via')}' must be one of {', '.join(sorted(VIA))}")
        if s.get("date") is not None:
            d = as_date(s["date"])
            if not d:
                E(f"sources[{i}].date '{s['date']}' must be YYYY-MM-DD")
            elif audited and (audited - d).days > 14:
                W(f"sources[{i}] '{s.get('name')}' was read on {s['date']}, more than 14 days before the audit date: re-check it or say why")
        if s.get("period") is not None and not PERIOD.match(str(s["period"])):
            E(f"sources[{i}].period '{s['period']}' must be YYYY-MM-DD..YYYY-MM-DD")
        if s.get("url") and credential_param(str(s["url"])):
            E(f"sources[{i}].url carries a credential-like parameter (key=, token=…): remove it, keys never go into the report")
        if len(str(s.get("note", ""))) > 80:
            W(f"sources[{i}].note is {len(s['note'])} characters: keep it short (about 3 words) and put the period in `period`")
    ids = [s.get("id") for s in sources if s.get("id")]
    if len(ids) != len(set(ids)):
        E("sources have duplicate ids")
    for i, k in enumerate(a.get("kpis") or []):
        if k.get("v") is None:
            continue
        v = str(k.get("v", ""))
        if not TOKENS.search(v) and re.search(r"\d", v):
            if not k.get("src"):
                E(f"kpis[{i}] '{k.get('v')}' has a number but no src: name the source it came from")
            elif k["src"] not in names:
                E(f"kpis[{i}].src '{k['src']}' is not in sources")
            elif next((s for s in sources if k["src"] in (s.get("name"), s.get("id"))), {}).get("status") == "no":
                E(f"kpis[{i}] cites '{k['src']}', which is marked as not available")

    for i, q in enumerate(a.get("answers") or []):
        if not q.get("q") or not q.get("a"):
            E(f"answers[{i}] needs q and a (for a skipped question, a = the assumption taken)")

    gl = a.get("glossary") or {}
    for k, v in gl.items():
        if not str(k).strip():
            E("glossary has an empty key: every term needs a word to match")
        if not v.get("g") or not v.get("d"):
            E(f"glossary['{k}'] needs g (short gloss) and d (definition)")
        al = v.get("aliases")
        if al is not None and (not isinstance(al, list) or not all(isinstance(x, str) and x for x in al)):
            E(f"glossary['{k}'].aliases must be a list of words")
    if not gl:
        W("glossary is empty: terms will have no tooltips")

    # core v2: optional blocks
    if a.get("skill") is not None and not isinstance(a.get("skill"), str):
        E("skill must be a string (the plugin name, e.g. \"ux-review\")")
    for k in ("next_audit",):
        if a.get(k) is not None and not as_date(a[k]):
            E(f"{k} '{a[k]}' must be a date YYYY-MM-DD")
    la = a.get("launch")
    if la is not None:
        if not isinstance(la, dict) or not la.get("candidate"):
            E("launch needs candidate (the host being launched); baseline, ready and blockers are optional")
        else:
            if la.get("ready") is not None and not isinstance(la.get("ready"), bool):
                E("launch.ready must be true or false")
            bl = la.get("blockers") or []
            if not isinstance(bl, list) or not all(isinstance(x, str) for x in bl):
                E("launch.blockers must be a list of strings")
            sev4 = [i + 1 for i, o in enumerate(ops) if o.get("sev") == 4]
            fails = [t.get("id") for t in tasks if t.get("out") == "fail"]
            if la.get("ready") is True and (sev4 or fails or bl):
                E(f"launch.ready is true, but blockers remain (severity-4 issues {sev4}, failed tasks {fails}, launch.blockers): set ready to false or fix the data")
            if la.get("ready") is False and not (sev4 or fails or bl):
                W("launch.ready is false but no blockers are listed: name them in launch.blockers")
    for i, pr in enumerate(a.get("prev") or []):
        if not pr.get("t"):
            E(f"prev[{i}].t (the earlier finding) is missing")
        if pr.get("st") not in PREV_ST:
            E(f"prev[{i}].st must be one of {', '.join(sorted(PREV_ST))}")
    dec = a.get("decisions") or []
    dids = []
    for i, dd in enumerate(dec):
        if not dd.get("id") or not dd.get("what"):
            E(f"decisions[{i}] needs id and what")
        else:
            dids.append(dd["id"])
    if dids:
        if len(dids) != len(set(dids)):
            E("decisions have duplicate ids")
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(x) for x in dids) + r")(?![\w-])")
        for i, o in enumerate(ops):
            blob = json.dumps([o, detail.get(str(i + 1), {})], ensure_ascii=False)
            m = rx.search(blob)
            if m:
                W(f"issue #{i + 1} mentions decision {m.group(1)}: the owner already decided it; do not re-propose it")
    for i, at in enumerate(a.get("attachments") or []):
        if not at.get("name"):
            E(f"attachments[{i}].name is missing")
    keys = [o.get("key") for o in ops if o.get("key")]
    if len(keys) != len(set(keys)):
        E("ops[].key must be unique: it identifies an issue between runs")

    # five-second test and persona origin
    for i, en in enumerate(a.get("entry") or []):
        if not en.get("page"):
            E(f"entry[{i}].page is missing")
        for k in ("what", "forMe", "next"):
            if en.get(k) not in CW:
                E(f"entry[{i}].{k} must be y, p, n or null")
    ent = a.get("entry") or []
    if ent and "n" in (ent[0].get("what"), ent[0].get("forMe"), ent[0].get("next")):
        if not any((o.get("sev") or 0) >= 3 for o in ops):
            E(f"entry[0] ({ent[0].get('page')}) fails the five-second test, but no issue has severity 3 or more: add one")
    ps = a.get("persona_src") or []
    for i, x in enumerate(ps):
        if not x.get("a") or not x.get("src"):
            E(f"persona_src[{i}] needs a (attribute) and src (owner, assumption or a source)")
        elif x["src"] not in ("owner", "assumption") and x["src"] not in names:
            W(f"persona_src[{i}].src '{x['src']}' is not owner, assumption or a source name/id")
    if ps and all(x.get("src") == "assumption" for x in ps):
        W("every persona attribute is an assumption: say so in the data section; confidence is lower")
    if a.get("persona") and not ps:
        W("persona_src is missing: say where each persona attribute comes from (owner, a source, or assumption)")
    if a.get("persona") and not (a.get("arrival") or {}).get("query") and not (a.get("arrival") or {}).get("source"):
        W("arrival is missing: how does the persona reach the product (search query, ad, referral)?")
    return err, warn


def main():
    args = [x for x in sys.argv[1:] if x != "--top3"]
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if args[:1] in (["-h"], ["--help"]) else 2
    with open(args[0], encoding="utf-8") as f:
        try:
            a = json.load(f)
        except json.JSONDecodeError as e:
            print(f"[ERROR] not valid JSON: {e}")
            return 1
    err, warn = validate(a)
    for e in err:
        print("[ERROR]", e)
    for w in warn:
        print("[WARN] ", w)
    if "--top3" in sys.argv and isinstance(a, dict):
        print("Top 3 (need plans, alt, rtype, thr, pm): " + "; ".join(f"#{j} ICE {v} {t}" for j, v, t in top3(a)))
    print("OK" if not err else f"{len(err)} error(s)")
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())

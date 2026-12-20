#!/bin/sh
# Repo checks: every build/check script on every example and variant, broken inputs fail,
# walk.py on a local fixture. Usage: sh tests/run_tests.sh  (needs playwright for render/walk:
# . ~/dev/.audit-venv/bin/activate). Not shipped with the plugin.
cd "$(dirname "$0")/.." || exit 2
S=plugins/ux-review/skills/ux-review
T=$(mktemp -d)
pass=0; fail=0
ok() { pass=$((pass+1)); echo "  ok   $1"; }
no() { fail=$((fail+1)); echo "  FAIL $1"; }
PY=${PYTHON:-python3}

$PY tests/make_variant.py $S/assets/example-audit.en.json "$T/in" || exit 2
for f in $S/assets/example-*.json "$T/in/variant-uk-launch.json"; do
  n=$(basename "$f" .json)
  $PY $S/scripts/validate_audit.py "$f" --top3 >"$T/$n.val" 2>&1 && ok "validate $n" || { no "validate $n"; cat "$T/$n.val"; }
  $PY $S/scripts/build_report.py "$f" "$T/$n.html" >/dev/null 2>&1 && ok "build_report $n" || no "build_report $n"
  $PY $S/scripts/build_handoff.py "$f" "$T/$n.md" --json "$T/$n.tasks.json" >/dev/null 2>"$T/$n.err" && ok "build_handoff $n" || no "build_handoff $n"
  $PY $S/scripts/claims.py "$f" --out "$T/$n.claims.md" >/dev/null 2>&1 && ok "claims $n" || no "claims $n"
  if $PY -c "import playwright" 2>/dev/null; then
    $PY $S/scripts/check_report.py "$T/$n.html" --out "$T/check-$n" >"$T/$n.chk" 2>&1 && ok "check_report $n" || { no "check_report $n"; cat "$T/$n.chk"; }
  else echo "  skip check_report (no playwright)"; fi
done

# variant content: launch first, uk plurals, stop excluded, coerced depends, previous + decisions in tasks.json
V="$T/variant-uk-launch"
grep -q "^## Готовність до запуску" "$V.md" && ok "handoff: launch section" || no "handoff: launch section"
[ "$(grep -n '^## ' "$V.md" | head -1 | cut -d: -f2-)" = "## Готовність до запуску" ] && ok "handoff: launch is the first section" || no "handoff: launch first"
grep -q "3 кроки\|4 кроки" "$V.md" && ! grep -q "[234] кроків" "$V.md" && ok "handoff: uk plurals" || no "handoff: uk plurals"
grep -q "1 / 4 (+1 зупинена)" "$V.md" && ok "handoff: stop excluded from denominator" || no "handoff: stop excluded ($(grep 'без труднощів' "$V.md"))"
grep -q "UX01" "$T/variant-uk-launch.err" && ok "handoff: int depends coerced with a warning" || no "handoff: int depends warning"
$PY - "$V.tasks.json" <<'PYEOF' && ok "tasks.json shared shape" || no "tasks.json shared shape"
import json, sys
d = json.load(open(sys.argv[1]))
assert d["skill"] == "ux-review" and d["version"] and "launch" in d and "previous" in d
t = d["tasks"][0]
for k in ("id", "title", "priority", "ice", "severity", "type", "owner", "depends_on", "steps", "accept", "verify", "evidence"):
    assert k in t, k
assert any(x["depends_on"] == ["UX01"] for x in d["tasks"])
PYEOF
grep -q '"launch"' "$V.html" && ok "report embeds launch" || no "report embeds launch"

# broken inputs must fail
for b in "$T"/in/broken-*.json; do
  n=$(basename "$b" .json)
  if $PY $S/scripts/validate_audit.py "$b" >"$T/b.out" 2>&1; then no "$n should fail"; else
    grep -q "Traceback" "$T/b.out" && { no "$n: traceback"; cat "$T/b.out"; } || ok "$n fails cleanly"; fi
  if $PY $S/scripts/build_report.py "$b" "$T/x.html" >/dev/null 2>&1; then no "$n should not build"; else ok "$n not built"; fi
done
# lang never reaches the markup unescaped, even with --force
$PY $S/scripts/build_report.py "$T/in/broken-lang-xss.json" "$T/xss.html" --force >/dev/null 2>&1
grep -q '<html lang="en"' "$T/xss.html" && ! grep -q '<html lang="\\"' "$T/xss.html" && ok "lang allowlisted in <html lang>" || no "lang reaches <html lang>"
$PY $S/scripts/build_handoff.py "$T/in/broken-depends-range.json" "$T/dr.md" --force >/dev/null 2>"$T/dr.err" && grep -q "99 is not another issue" "$T/dr.err" \
  && ok "handoff --force drops out-of-range depends" || no "handoff out-of-range depends"
echo '{"lang":' >"$T/bad.json"
$PY $S/scripts/validate_audit.py "$T/bad.json" >/dev/null 2>&1 && no "invalid JSON should fail" || ok "invalid JSON fails"

# example handoff in the repo is current
$PY $S/scripts/build_handoff.py $S/assets/example-audit.en.json "$T/ex.md" >/dev/null 2>&1
cmp -s "$T/ex.md" $S/assets/example-handoff.en.md && ok "example-handoff.en.md is current" || no "example-handoff.en.md is stale"
$PY - $S <<'PYEOF' && ok "template embeds the current example" || no "template embed is stale"
import json, re, sys
s = sys.argv[1]
t = open(f"{s}/assets/report-template.html", encoding="utf-8").read()
m = re.search(r'id="audit">\n?(.*?)\n?</script>', t, re.S)
assert json.loads(m.group(1).replace("<\\/", "</")) == json.load(open(f"{s}/assets/example-audit.en.json", encoding="utf-8"))
PYEOF

# "<!--" or "</script>" in audit text keeps the embedded JSON valid and inert
$PY - $S <<'PYEOF' && ok "embedded JSON survives <!-- and </script> in text" || no "embedded JSON breaks on <!--"
import json, re, sys
sys.path.insert(0, sys.argv[1] + "/scripts")
from build_report import build
a = json.load(open(sys.argv[1] + "/assets/example-audit.en.json", encoding="utf-8"))
a["title"] = "Fix <!-- this --> and </script><script>alert(1)</script>"
page = build(a, open(sys.argv[1] + "/assets/report-template.html", encoding="utf-8").read())
blk = re.search(r'<script type="application/json" id="audit">\n?(.*?)\n?</script>', page, re.S).group(1)
assert json.loads(blk)["title"] == a["title"] and "<!--" not in blk and "</" not in blk
PYEOF

# rendered page: "(+N stopped)" only on the completion KPI; an empty glossary key does not hang the page
if $PY -c "import playwright" 2>/dev/null; then
  $PY $S/scripts/build_report.py "$T/in/variant-kpi-tasks.json" "$T/kpi.html" >/dev/null 2>&1
  $PY $S/scripts/build_report.py "$T/in/broken-glossary-empty-key.json" "$T/gl.html" --force >/dev/null 2>&1
  $PY - "$T/kpi.html" "$T/gl.html" <<'PYEOF' && ok "report: stopped suffix on the completion KPI only; empty glossary key renders" || no "report KPI suffix / empty glossary key"
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b = pw.chromium.launch()
    try:
        p = b.new_page()
        p.set_default_timeout(15000)
        p.goto("file://" + sys.argv[1])
        k = p.eval_on_selector_all("#kpis .kpi .num", "e => e.map(x => x.innerText)")
        assert "зупинена" in k[0] and "зупинена" not in k[1], k
        p.goto("file://" + sys.argv[2])
        assert p.evaluate("document.querySelectorAll('#kpis .kpi').length") > 0
        assert p.evaluate("document.querySelectorAll('button.t').length") > 0, "glossary terms not wrapped"
    finally:
        b.close()
PYEOF
fi

# walk.py on a local fixture (bundled Chromium only)
if $PY -c "import playwright" 2>/dev/null; then
  PORT=$($PY -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])")
  $PY -m http.server "$PORT" --bind 127.0.0.1 --directory tests/fixture-site >"$T/server.log" 2>&1 &
  SRV=$!
  sleep 1
  $PY $S/scripts/walk.py "http://127.0.0.1:$PORT/" "http://127.0.0.1:$PORT/uk.html" --out "$T/walk" --pause 0 --tabs 8 >"$T/walk.log" 2>&1 \
    && ok "walk.py runs" || { no "walk.py runs"; cat "$T/walk.log"; }
  $PY $S/scripts/walk.py "http://127.0.0.1:$PORT/wall.html" --out "$T/wall" --pause 0 --tabs 0 --widths 1280 >"$T/wall.log" 2>&1
  $PY - "$T/wall" <<'PYEOF' && ok "walk.py passes raw HTML to the challenge check (script-only marker)" || { no "walk.py challenge from raw HTML"; cat "$T/wall.log"; }
import json, os, sys
idx = json.load(open(os.path.join(sys.argv[1], "index.json")))
assert idx and "_cf_chl_opt" in (idx[0]["challenge"] or ""), idx
PYEOF
  kill $SRV 2>/dev/null; wait $SRV 2>/dev/null
  $PY - "$T/walk" "$T/server.log" <<'PYEOF' && ok "walk.py guards (no submit, no navigation, popup closed, WebSocket, port-proof host block, offline Tab pass and reject click, delayed fetch after reject, consent-only reject)" || no "walk.py guards"
import json, os, sys
d, srv = sys.argv[1], open(sys.argv[2]).read()
# the server never saw a submitted form, a navigation away, a popup, a focus-handler request or a WebSocket
for bad in ("/search", "/away.html", "/focus-nav.html", "/popup.html", "/focus-ping", "/consent-ping", "/late-ping", "/ws"):
    assert bad not in srv, f"server got {bad}:\n{srv}"
req = json.load(open(os.path.join(d, "requests.json")))
kinds = {r["method"] for r in req}
assert {"SUBMIT", "NAV", "POPUP", "WS"} <= kinds, kinds
sub = " ".join(r["why"] for r in req if r["method"] == "SUBMIT")
assert "form.submit()" in sub and "form.requestSubmit()" in sub and "submit event" in sub, sub
assert any(r["method"] == "NAV" and "/away.html" in r["url"] for r in req), "consent reload not blocked"
assert any("google-analytics.com:8080" in r["url"] and r["why"].startswith("analytics") for r in req), "port bypassed the blocklist"
idx = json.load(open(os.path.join(d, "index.json")))
desk = json.load(open([x for x in idx if x["width"] == 1280 and not x["url"].endswith("uk.html")][0]["files"][0]))
assert "#cookie" in desk["cookie_reject"] and "decline" in desk["cookie_reject"], desk["cookie_reject"]
assert desk["final_url"].endswith("/") and desk["guard"], desk["final_url"]
sys.path.insert(0, "plugins/ux-review/skills/ux-review/scripts")
from walk import host_rule
assert host_rule("https://www.google-analytics.com:443/x", []) == "analytics"
assert host_rule("https://user@formspree.io:8443/f/x", []) == "form"
assert host_rule("https://www.facebook.com/tr?id=1", []) == "analytics" and host_rule("https://www.facebook.com/page", []) is None
assert host_rule("https://forms.example.com:9000/x", ["example.com:9000"]) == "blocked by --block"
assert host_rule("https://notformspree.io/x", []) is None
PYEOF
  $PY - "$T/walk" <<'PYEOF' && ok "walk.py output (fold, forms, cookies, blocking, tab log, shortcodes, lang)" || no "walk.py output"
import json, os, sys
d = sys.argv[1]
idx = json.load(open(os.path.join(d, "index.json")))
assert len(idx) == 4, idx
home = [x for x in idx if not x["url"].endswith("uk.html")]
assert {x["width"] for x in home} == {1280, 390}
desk = json.load(open([f for f in home if f["width"] == 1280][0]["files"][0]))
assert desk["cookie_reject"], "cookie banner not rejected"
assert desk["fold"]["headings"] == ["Shipping labels for small shops"], desk["fold"]
assert "Get a quote" in desk["fold"]["buttons"] + desk["fold"]["links"]
f = desk["forms"][0]
assert f["action"].startswith("https://formspree.io") and f["method"] == "post"
em = [x for x in f["fields"] if x["name"] == "email"][0]
assert em["label"] == "Email" and em["required"] and em["autocomplete"] == "email"
assert [x for x in f["fields"] if x["name"] == "mode" and x["checked"]], "pre-selected radio not recorded"
assert desk["shortcodes"] == ['[contact-form-7 id="12" title="Quote"]'], desk["shortcodes"]
assert len(desk["tab_log"]) == 8 and desk["tab_log"][0]["tag"] == "a"
req = json.load(open(os.path.join(d, "requests.json")))
posts = [r for r in req if r["method"] == "POST"]
assert any("/api/track" in r["url"] for r in posts) and any("formspree.io" in r["url"] for r in posts), posts
assert any("googletagmanager" in r["url"] and r["why"].startswith("analytics") for r in req)
assert any("calendly" in r["url"] and r["why"].startswith("scheduler") for r in req)
uk = [x for x in idx if x["url"].endswith("uk.html") and x["width"] == 1280][0]
assert uk["lang_mismatch"], "uk page with Russian text not flagged"
phone = json.load(open([f for f in home if f["width"] == 390][0]["files"][0]))
assert "tab_log" not in phone and phone["viewport"] == 390
for x in idx:
    assert all(os.path.exists(p) for p in x["files"])
PYEOF
  pgrep -f "$T/walk" >/dev/null && no "browser left running" || ok "no browser left running"
  $PY - "$T/oldpw" <<'PYEOF' && ok "walk.py exits 2 on a Playwright without route_web_socket" || no "walk.py old Playwright"
import sys
sys.path.insert(0, "plugins/ux-review/skills/ux-review/scripts")
from playwright.sync_api import BrowserContext
import walk
del BrowserContext.route_web_socket
assert walk.main(["http://127.0.0.1:9/", "--out", sys.argv[1]]) == 2
PYEOF
else
  echo "  skip walk.py (no playwright)"
fi

# a check plan (nothing walked) must not claim that tasks were stopped at a submit
$PY - "$S/assets/example-audit.en.json" "$T/plan.json" <<'EOF'
import json, sys
a = json.load(open(sys.argv[1]))
for t in a["tasks"]:
    t["out"] = "stop"
    for s in t["steps"]:
        s.update(f=None, k=None, see=None, rec=None)
json.dump(a, open(sys.argv[2], "w"))
EOF
$PY $S/scripts/build_handoff.py "$T/plan.json" "$T/plan.md" >/dev/null 2>&1
grep -q "not walked" "$T/plan.md" && ! grep -q "stopped at submit" "$T/plan.md" && ok "handoff: check plan says not walked" || no "handoff: check plan label"

# a check plan with launch: null lens scores, no {health}, verdict "cannot confirm ready"
$PY - "$T/plan.json" "$T/plan-launch.json" "$T/plan-bad.json" <<'EOF2'
import json, sys
a = json.load(open(sys.argv[1]))
for l in a["lenses"]:
    l["s"] = None
a["kpis"] = [k for k in a["kpis"] if "{health}" not in str(k.get("v"))]
a["launch"] = {"candidate": "new.example.com", "baseline": "www.example.com", "ready": False,
               "blockers": ["Not verified: the host could not be opened"]}
json.dump(a, open(sys.argv[2], "w"))
a["launch"]["ready"] = True
a["kpis"].append({"v": "{health}/100", "l": "UX health"})
json.dump(a, open(sys.argv[3], "w"))
EOF2
$PY $S/scripts/validate_audit.py "$T/plan-launch.json" >"$T/pl.val" 2>&1 && ok "validate: null lens scores accepted" || { no "validate: null lens scores"; cat "$T/pl.val"; }
$PY $S/scripts/validate_audit.py "$T/plan-bad.json" >"$T/pb.val" 2>&1
grep -q "no lens has a score, so {health}" "$T/pb.val" && grep -q "launch.ready is true, but no lens has a score" "$T/pb.val" && ok "validate: unscored audit cannot use {health} or be ready" || { no "validate: unscored checks"; cat "$T/pb.val"; }
$PY - "$S/assets/example-audit.en.json" "$T/mixed.json" "$T/short.json" <<'EOF2'
import json, sys
a = json.load(open(sys.argv[1]))
for l in a["lenses"][1:]:
    l["s"] = None
a["text"]["headline"] = "UX health is {health}/100"
a["launch"] = {"candidate": "new.example.com", "ready": True, "blockers": []}
json.dump(a, open(sys.argv[2], "w"))
a = json.load(open(sys.argv[1]))
a["lenses"] = a["lenses"][:-1]
a["text"]["headline"] = "UX health is {health}/100"
json.dump(a, open(sys.argv[3], "w"))
EOF2
$PY $S/scripts/validate_audit.py "$T/mixed.json" >"$T/mx.val" 2>&1
grep -q "lenses without a score.*{health} has no value: leave it out of text" "$T/mx.val" && grep -q "launch.ready is true, but lenses without a score" "$T/mx.val" && ok "validate: partly scored audit cannot use {health} or be ready" || { no "validate: partly scored"; cat "$T/mx.val"; }
$PY $S/scripts/validate_audit.py "$T/short.json" 2>&1 | grep -q "only 9 of 10 lenses are scored, so {health}" && ok "validate: a missing lens blocks {health}" || no "validate: missing lens"
$PY $S/scripts/build_handoff.py "$T/plan-launch.json" "$T/pl.md" >/dev/null 2>&1
grep -q "worst friction not tested" "$T/pl.md" && ! grep -q "worst friction 0/3" "$T/pl.md" && ok "handoff: unwalked task friction is not tested" || no "handoff: unwalked friction"
grep -q "cannot confirm ready" "$T/pl.md" && ok "handoff: unscored launch says cannot confirm ready" || no "handoff: cannot confirm ready"
$PY $S/scripts/build_report.py "$T/plan-launch.json" "$T/pl.html" >/dev/null 2>&1 && ok "build_report: null lens scores" || no "build_report: null lens scores"
if $PY -c "import playwright" 2>/dev/null; then
  $PY - "$T/pl.html" <<'EOF2' && ok "report: cannot confirm ready, lenses show a dash" || no "report: unscored render"
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + sys.argv[1])
    vd = pg.inner_text("#launch"); dashes = pg.locator("#lensList .lens b").all_inner_texts()
    b.close()
assert not errs, errs
assert "Cannot confirm ready" in vd, vd
assert dashes and all(d == "—" for d in dashes), dashes
EOF2
fi

# hook: validates an audit.json write, silent for other files, never fails
H=plugins/ux-review/hooks/validate_on_write.py
cp $S/assets/example-audit.en.json "$T/audit.json"
out=$(printf '{"tool_input":{"file_path":"%s"}}' "$T/audit.json" | CLAUDE_PLUGIN_ROOT=plugins/ux-review $PY $H); rc=$?
[ $rc -eq 0 ] && echo "$out" | grep -q "no errors" && ok "hook validates audit.json" || no "hook ($out)"
out=$(printf '{"tool_input":{"file_path":"%s"}}' "$T/x.html" | CLAUDE_PLUGIN_ROOT=plugins/ux-review $PY $H)
[ -z "$out" ] && ok "hook silent on other files" || no "hook not silent"

rm -rf "$T"
echo
echo "$pass passed, $fail failed"
[ $fail -eq 0 ]

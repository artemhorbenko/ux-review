#!/usr/bin/env python3
"""Save evidence of a UX walk: what each page shows at desktop and phone width.

Usage:
  python walk.py URL [URL ...] [--out walk] [--widths 1280,390] [--reject SELECTOR]
                 [--block HOST] [--tabs 25] [--full] [--storage-state state.json]

For every URL and width it writes, into --out:
  <page>-<width>.json  status, final URL, title, <html lang>, bot-wall check, headings, links,
                       the first screen ("fold": headings, buttons, links and fields visible
                       without scrolling), forms with their fields (label, type, required,
                       autocomplete, inputmode), raw shortcodes in the text, a script-language
                       signal, and at desktop width a keyboard Tab log (focus order, visible focus)
  <page>-<width>.txt   the visible page text (for the fact-checker and for greps)
  <page>-<width>.png   the first screen (whole page with --full)
  requests.json        every request, navigation, popup, WebSocket and form submit it blocked
  index.json           one line per page and width

Never sends anything (defense in depth; the host blocklist is the last layer, not the guard):
  - every request that is not GET/HEAD is aborted and logged;
  - an init script that runs before the page's own scripts cancels every `submit` event and
    replaces HTMLFormElement.prototype.submit / requestSubmit, so even a GET form never submits
    (attempts are logged);
  - once the first page's DOM is loaded (before images and the load event finish), every
    top-level navigation is aborted and logged (a script or a focus handler that sends the browser
    elsewhere); popups are closed at once and logged;
  - routing is on the browser context, so popups and iframes are covered too; service workers are
    blocked (they could bypass routing) and WebSockets never reach their server (a local stub
    answers; Playwright 1.48+ is required for that, an older one makes walk.py exit 2);
  - the cookie-reject click and the keyboard Tab pass run with navigation blocked and the context
    offline, so click and focus/blur handlers cannot navigate or fire requests; from the reject
    click until the page closes, script-initiated requests (fetch, XHR, beacons, EventSource,
    "other") are aborted too, so a handler that fires a GET later (a timer) is stopped as well;
    images, styles, fonts and scripts still load so the screenshot stays complete;
  - analytics, form backends (formspree, getform, basin, HubSpot forms…), schedulers (Calendly,
    Chili Piper…) and error reporters are blocked by host name (ports do not bypass it).
Non-essential cookies are rejected by clicking --reject (repeatable), a known consent-platform
button (OneTrust, Cookiebot, CookieYes, Complianz, Usercentrics, iubenda…) or a "Reject all" /
"Decline" / "Відхилити"… button, but only inside a consent container (a known banner id/class, an
element whose id/class names cookies or consent, or a dialog that talks about cookies) and never a
submit button of a form. Uses Playwright's bundled Chromium only (never an installed Chrome) with a
regular desktop Chrome user agent, and always closes the browser.
Residual risk: a page can still fire GET requests on its own while loading (that is what loading
is); a GET to a tracking host that is not on the blocklist reaches it.

Needs: pip install playwright && playwright install chromium
Exit codes: 0 done, 1 a page failed to load, 2 could not run.
"""
import argparse
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from site_facts import CHROME_UA, detect_challenge, lang_signal  # noqa: E402

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36")

BLOCK_HOSTS = {
    "analytics": ["google-analytics.com", "analytics.google.com", "googletagmanager.com", "doubleclick.net",
                  "googleadservices.com", "connect.facebook.net", "facebook.com/tr", "clarity.ms", "hotjar.com",
                  "hotjar.io", "segment.io", "segment.com", "mixpanel.com", "amplitude.com", "posthog.com",
                  "plausible.io", "matomo.cloud", "snap.licdn.com", "px.ads.linkedin.com", "bat.bing.com",
                  "analytics.tiktok.com", "mc.yandex.ru", "fullstory.com", "heap.io", "heapanalytics.com"],
    "form": ["formspree.io", "getform.io", "usebasin.com", "basin.dev", "forms.hsforms.com", "api.hsforms.com",
             "forms.hubspot.com", "submit.jotform.com", "api.typeform.com", "formsubmit.co", "web3forms.com",
             "formkeep.com", "api.web3forms.com"],
    "scheduler": ["calendly.com", "chilipiper.com", "savvycal.com", "cal.com", "meetings.hubspot.com"],
    "errors": ["sentry.io", "ingest.sentry.io", "bugsnag.com", "rollbar.com", "logrocket.io", "datadoghq-browser-agent"],
}

# Known consent-platform reject buttons: specific to the banner, safe to click.
REJECT_CMP = [
    "#onetrust-reject-all-handler", "#CybotCookiebotDialogBodyButtonDecline", ".cky-btn-reject",
    "[data-cookiefirst-action='reject']", ".cmplz-deny", "#cookie_action_close_header_reject",
    ".cc-deny", "[data-testid='uc-deny-all-button']", "button.iubenda-cs-reject-btn",
]
# Button words, matched only inside a consent container (see FIND_REJECT).
REJECT_WORDS = ["reject all", "reject", "decline", "only necessary", "necessary only", "deny",
                "відхилити", "лише необхідні", "тільки необхідні", "отклонить", "alle ablehnen", "ablehnen",
                "refuser", "tout refuser", "rechazar"]
CONSENT_BOXES = [
    "#onetrust-banner-sdk", "#onetrust-consent-sdk", "#CybotCookiebotDialog", ".cky-consent-container",
    "#cookie-law-info-bar", ".cmplz-cookiebanner", ".cc-window", "#usercentrics-root", "#iubenda-cs-banner",
    "#cookie-notice", "#cookiebanner", "#cookie-banner", ".cookie-banner", "#gdpr-cookie-notice", "#didomi-host",
    "#qc-cmp2-container", ".fc-consent-root", "#truste-consent-track", "#cmpbox",
    "[id*=cookie i]", "[class*=cookie i]", "[id*=consent i]", "[class*=consent i]", "[aria-label*=cookie i]",
    "[aria-label*=consent i]",
]

# Marks the reject button of a visible consent container, or returns null. Never a form's submit button.
FIND_REJECT = r"""([boxes, words]) => {
  const RX = /cookie|consent|gdpr|privacy|datenschutz|confidentialit|кукі|куки|файли cookie|згод|соглас|конфіденц/i;
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const set = new Set();
  for (const s of boxes) { try { document.querySelectorAll(s).forEach(e => set.add(e)); } catch (e) {} }
  document.querySelectorAll('[role=dialog],[role=alertdialog],[aria-modal=true]').forEach(e => set.add(e));
  for (const box of set) {
    if (box === document.body || box === document.documentElement || !vis(box)) continue;
    if (!RX.test((box.innerText || '') + ' ' + (box.id || '') + ' ' + (box.getAttribute('class') || ''))) continue;
    for (const b of box.querySelectorAll('button,[role=button],input[type=button]')) {
      if (!vis(b)) continue;
      if (b.form && (b.type || '').toLowerCase() !== 'button') continue;  // a submit button of a form: never
      const t = (b.innerText || b.value || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
      if (t && t.length < 40 && words.some(w => t.includes(w))) {
        b.setAttribute('data-ux-walk-reject', '1');
        return {text: t, box: box.id ? '#' + box.id : (box.getAttribute('class') || box.getAttribute('role') || box.tagName).slice(0, 60)};
      }
    }
  }
  return null;
}"""

# Runs before any page script in every frame: no form can submit, whatever the page or a click does.
NO_SUBMIT = r"""(() => {
  const report = (kind, d) => { try { if (window.__uxWalkLog) window.__uxWalkLog(kind, String(d || '').slice(0, 200)); } catch (e) {} };
  const of = f => f ? (f.getAttribute('action') || f.id || f.name || '') : '';
  window.addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation(); report('submit event', of(e.target)); }, true);
  const P = HTMLFormElement.prototype;
  Object.defineProperty(P, 'submit', {value: function () { report('form.submit()', of(this)); }, writable: false, configurable: false});
  Object.defineProperty(P, 'requestSubmit', {value: function () { report('form.requestSubmit()', of(this)); }, writable: false, configurable: false});
  window.open = function (u) { report('window.open()', u); return null; };  // popups: also closed by the context
})();"""

SHORTCODE = re.compile(r"\[[a-z_][a-z0-9_-]*(?:\s[^\]]*)?\]")

# Runs in the page; returns headings, links, fold, forms and a few page facts.
PROBE = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity !== 0; };
  const txt = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 160);
  const name = e => txt(e) || e.getAttribute('aria-label') || e.getAttribute('title') || e.value ||
    (e.querySelector('img[alt]') ? e.querySelector('img[alt]').alt : '') || '';
  const labelOf = f => {
    if (f.labels && f.labels.length) return txt(f.labels[0]);
    const by = f.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(i => document.getElementById(i)).filter(Boolean).map(txt).join(' ');
    return f.getAttribute('aria-label') || '';
  };
  const H = innerHeight;
  const inFold = e => { const r = e.getBoundingClientRect(); return vis(e) && r.top < H && r.bottom > 0; };
  const headings = [...document.querySelectorAll('h1,h2,h3')].filter(vis).map(h => ({level: +h.tagName[1], text: txt(h)}));
  const links = [...document.querySelectorAll('a[href]')].filter(vis).slice(0, 300).map(a => ({text: name(a).slice(0, 80), href: a.href}));
  const fold = {
    headings: [...document.querySelectorAll('h1,h2,h3')].filter(inFold).map(txt),
    buttons: [...document.querySelectorAll('button,[role=button],input[type=submit],a.button,a.btn,a[class*=button],a[class*=btn]')].filter(inFold).map(name).filter(Boolean).slice(0, 20),
    links: [...document.querySelectorAll('a[href]')].filter(inFold).map(name).filter(Boolean).slice(0, 40),
    fields: [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(inFold).length,
  };
  const forms = [...document.querySelectorAll('form')].map(f => ({
    id: f.id || '', action: f.getAttribute('action') || '', method: (f.getAttribute('method') || 'get').toLowerCase(),
    visible: vis(f),
    fields: [...f.querySelectorAll('input:not([type=hidden]),select,textarea')].map(x => ({
      tag: x.tagName.toLowerCase(), type: x.type || '', name: x.name || '', label: labelOf(x),
      placeholder: x.getAttribute('placeholder') || '', required: x.required || x.getAttribute('aria-required') === 'true',
      autocomplete: x.getAttribute('autocomplete') || '', inputmode: x.getAttribute('inputmode') || '',
      checked: (x.type === 'radio' || x.type === 'checkbox') ? x.checked : undefined,
      selected: x.tagName === 'SELECT' ? (x.options[x.selectedIndex] || {}).text || '' : undefined,
      visible: vis(x),
    })),
    submit: [...f.querySelectorAll('button,input[type=submit]')].map(name).filter(Boolean),
  }));
  const loose = [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(x => !x.form).length;
  return {
    title: document.title, lang: document.documentElement.lang || '', canonical: (document.querySelector('link[rel=canonical]') || {}).href || '',
    hreflang: [...document.querySelectorAll('link[rel=alternate][hreflang]')].map(l => ({lang: l.hreflang, href: l.href})),
    headings, links, fold, forms, fieldsOutsideForms: loose,
    tel: [...document.querySelectorAll('a[href^="tel:"],a[href^="mailto:"]')].map(a => a.getAttribute('href')).slice(0, 20),
    scrollWidth: document.documentElement.scrollWidth, viewport: innerWidth,
    text: document.body ? document.body.innerText : '',
  };
}"""

FOCUSED = r"""() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const s = getComputedStyle(e), r = e.getBoundingClientRect();
  const ring = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || (s.boxShadow && s.boxShadow !== 'none');
  return {tag: e.tagName.toLowerCase(), name: ((e.innerText || '').replace(/\s+/g, ' ').trim() || e.getAttribute('aria-label') || e.getAttribute('title') || e.name || e.id || '').slice(0, 80),
          href: e.getAttribute('href') || '', role: e.getAttribute('role') || '', visibleFocus: !!ring,
          onScreen: r.bottom > 0 && r.top < innerHeight && r.width > 0};
}"""


def slug(url):
    p = urlparse(url)
    s = (p.netloc + p.path).strip("/") or "page"
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")
    return (s[:80] or "page") + (("-" + re.sub(r"[^A-Za-z0-9]+", "", p.query)[:20]) if p.query else "")


def _bare(h):
    h = h.lower().strip().strip(".")
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def host_rule(url, extra):
    """Why a request URL must be blocked, or None. Matches the host name (no port, no user info)."""
    u = urlparse(url.lower())
    host = (u.hostname or "").strip(".")
    path = u.path or "/"
    for kind, hosts in BLOCK_HOSTS.items():
        for h in hosts:
            hh, _, hp = h.partition("/")
            if (host == hh or host.endswith("." + hh)) and (not hp or path.startswith("/" + hp)):
                return kind
    for h in extra:
        h = _bare(h)
        if h and (host == h or host.endswith("." + h)):
            return "blocked by --block"
    return None


def reject_cookies(page, selectors):
    """Click the consent banner's reject button: --reject, a known CMP button, else a reject word
    inside a consent container. Returns what was clicked, or None."""
    for sel in selectors + REJECT_CMP:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=2000)
                page.wait_for_timeout(300)
                return sel
        except Exception:
            continue
    try:
        hit = page.evaluate(FIND_REJECT, [CONSENT_BOXES, REJECT_WORDS])
        if hit:
            page.locator("[data-ux-walk-reject]").first.click(timeout=2000)
            page.wait_for_timeout(300)
            return f"{hit['box']} → \"{hit['text']}\""
    except Exception:
        pass
    return None


def tab_log(page, n):
    out = []
    # start from the top of the document without clicking anything (a click could follow a link)
    page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); window.scrollTo(0, 0); }")
    lead = 0
    for i in range(n):
        page.keyboard.press("Tab")
        f = page.evaluate(FOCUSED)
        if f is None and not out and lead < 2:  # the first Tab may only focus the document
            lead += 1
            page.keyboard.press("Tab")
            f = page.evaluate(FOCUSED)
        if f is None:
            out.append({"i": i + 1, "tag": "body", "name": "(focus left the page or is on body)"})
            continue
        f["i"] = i + 1
        out.append(f)
    return out


# Requests a page's scripts issue themselves (not the document's own subresources).
SCRIPT_REQUESTS = ("fetch", "xhr", "ping", "eventsource", "websocket", "other")


class Guard:
    """One per browser context: routing, navigation, popup, WebSocket and submit blocking, and the log."""

    def __init__(self, ctx, a, log):
        self.ctx, self.a, self.log = ctx, a, log
        self.own, self.opening, self.armed = [], False, False
        self.interacted = False  # after the first click: script requests (fetch/XHR/beacon) are aborted
        self.url, self.width, self.cur = None, None, []
        ctx.add_init_script(NO_SUBMIT)
        ctx.expose_binding("__uxWalkLog", self.on_submit)
        ctx.route("**/*", self.on_route)
        ctx.route_web_socket(re.compile(".*"), self.on_ws)  # main() refuses a Playwright without it
        ctx.on("page", self.on_page)

    def record(self, method, url, why):
        entry = {"page": self.url, "width": self.width, "method": method, "url": str(url)[:300], "why": why}
        self.log.append(entry)
        self.cur.append(entry)
        return entry

    def open(self, url, width):
        self.url, self.width, self.cur, self.armed = url, width, [], False
        self.interacted = False
        self.opening = True
        try:
            page = self.ctx.new_page()
        finally:
            self.opening = False
        self.own.append(page)
        return page

    def on_page(self, page):
        if self.opening or page in self.own:
            return
        self.record("POPUP", page.url, "popup closed")
        try:
            page.close()
        except Exception:
            pass

    def on_submit(self, source, kind, detail=""):
        if kind == "window.open()":
            self.record("POPUP", detail, "window.open() blocked")
        else:
            self.record("SUBMIT", detail, f"{kind} cancelled (never submit)")

    def on_ws(self, ws):
        # Routed and never connected to the server: the page talks to a local stub, nothing leaves.
        # Do not call ws.close() here: in a sync handler it hangs forever on Playwright 1.58.
        self.record("WS", ws.url, "WebSocket blocked")

    def on_route(self, route):
        req = route.request
        why = None
        if req.is_navigation_request():
            try:
                frame = req.frame
            except Exception:  # issued before its frame exists: a new window (popup)
                frame = None
            if frame is None:
                why = "popup navigation blocked"
            elif frame.parent_frame is None:
                if frame.page not in self.own:
                    why = "popup navigation blocked"
                elif self.armed:
                    why = "navigation blocked (only the first load is allowed)"
        if not why and req.method not in ("GET", "HEAD"):
            why = f"{req.method} blocked (never submit)"
        if not why and self.interacted and req.resource_type in SCRIPT_REQUESTS:
            why = f"{req.resource_type} after an interaction blocked"
        if not why:
            kind = host_rule(req.url, self.a.block)
            if kind:
                why = f"{kind} blocked"
        if why:
            self.record(req.method if "navigation" not in why else "NAV", req.url, why)
            if why.startswith("navigation"):
                # an aborted main-frame navigation shows an error page; a 204 keeps the current page
                return route.fulfill(status=204, body="")
            return route.abort()
        return route.continue_()


def walk_one(guard, url, width, a):
    page = guard.open(url, width)
    res = {"url": url, "width": width}
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=a.timeout * 1000)
        guard.armed = True  # from here on the page may not leave this URL (also while it finishes loading)
        try:
            page.wait_for_load_state("load", timeout=a.timeout * 1000)
        except Exception:
            pass
        res["status"] = resp.status if resp else None
        res["final_url"] = page.url
        # the reject click runs site handlers that may fetch or beacon: the context is offline meanwhile
        guard.interacted = True  # until the page closes: a delayed handler cannot fetch either
        guard.ctx.set_offline(True)
        try:
            res["cookie_reject"] = reject_cookies(page, a.reject)
        finally:
            guard.ctx.set_offline(False)
        page.evaluate("scrollTo(0,0)")
        page.wait_for_timeout(300)
        p = page.evaluate(PROBE)
        text = p.pop("text") or ""
        res.update(p)
        try:
            raw = page.content()  # raw HTML: challenge markup sits in attributes and scripts, not in innerText
        except Exception:
            raw = text
        ch = detect_challenge(res["status"] or 0, p.get("title"), raw, len(text))
        stop, note = ch if isinstance(ch, tuple) else (ch, None)  # core v2: (stop reason, warning)
        res["challenge"] = stop
        if note:
            res["challenge_warning"] = note
        res["lang_signal"] = {"text": lang_signal(text), "title": lang_signal(p.get("title") or "")}
        res["shortcodes"] = sorted(set(SHORTCODE.findall(text)))[:30]
        declared, guess = (p.get("lang") or "")[:2].lower(), res["lang_signal"]["text"]["guess"]
        if declared and guess and ((declared in ("uk", "ru") and guess not in (declared, "cyrillic")) or
                                   (declared not in ("uk", "ru", "be", "bg", "sr", "mk", "kk") and guess != "latin")):
            res["lang_mismatch"] = f"<html lang={p.get('lang')}> but the text looks {guess}"
        res["sideways_scroll"] = p["scrollWidth"] > p["viewport"] + 1
        base = os.path.join(a.out, f"{slug(url)}-{width}")
        with open(base + ".txt", "w", encoding="utf-8") as f:
            f.write(text)
        page.screenshot(path=base + ".png", full_page=a.full)
        if width >= 1000 and a.tabs:
            # focus/blur handlers may navigate or fetch: navigation is blocked (armed) and the context is offline
            guard.ctx.set_offline(True)
            try:
                res["tab_log"] = tab_log(page, a.tabs)
            except Exception as e:  # a dialog, a closed page…
                res["tab_log_error"] = str(e).splitlines()[0][:200]
            finally:
                guard.ctx.set_offline(False)
        res["posts_blocked"] = [x for x in guard.cur if x["method"] not in ("GET", "HEAD", "NAV", "POPUP", "SUBMIT", "WS")]
        res["guard"] = [x for x in guard.cur if x["method"] in ("NAV", "POPUP", "SUBMIT", "WS")]
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        res["files"] = [base + ".json", base + ".txt", base + ".png"]
    except Exception as e:
        res["error"] = str(e).splitlines()[0][:300]
    finally:
        guard.armed = False
        page.close()
        guard.interacted = False
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--out", default="walk")
    ap.add_argument("--widths", default="1280,390", help="comma-separated viewport widths (default 1280,390)")
    ap.add_argument("--reject", action="append", default=[], help="CSS selector of the cookie banner's reject button (repeatable)")
    ap.add_argument("--block", action="append", default=[], help="extra host to block, e.g. the form's action host (repeatable)")
    ap.add_argument("--tabs", type=int, default=25, help="Tab presses for the keyboard log at desktop width (0 = skip)")
    ap.add_argument("--full", action="store_true", help="full-page screenshots instead of the first screen")
    ap.add_argument("--storage-state", help="Playwright storage state JSON (a logged-in test account the owner gave you)")
    ap.add_argument("--timeout", type=int, default=30, help="seconds per page load")
    ap.add_argument("--pause", type=float, default=1.0, help="seconds between pages (politeness; default 1)")
    a = ap.parse_args(argv)
    try:
        widths = [int(w) for w in a.widths.split(",") if w.strip()]
    except ValueError:
        print("--widths must be numbers, e.g. 1280,390")
        return 2
    try:
        from playwright.sync_api import BrowserContext, sync_playwright
    except ImportError:
        print("playwright is not installed: pip install playwright && playwright install chromium")
        return 2
    if not hasattr(BrowserContext, "route_web_socket"):
        # without it a page's WebSocket could send data: refuse to walk rather than warn
        print("this Playwright cannot block WebSockets (no route_web_socket): pip install -U 'playwright>=1.48' "
              "&& playwright install chromium")
        return 2
    os.makedirs(a.out, exist_ok=True)
    log, index, failed = [], [], 0
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()  # bundled Chromium only
        except Exception as e:
            print(f"no bundled Chromium: run `playwright install chromium` ({str(e).splitlines()[0]})")
            return 2
        try:
            for w in widths:
                mobile = w < 700
                ctx_args = dict(viewport={"width": w, "height": 844 if mobile else 900},
                                user_agent=MOBILE_UA if mobile else CHROME_UA, locale="en-US",
                                service_workers="block")  # a service worker could fetch past the route
                if mobile:
                    ctx_args.update(is_mobile=True, has_touch=True, device_scale_factor=2)
                if a.storage_state:
                    ctx_args["storage_state"] = a.storage_state
                ctx = browser.new_context(**ctx_args)
                try:
                    guard = Guard(ctx, a, log)
                    for i, url in enumerate(a.urls):
                        if i or w != widths[0]:
                            time.sleep(a.pause)
                        r = walk_one(guard, url, w, a)
                        failed += 1 if r.get("error") else 0
                        index.append({k: r.get(k) for k in ("url", "width", "status", "final_url", "title", "lang", "challenge",
                                                            "challenge_warning", "cookie_reject", "sideways_scroll", "shortcodes", "lang_mismatch", "error", "files")})
                        flag = r.get("error") or r.get("challenge") or ""
                        print(f"{w:>5}px {r.get('status')} {url} {('· ' + flag) if flag else ''}")
                finally:
                    ctx.close()
        finally:
            browser.close()
    with open(os.path.join(a.out, "requests.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    by = {}
    for x in log:
        by[x["method"]] = by.get(x["method"], 0) + 1
    parts = ", ".join(f"{n} {m}" for m, n in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])))
    print(f"{len(index)} page views → {a.out}/; blocked {len(log)}" + (f" ({parts})" if parts else "") +
          "; nothing was sent")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

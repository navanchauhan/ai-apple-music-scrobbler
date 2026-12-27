"""What a person sees and does in a browser: layout, colour, scripts, keyboard and Apple's sign-in window.

Uses an installed Chrome (or Playwright's Chromium). Only the program under test and the stand-ins below
are reachable from the page.
"""

import io
import json
import re
import time
from contextlib import contextmanager
from pathlib import Path

from harness import HERE, expect, now, play

CHECKS = []
SPEC = HERE.parent / ".spec"
SIZES = {"desktop": (1280, 900), "tablet": (900, 1000), "phone": (390, 844)}
PALETTE = {
    "day": {"paper": "#f7f2e9", "ink": "#49443e", "heading": "#35312d", "accent": "#1a5b74", "rail": "#164c62"},
    "night": {"paper": "#161b1f", "ink": "#ded6c8", "heading": "#f2e9d8", "accent": "#97cbdc", "rail": "#103747"},
}

# A stand-in for Apple's browser library. `window.__kit` lets a check decide how the person answers.
MUSICKIT = """
(() => {
  const kit = window.__kit = {isAuthorized: false, musicUserToken: undefined, configured: null, calls: 0,
    grant(token) { this.isAuthorized = true; this.musicUserToken = token; this.resolve?.(token); },
    async unauthorize() { this.isAuthorized = false; this.musicUserToken = undefined; },
    authorize() {
      this.calls++;
      window.open('about:blank', 'apple-music-service-view', 'width=650,height=650');
      return new Promise((resolve, reject) => { this.resolve = resolve; this.reject = reject; });
    }};
  window.MusicKit = {configure: async o => { kit.configured = o; return kit; }, getInstance: () => kit};
  document.dispatchEvent(new Event('musickitloaded'));
})();
"""


def check(group, *requirements, slow=False):
    def register(function):
        CHECKS.append({"id": f"{group}.{function.__name__}", "group": group, "requirements": requirements,
                       "run": function, "slow": slow, "browser": True})
        return function
    return register


def cover():
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (100, 100), "#8a4b2f")
    ImageDraw.Draw(image).ellipse((22, 22, 78, 78), fill="#e8c46a")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


@contextmanager
def browser(w, client=None, size="desktop", musickit=MUSICKIT, **settings):
    """A page signed in with the client's cookies. page.outside lists every other address it asked for."""
    from playwright.sync_api import Error, sync_playwright
    with sync_playwright() as p:
        try:
            chrome = p.chromium.launch(channel="chrome")
        except Error:
            chrome = p.chromium.launch()
        width, height = SIZES.get(size, size) if isinstance(size, str) else size
        context = chrome.new_context(viewport={"width": width, "height": height}, locale="en-US", **settings)
        outside = []

        def route(r):
            url = r.request.url
            if url.startswith(w.origin + "/"):
                return r.continue_()
            outside.append(url)
            if url.startswith("https://js-cdn.music.apple.com/musickit/v3/musickit.js") and musickit:
                return r.fulfill(content_type="text/javascript", body=musickit)
            if "cover" in url:
                return r.fulfill(content_type="image/png", body=cover())
            return r.abort()

        context.route(re.compile(r"^https?://"), route)
        if client:
            context.add_cookies([{"name": k, "value": v, "url": w.origin} for k, v in client.jar.items()])
        page = context.new_page()
        page.set_default_timeout(8000)
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.outside = outside
        try:
            yield page
        finally:
            context.close()
            chrome.close()


def goto(w, page, path):
    page.goto(w.origin + path)
    page.evaluate("document.fonts.ready")


def public_state(w, uid="user_one"):
    """The published fixture in .spec/fixtures: every name in it is made up."""
    data = json.loads((SPEC / "fixtures" / "listener.json").read_text())
    w.providers.live["listener_" + uid] = data["now_playing"]
    w.seed(uid, **data["record"])
    w.providers.live[data["record"]["Username"]] = data["now_playing"]
    w.providers.sessions["web-" + uid] = (data["record"]["Username"], "sk-" + uid)


def secret_state(w, **more):
    t = now()
    songs = w.fix.songs(12)
    recent = [play(s, Time=t - 300 * (i + 1), Done=True) for i, s in enumerate(songs)]
    held = [play(w.fix.song(), Time=t - 9000 - 400 * i, First=t - 9000 - 400 * i, Status="Missing",
                 Decision="Batch arrival", Batch=2) for i in range(2)]
    needs = play(w.fix.song(), Status="Time needed")
    w.seed(library=songs, Window=[*recent[:4], *held, needs], Recent=recent, Total=54321, LastPoll=t - 5, **more)
    return songs


def rect(page, selector):
    return page.locator(selector).first.evaluate(
        "e => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height, r: r.right, b: r.bottom} }")


def style(page, selector, name):
    return page.locator(selector).first.evaluate("(e, n) => getComputedStyle(e).getPropertyValue(n)", name)


def rgb(text):
    if text.startswith("#"):
        return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(round(float(n)) for n in re.findall(r"[\d.]+", text)[:3])


def near(a, b, slack=6):
    return all(abs(x - y) <= slack for x, y in zip(rgb(a), rgb(b)))


def visible(page, selector):
    return page.locator(selector).evaluate_all("list => list.filter(e => e.checkVisibility()).map(e => e.innerText.trim())")


@check("layout", "VIS-1", "VIS-2", "VIS-3")
def desktop_and_phone(w):
    secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c) as page:
        goto(w, page, "/")
        rail, main = rect(page, "aside"), rect(page, "main")
        expect(rail["x"] == 0 and 340 <= rail["w"] <= 375 and rail["h"] >= 899, f"side rail {rail}")
        expect(main["x"] - rail["r"] >= 60 and 640 <= main["w"] <= 800, f"main column {main}")
        page.evaluate("scrollTo(0, 500)")
        expect(rect(page, "aside")["y"] == 0, "the rail stays put while the journal scrolls")
        for width in (1440, 1100, 900, 700, 390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            for path in ("/", "/?view=review&scan=1", "/?view=connections"):
                goto(w, page, path)
                over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                expect(over <= 0, f"{path} scrolls sideways by {over}px at {width}px")
            goto(w, page, "/")
            rail, main = rect(page, "aside"), rect(page, "main")
            if width > 768:
                expect(main["x"] >= rail["r"] and rail["h"] >= 843, f"at {width}px the rail sits beside the page")
            else:
                expect(main["y"] >= rail["b"] and rail["w"] == width, f"at {width}px the rail sits on top")
                expect(rail["h"] < 260, f"at {width}px the header takes {rail['h']}px")


@check("layout", "VIS-4", "JRN-7")
def journal_table_folds(w):
    songs = secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c, size=(1280, 900)) as page:
        for width, wide in ((1280, True), (1100, False), (390, False)):
            page.set_viewport_size({"width": width, "height": 900})
            goto(w, page, "/")
            heads = visible(page, "table[aria-label='Recent scrobbles'] th")
            expect(heads == (["Track", "Artist", "Album", "Played"] if wide else ["Track", "Played"]), f"{width}px: {heads}")
            first = page.locator("table[aria-label='Recent scrobbles'] tbody tr").first
            text = first.inner_text()
            expect(text.count(songs[0]["Artist"]) == 1 and text.count(songs[0]["Album"]) == 1,
                   f"{width}px: artist and album should each be visible once: {text!r}")
            expect(first.bounding_box()["height"] < (75 if wide else 130), "rows stay compact")


@check("layout", "VIS-5")
def review_folds(w):
    secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c, size="phone") as page:
        goto(w, page, "/?view=review&scan=1")
        expect(not visible(page, "table[aria-label='Compared plays'] th"), "column headings go on a phone")
        field = page.locator("input[type=datetime-local]").first
        box = field.bounding_box()
        expect(box["width"] >= 250, f"the time field is {box['width']}px wide")
        label = page.locator("table[aria-label='Compared plays'] label").first.bounding_box()
        expect(box["y"] > label["y"], "the time goes under the track")
        page.set_viewport_size({"width": 1280, "height": 900})
        expect(visible(page, "table[aria-label='Compared plays'] th") == ["Track and artist", "Match", "Played"], "headings on a wide page")


@check("layout", "VIS-6", "VIS-7", "UI-3")
def colour_and_type(w):
    secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c) as page:
        for edition in ("day", "night"):
            want = PALETTE[edition]
            goto(w, page, "/")
            got = {"paper": page.evaluate(PAPER), "ink": style(page, "main table", "color"),
                   "heading": style(page, "h1", "color"), "accent": style(page, "main button:enabled", "color"),
                   "rail": style(page, "aside", "background-color")}
            for name, colour in want.items():
                expect(near(got[name], colour), f"{edition} {name} is {got[name]}, expected {colour}")
            poor = page.evaluate(CONTRAST)
            expect(not poor, f"{edition}: too little contrast: {poor[:4]}")
            page.get_by_role("button", name="Night mode" if edition == "day" else "Day mode").click()
            page.wait_for_load_state()
        family = style(page, "h1", "font-family")
        expect("garamond" in family.lower() and page.evaluate("document.fonts.check('40px \"EB Garamond\"')"), family)
        expect("abril" in style(page, "aside a", "font-family").lower(), "the wordmark uses the display face")
        size = float(style(page, "h1", "font-size")[:-2])
        expect(36 <= size <= 44, f"heading is {size}px")
        expect(not [u for u in page.outside if "font" in u], "fonts are served by the program itself")


PAPER = """() => [document.body, document.documentElement].map(e => getComputedStyle(e).backgroundColor)
  .find(c => !/, 0\\)$/.test(c)) || 'rgb(255, 255, 255)'"""

CONTRAST = """() => {
  const num = t => (t.match(/[\\d.]+/g) || []).map(Number);
  const lum = c => { const [r, g, b] = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return .2126 * r + .7152 * g + .0722 * b; };
  const bad = [];
  for (const e of document.querySelectorAll('aside *, main *')) {
    if (!e.checkVisibility() || ![...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())) continue;
    if (e.closest('[aria-hidden=true]') || e.matches(':disabled')) continue;
    let b = e, bg = [0, 0, 0, 0];
    while (b && (bg = num(getComputedStyle(b).backgroundColor), bg.length === 4 && bg[3] === 0)) b = b.parentElement;
    const x = lum(num(getComputedStyle(e).color).slice(0, 3)), y = lum(bg.slice(0, 3));
    const ratio = (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
    if (ratio < 4.5) bad.push(e.innerText.slice(0, 30) + ' ' + ratio.toFixed(2));
  }
  return bad;
}"""


@check("layout", "UI-1", "UI-2", "UI-5")
def names_and_keyboard(w):
    secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c) as page:
        for path, title, current in (("/", "Listening journal", "Listening journal"),
                                     ("/?view=review&scan=1", "Review history", "Review history"),
                                     ("/?view=connections", "Connections", "Connections")):
            goto(w, page, path)
            expect(page.title() == f"Needle · {title}", page.title())
            expect(page.locator("html").get_attribute("lang") == "en", "page language")
            nav = page.get_by_role("navigation", name="Contents")
            expect(nav.locator("[aria-current=page]").inner_text() == current, "current page is marked")
            unnamed = page.evaluate("""() => [...document.querySelectorAll('input:not([type=hidden]),button,a')]
                .filter(e => e.checkVisibility() && !(e.innerText || e.getAttribute('aria-label') || e.labels?.length)).length""")
            expect(unnamed == 0, f"{unnamed} controls without a name on {path}")
        goto(w, page, "/")
        seen = []
        for _ in range(14):
            page.keyboard.press("Tab")
            seen.append(page.evaluate("""() => { const e = document.activeElement, s = getComputedStyle(e);
                return [e.innerText || e.getAttribute('aria-label') || '', s.outlineStyle, parseFloat(s.outlineWidth)] }"""))
        names = [s[0] for s in seen]
        for name in ("Needle", "Review history", "Sync now", "Pause syncing", "Filter"):
            expect(name in names, f"cannot reach {name!r} with the keyboard: {names}")
        expect(all(s[1] != "none" and s[2] >= 2 for s in seen if s[0] == "Sync now"), "focus is easy to see")
        page.get_by_role("textbox", name="Filter tracks, artists and albums").fill("LP")
        page.keyboard.press("Enter")
        page.wait_for_url("**/?filter=LP")
        expect(page.get_by_role("link", name="Clear").is_visible(), "a filter can be cleared")


@check("layout", "UI-4")
def works_without_scripts(w):
    secret_state(w)
    w.start()
    c = w.login()
    with browser(w, c, java_script_enabled=False) as page:
        page.goto(w.origin + "/")
        page.get_by_role("button", name="Pause syncing").click()
        page.get_by_role("button", name="Resume syncing").wait_for()
        page.goto(w.origin + "/demo?view=review")
        page.get_by_role("button", name="Compare again").click()
        page.get_by_role("button", name="Add selected").wait_for()


@check("layout", "VIS-8", "LIVE-7")
def the_record(w):
    secret_state(w)
    w.providers.live["listener_user_one"] = {"name": "Quiet Ferry 5", "artist": {"#text": "Fern Jetty"}, "album": {"#text": ""},
                                             "image": [{"#text": "https://lastfm.freetls.fastly.net/cover.png"}]}
    w.start()
    c = w.login()
    for motion in ("no-preference", "reduce"):
        with browser(w, c, reduced_motion=motion) as page:
            goto(w, page, "/")
            page.get_by_role("heading", name="Now Playing").wait_for()
            disc = page.locator("main img").first.locator("xpath=..")
            box = disc.bounding_box() if motion == "reduce" else rect(page, "main img >> xpath=..")
            running = disc.evaluate("e => [e, ...e.children].some(x => x.getAnimations().some(a => a.playState === 'running'))")
            expect(running == (motion != "reduce"), f"motion {motion}: spinning={running}")
            if motion == "reduce":
                expect(80 <= box["width"] <= 116 and abs(box["width"] - box["height"]) < 1.5, f"record is {box}")
                expect(style(page, "main img", "border-radius") == "50%", "the label is round")
            expect(not page.errors, str(page.errors))


def advance(page, seconds):
    """Move the page's clock second by second, leaving real time for requests to finish."""
    for _ in range(seconds):
        page.clock.run_for(1000)
        page.wait_for_timeout(40)


@check("layout", "LIVE-7", "PRIV-1")
def playback_refreshes_itself(w):
    secret_state(w)
    w.start()
    c = w.login()
    asked, answer = [], {"status": 200, "body": "<section><h2>Now Playing</h2><strong>First</strong></section>"}

    def reply(route):
        asked.append(time.time())
        if answer["status"] == 0:
            return route.abort()
        route.fulfill(status=answer["status"], content_type="text/html", body=answer["body"])

    with browser(w, c) as page:
        page.route("**/api/playing", reply)
        page.clock.install()
        goto(w, page, "/")
        page.get_by_text("First").wait_for()
        begin = len(asked)
        advance(page, 16)
        expect(2 <= len(asked) - begin <= 4, f"asked {len(asked) - begin} times in 15 seconds")
        answer["status"] = 0
        advance(page, 6)
        page.get_by_text("First").wait_for(state="detached")
        answer["status"] = 200
        advance(page, 6)
        page.get_by_text("First").wait_for()
        page.evaluate("""() => { Object.defineProperty(document, 'hidden', {value: true, configurable: true});
            Object.defineProperty(document, 'visibilityState', {value: 'hidden', configurable: true});
            document.dispatchEvent(new Event('visibilitychange')); }""")
        begin = len(asked)
        advance(page, 20)
        expect(len(asked) == begin, "keeps asking while the tab is hidden")
        page.evaluate("""() => { Object.defineProperty(document, 'hidden', {value: false, configurable: true});
            Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true});
            document.dispatchEvent(new Event('visibilitychange')); }""")
        w.wait(lambda: page.evaluate("1") and len(asked) > begin, 4, "refresh on return")
        expect(not page.outside, f"the journal asked other sites for {page.outside}")


# Apple's sign-in window

def connecting(w):
    w.seed(linked=False)
    w.providers.library["fresh-token"] = w.fix.songs(2)
    w.start()
    return w.login()


def status(page, text, timeout=8000):
    page.get_by_role("status").filter(has_text=text).wait_for(timeout=timeout)


@check("musickit", "KIT-1", "KIT-2", "APPLE-1")
def connect_with_apple(w):
    c = connecting(w)
    with browser(w, c) as page:
        goto(w, page, "/")
        page.get_by_role("button", name="Connect").first.click()
        status(page, "Finish signing in on the Apple Music tab, then return here.")
        setup = page.evaluate("__kit.configured")
        expect(setup["app"]["name"] == "Needle", str(setup))
        w.providers.check_developer_token(setup["developerToken"], origin=w.origin)
        expect(page.get_by_role("button", name="Cancel connection").is_visible(), "can be cancelled")
        page.evaluate("__kit.grant('fresh-token')")
        page.wait_for_url(w.origin + "/")
        page.locator("main").get_by_text("Connected", exact=True).wait_for()
    expect(w.unseal("user_one/apple", w.stored()["Apple"]) == "fresh-token", "the token was saved")
    w.clean()


@check("musickit", "KIT-3")
def apple_window_problems(w):
    c = connecting(w)
    with browser(w, c, musickit=None) as page:
        goto(w, page, "/")
        status(page, "MusicKit could not load. Reload the page to retry.")
        expect(page.get_by_role("button", name="Connect").first.is_disabled(), "nothing to click yet")
    with browser(w, c) as page:
        goto(w, page, "/")
        button = page.locator("dl button").first
        button.click()
        page.get_by_role("button", name="Cancel connection").click()
        status(page, "Connection canceled.")
        expect(button.inner_text() == "Try again", button.inner_text())
        button.click()
        page.evaluate("__kit.reject(new Error('denied'))")
        status(page, "MusicKit did not finish authorization. Allow the Apple Music pop-up and try again.")
        button.click()
        page.context.pages[-1].close()
        status(page, "The Apple Music window closed without returning permission. Try again.")
        page.evaluate("window.open = () => null")
        button.click()
        status(page, "The Apple Music window was blocked. Allow pop-ups for this site, then try again.")
        expect(button.is_enabled(), "can try again")
    with browser(w, c) as page:
        page.clock.install()
        goto(w, page, "/")
        page.locator("dl button").first.click()
        page.clock.run_for(91000)
        status(page, "Apple Music did not respond. Check for an Apple Music tab, then try again.")
    expect(not w.stored()["Apple"], "nothing saved")


@check("musickit", "KIT-4")
def reconnect_with_apple(w):
    song = w.fix.song()
    w.seed(Window=[play(song)], library=[song], Issue="Reconnect Apple Music")
    w.providers.library["fresh-token"] = [song]
    w.start()
    c = w.login()
    with browser(w, c) as page:
        goto(w, page, "/?view=connections")
        page.wait_for_function("window.__kit?.configured")
        page.evaluate("Object.assign(__kit, {isAuthorized: true, musicUserToken: 'apple-token-old'})")
        page.locator("dl button").first.click()
        status(page, "Ready to authorize again.")
        expect(not page.evaluate("__kit.isAuthorized"), "the old permission is dropped first")
        page.get_by_role("button", name="Connect", exact=True).click()
        page.evaluate("__kit.grant('fresh-token')")
        page.get_by_role("heading", name="Listening journal").wait_for()
    expect(not w.stored()["Issue"], "working again")


# Pictures

SHOTS = {
    "landing": ("/", False), "journal": ("/", True), "journal-night": ("/", True),
    "review": ("/?view=review&scan=1", True), "connections": ("/?view=connections", True),
}


def picture(w, page, name, size):
    path, _ = SHOTS[name]
    width, height = SIZES[size]
    page.set_viewport_size({"width": width, "height": height})
    goto(w, page, path)
    if name.startswith("journal"):
        page.get_by_role("heading", name="Now Playing").wait_for()
        page.locator("main img").evaluate("i => i.decode()")
    return page.screenshot(animations="disabled", caret="hide")


CELL, TILE = 4, (8, 16)  # pixels per cell; cells per tile (32 by 64 pixels)
REACH = (12, 4)  # how far a tile may have moved, in cells (48 pixels down or up, 16 across)
FOUND, FLAT = 0.80, 0.90  # shares needed; see calibrate.py for how they were chosen


def grid(data):
    import numpy as np
    from PIL import Image
    image = Image.open(io.BytesIO(data)).convert("RGB")
    size = (image.width // CELL, image.height // CELL)
    return np.asarray(image.resize(size, Image.BOX), dtype=float) / 255


def tiles(values):
    """Cells grouped by tile: (rows, columns, cells, channels)."""
    h, w = TILE
    rows, columns = values.shape[0] // h, values.shape[1] // w
    part = values[:rows * h, :columns * w].reshape(rows, h, columns, w, 3)
    return part.transpose(0, 2, 1, 3, 4).reshape(rows, columns, h * w, 3)


def found(a, b):
    """The share of a's printed tiles that appear near the same place in b, and of its plain tiles that keep their colour."""
    import numpy as np
    want = tiles(a)
    middle = np.median(want, axis=2, keepdims=True)
    ink = np.abs(want - middle).mean(axis=(2, 3))
    printed, plain = ink > 0.02, ink < 0.002
    best = np.full(ink.shape, np.inf)
    down, across = REACH
    padded = np.pad(b, ((down, down), (across, across), (0, 0)), mode="edge")
    for y in range(2 * down + 1):
        for x in range(2 * across + 1):
            moved = tiles(padded[y:y + b.shape[0], x:x + b.shape[1]])
            best = np.minimum(best, np.abs(want - moved).mean(axis=(2, 3)))
    same = np.abs(middle - np.median(tiles(b), axis=2, keepdims=True)).max(axis=(2, 3)) < 0.04
    return float((best < 0.6 * ink)[printed].mean()), float(same[plain].mean())


def likeness(a, b):
    """(content, colour), each from 0 to 1. Content may shift a little, but may not be missing or added."""
    a, b = grid(a), grid(b)
    if a.shape != b.shape:
        return 0.0, 0.0
    there, back = found(a, b), found(b, a)
    return min(there[0], back[0]), min(there[1], back[1])


def pictures(w):
    """Every reference picture of the running program, as (name, size, bytes)."""
    public_state(w)
    w.start()
    c = w.login()
    with browser(w, c) as page:
        for name, (_, signed_in) in SHOTS.items():
            page.context.clear_cookies()
            if signed_in:
                page.context.add_cookies([{"name": k, "value": v, "url": w.origin} for k, v in c.jar.items()])
            goto(w, page, "/")
            if name.endswith("night"):
                page.get_by_role("button", name="Night mode").click()
                page.get_by_role("button", name="Day mode").wait_for()
            for size in SIZES:
                yield name, size, picture(w, page, name, size)


@check("visual", "VIS-9", slow=True)
def looks_like_the_reference(w):
    far = []
    for name, size, shot in pictures(w):
        reference = (SPEC / "snapshots" / f"{name}-{size}.png").read_bytes()
        content, colour = likeness(reference, shot)
        print(f"        picture {name}-{size}: content {content:.2f}, colour {colour:.2f}", flush=True)
        if content < FOUND or colour < FLAT:
            far.append(f"{name}-{size} (content {content:.2f}, colour {colour:.2f})")
    expect(not far, "looks different: " + ", ".join(far))

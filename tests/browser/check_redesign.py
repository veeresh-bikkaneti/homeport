"""Browser checks for the redesign acceptance list (section 7 of homeport-redesign-prompt.md).

Ported from the mockup's check_mockup.py, but run against the REAL page: `python homeport.py` is started in a
subprocess with OLLAMA_API_BASE pointing at tests/browser/fake_ollama.py (two models, every request kept).

Run:    python tests/browser/check_redesign.py
Output: one line per check: "PASS n name: evidence", "FAIL n name: cause" or "SKIP n: why a script cannot do it".
Exit 1 when any check FAILs. A feature that is not built yet FAILs; it does not crash the run.

Each check gets a new browser context and page, and runs its own setup, so one failure cannot leave the next
check on a half-finished screen. The Homeport server is shared (it holds the saved personas), and the checks that
need a clean server start their own copy in a folder of their own.

Durable run folder (not deleted): .agl-run/redesign/home-d/run-<time>/ holds the HOMEPORT_HOME, the Homeport
output log and the screenshots. The server is stopped for you at the end.
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fake_ollama import MODEL_1, MODEL_2, FakeOllama  # noqa: E402

WORKTREE = HERE.parents[1]
REPO_ROOT = WORKTREE.parents[1]  # worktrees live in .worktrees/ under the homeport-e2e folder
RUNS = REPO_ROOT / ".agl-run" / "redesign" / "home-d"
FIXTURE = HERE.parent / "fixtures" / "old_persona_v1"  # a real old-format persona folder, never edited
BASE_COMMIT = "2e68d04"  # the contract's base; the island model must match it
PORT = 11520
MENU = ["Chat", "Monitor", "Agents", "Models", "Log"]
LIVE_LABELS = ["Tokens per second", "Context used", "Graphics card load", "Graphics memory"]
MSG_FIRST = "Plan the week: three evenings SENTINEL-7f3a"
NOTE_TEA = "I like tea"
NOTE_KEEP = "Board game night is Friday"
MOCKUP_CHAT_TITLE = "Plan the week five"  # check 5's own chat, so its title is unique in the run
OLD_CHAT = f"{MOCKUP_CHAT_TITLE}: check five old chat"
AGENT_MARK = "SENTINEL-9b2e agent request"  # sent only through the pass-through, never through Home Chat
VIEWPORT = {"width": 1360, "height": 860}
PANE = 'aside[aria-label="Live telemetry"]'  # the live pane (components/live.js, index.html)


class CheckFail(Exception):
    """The behaviour is missing or wrong. The message says what was seen."""


class Skip(Exception):
    """A script cannot do this part. The message says why."""


# ----- the Homeport process and the run folder -------------------------------------------------------------------
class Homeport:
    def __init__(self, home, ollama_base, port=PORT):
        self.home = home
        self.port = port
        self.env = {k: v for k, v in os.environ.items() if k != "HOMEPORT_HOME"}
        self.env.update(PYTHONUTF8="1", OLLAMA_API_BASE=ollama_base, HOMEPORT_HOME=str(home))
        self.proc = None
        self.url = ""
        self.lines = []
        self._log = None

    def start(self):
        self.home.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen([sys.executable, "-u", "homeport.py", "--port", str(self.port)], cwd=WORKTREE,
                                     env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace")
        self._log = open(self.home / "homeport-output.log", "a", encoding="utf-8")  # noqa: SIM115 - closed in stop()
        log = self._log

        def read():
            for line in self.proc.stdout:
                self.lines.append(line)
                log.write(line)
                log.flush()

        threading.Thread(target=read, daemon=True).start()
        deadline = time.time() + 60
        while time.time() < deadline:
            text = "".join(self.lines)
            found = re.search(r"Homeport on (http://127\.0\.0\.1:\d+)", text)
            if found and "Pass-through on" in text:
                self.url = found.group(1)
                return self
            if self.proc.poll() is not None:
                break
            time.sleep(0.2)
        raise RuntimeError("Homeport did not start: " + "".join(self.lines)[-300:])

    def link(self):
        """A fresh one-time link, as a launcher would open it."""
        sys.path.insert(0, str(WORKTREE))
        from agl.platform import homeport_life
        state = homeport_life.read_state(homeport_life.state_path(env=self.env))
        return homeport_life.page_url(state)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        subprocess.run([sys.executable, "homeport.py", "stop"], cwd=WORKTREE, env=self.env, timeout=90,
                       capture_output=True)
        if self.proc is not None:
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._log is not None:
            self._log.close()
            self._log = None


class Run:
    def __init__(self):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.home = RUNS / f"run-{stamp}"
        self.shots = self.home / "screens"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.fake = FakeOllama().start()
        self.hp = Homeport(self.home, self.fake.base_url).start()
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(args=["--use-angle=d3d11", "--enable-gpu"])
        self.context = self.browser.new_context(viewport=VIEWPORT)
        self.page = self.open_page()

    def open_page(self):
        page = self.context.new_page()
        page.set_default_timeout(6000)
        page.goto(self.hp.link())
        page.wait_for_load_state("load")
        return page

    def fresh_page(self):
        """A new browser context and page for one check: no screen, cookies or emulation from the check before."""
        if not self.hp.alive():
            self.hp = Homeport(self.home, self.fake.base_url).start()
        old = self.context
        self.context = self.browser.new_context(viewport=VIEWPORT)
        self.page = self.open_page()
        try:
            old.close()
        except PlaywrightError:
            pass

    def restart(self):
        """Stop and start the server on the same folder (a real restart), then open a new page."""
        self.hp.stop()
        self.hp = Homeport(self.home, self.fake.base_url).start()
        self.page.close()
        self.page = self.open_page()

    def shot(self, name):
        self.page.screenshot(path=str(self.shots / name), full_page=False)

    def close(self):
        for step in (lambda: self.context.close(), lambda: self.browser.close(), lambda: self.pw.stop(),
                     lambda: self.hp.stop(), lambda: self.fake.stop()):
            try:
                step()
            except (PlaywrightError, RuntimeError, OSError):
                pass


# ----- small helpers for the page ----------------------------------------------------------------------------------
def named(page, name):
    """A menu link or a button with this exact name."""
    return page.get_by_role("link", name=name, exact=True).or_(
        page.get_by_role("button", name=name, exact=True)).first


def need(locator, what, timeout=5000):
    try:
        locator.wait_for(state="visible", timeout=timeout)
    except PlaywrightTimeout:
        raise CheckFail(f"no {what} on the page") from None
    return locator


def click(page, name, what=None):
    need(named(page, name), what or f"'{name}' control").click()


def click_re(page, pattern):
    need(page.get_by_role("button", name=pattern).first, f"button matching {pattern.pattern}").click()


def send(page, text):
    page.get_by_label("Message", exact=True).fill(text)
    page.get_by_role("button", name="Send", exact=True).click()


def wait_for_request(r, mark, timeout=12):
    """Wait until the fake model has received a chat request after index `mark`; return the new bodies."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        bodies = r.fake.chat_requests()
        if len(bodies) > mark:
            time.sleep(0.3)
            return r.fake.chat_requests()[mark:]
        time.sleep(0.2)
    raise CheckFail("no chat request reached the fake Ollama")


def last_body(bodies):
    if not bodies:
        raise CheckFail("no chat request was captured")
    return bodies[-1]


def as_text(body):
    return json.dumps(body, ensure_ascii=False)


def name_field(page):
    return page.get_by_label("Name", exact=True).or_(page.get_by_label("New persona name", exact=True)).first


def ensure_persona(page):
    try:  # the list arrives after the page does; looking too early made a second persona of the same name
        page.get_by_role("button", name=re.compile("Coding helper")).first.wait_for(state="visible", timeout=3000)
        return
    except PlaywrightTimeout:
        pass
    click(page, "New persona", "'New persona' button")
    need(name_field(page), "persona name field").fill("Coding helper")
    page.get_by_label("Preferred model (optional)", exact=True).fill(MODEL_1)
    click(page, "Create persona", "'Create persona' button")
    need(page.get_by_role("button", name=re.compile("Coding helper")).first, "persona 'Coding helper' in the list")


def open_fridge(page):
    """The fridge is a drawer that starts shut; its one button opens it (and says 'What I know about you (n)')."""
    if not page.get_by_label("New note", exact=True).is_visible():
        click_re(page, re.compile(r"^What I know about you"))


def add_note(page, text):
    """Stick a note on the fridge: type it, press Enter; if that did not save it, press 'Remember this'."""
    open_fridge(page)
    field = page.get_by_label("New note", exact=True).or_(page.get_by_label("New fact", exact=True)).first
    need(field, "fridge note field ('New note')").fill(text)
    field.press("Enter")
    page.wait_for_timeout(300)
    if field.input_value() == text:
        click(page, "Remember this", "'Remember this' button")
        page.wait_for_timeout(300)


def ensure_note(page, text):
    open_fridge(page)
    if text not in page.locator("body").inner_text():
        add_note(page, text)
    need(page.get_by_text(text).first, f"fridge note '{text}'")


def pick_model(page, model):
    """Click 'Switch to <model>' in the switch list (mockup wording), else the 'Switch to this' in its row."""
    mockup = page.get_by_role("button", name=f"Switch to {model}", exact=True)
    if mockup.count() > 0:
        mockup.first.click()
        return
    row = page.locator("li, tr, article, section, div").filter(has_text=model).filter(
        has=page.get_by_role("button", name="Switch to this", exact=True)).last
    need(row, f"'Switch to {model}' in the switch list").get_by_role(
        "button", name="Switch to this", exact=True).first.click()


def tab_until(page, label, limit=250):
    """Move focus with the Tab key only until the focused control's name is `label`."""
    for _ in range(limit):
        page.keyboard.press("Tab")
        name = page.evaluate("() => { const e = document.activeElement; "
                             "return (e.getAttribute('aria-label') || e.innerText || e.value || '').trim(); }")
        if name == label:
            return
    raise CheckFail(f"Tab key could not reach '{label}' in {limit} presses")


def is_current(page, screen):
    """The page marks the screen on the hashchange event, which arrives just after the click, so wait for it."""
    link = f'[data-screen-link="{screen.lower()}"][aria-current="page"]'
    try:
        page.locator(link).wait_for(state="attached", timeout=2000)
    except PlaywrightTimeout:
        return False
    return True


def live_readings(page, width, height):
    """Each live reading must be on screen, judged from its bounding box inside the live pane (the aside)."""
    pane = page.locator(PANE).first
    if pane.count() == 0:
        return ["no live pane (aside Live telemetry) on this screen"]
    problems = []
    for label in LIVE_LABELS:
        boxes = []
        for found in (pane.get_by_text(label, exact=True), pane.locator(f'[aria-label^="{label}"]')):
            for index in range(min(found.count(), 8)):
                box = found.nth(index).bounding_box()
                if box and box["width"] > 0 and box["height"] > 0:
                    boxes.append(box)
        if not boxes:
            problems.append(f"'{label}' has no visible reading in the live pane")
            continue
        box = boxes[0]
        if box["x"] < 0 or box["y"] < 0 or box["x"] + box["width"] > width or box["y"] + box["height"] > height:
            problems.append(f"'{label}' is below the fold (y {round(box['y'])} of {height})")
    return problems


def pass_through_url(r):
    found = re.search(r"Pass-through on (http://[\d.]+:\d+)", "".join(r.hp.lines))
    if not found:
        raise CheckFail("the Homeport output names no pass-through address")
    return found.group(1)


# ----- the checks: each takes the Run and returns evidence text, or raises CheckFail / Skip ----------------------
def message_box_problems(page):
    """The message box must start inside a short desktop window and a phone-width one."""
    problems = []
    for width, height in ((1000, 700), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        click(page, "Chat")
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        top = page.locator(".chat-msg").bounding_box()["y"]
        if top > height - 44:
            problems.append(f"{width}x{height}: the message box starts at y={top:.0f}")
    page.set_viewport_size(VIEWPORT)
    return problems


def chat_off_problems(r):
    """With Home Chat off, the restart steps must be on screen, not just in the page."""
    r.hp.stop()
    off = Homeport(r.home / "chat-off", r.fake.base_url)
    off.env["AGL_HOME_CHAT"] = "0"
    problems = []
    try:
        off.start()
        page = r.context.new_page()
        page.goto(off.link())
        click(page, "Chat")
        for step in ("python homeport.py stop", "python homeport.py --home-chat", "AGL_HOME_CHAT=1"):
            try:
                page.locator("[data-screen=chat]").get_by_text(step).locator("visible=true").first.wait_for(timeout=5000)
            except PlaywrightError:
                problems.append(f"chat off: '{step}' is not visible")
        if not page.locator(".chat-msg").is_disabled():
            problems.append("chat off: the message box is not disabled")
        page.close()
    finally:
        off.stop()
        r.restart()
    return problems


def chat_unreached_problems(r):
    """A passing failure must be said in the chat, not only in the closed fridge drawer."""
    text, url, problems = "Home Chat could not be reached just now", "**/api/chat/personas", []
    for name, fault in (("aborted", lambda route: route.abort()), ("500", lambda route: route.fulfill(status=500))):
        page = r.context.new_page()
        page.route(url, fault)
        page.goto(r.hp.link())
        click(page, "Chat")
        said = page.locator("[data-screen=chat]").get_by_text(text).locator("visible=true")
        try:
            said.first.wait_for(timeout=5000)
        except PlaywrightError:
            problems.append(f"chat {name}: '{text}' is not visible")
        if page.locator(".chat-msg").is_disabled():
            problems.append(f"chat {name}: the message box is disabled")
        page.unroute(url)
        page.reload()
        click(page, "Chat")
        page.wait_for_timeout(1000)
        if said.count():
            problems.append(f"chat {name}: the message is still there after a good reload")
        page.close()
    return problems


def check_01_layout(r):
    page = r.page
    problems = []
    for width, height in ((1360, 860), (1117, 868)):
        page.set_viewport_size({"width": width, "height": height})
        for screen in MENU:
            click(page, screen)
            page.wait_for_timeout(250)
            scroll = page.evaluate("() => document.documentElement.scrollHeight - window.innerHeight")
            if scroll > 1:
                problems.append(f"{width}x{height} {screen}: the page scrolls {scroll}px")
            problems += [f"{width}x{height} {screen}: {p}" for p in live_readings(page, width, height)]
        click(page, "Chat")
        page.mouse.move(width * 0.4, height * 0.5)
        page.mouse.wheel(0, 600)
        page.wait_for_timeout(300)
        problems += [f"{width}x{height} middle scrolled: {p}" for p in live_readings(page, width, height)]
        page.mouse.wheel(0, -600)
        r.shot(f"layout-{width}.png")
    page.set_viewport_size(VIEWPORT)
    problems += message_box_problems(page)
    problems += chat_unreached_problems(r)
    problems += chat_off_problems(r)
    if problems:
        raise CheckFail("; ".join(problems[:6]))
    return "readings inside the viewport on 5 screens at 1360x860 and 1117x868, and after the middle scrolls"


def check_02_click_and_keyboard(r):
    page = r.page
    problems = []
    for screen in MENU:
        click(page, screen)
        if not is_current(page, screen):
            problems.append(f"{screen} is not marked as the current screen after a click")
    page.reload()
    page.wait_for_load_state("load")
    for screen in MENU:
        tab_until(page, screen)
        page.keyboard.press("Enter")
        if not is_current(page, screen):
            problems.append(f"{screen} did not open by keyboard")
    tab_until(page, "Pause")
    page.keyboard.press("Enter")
    try:
        need(page.get_by_role("button", name="Resume", exact=True), "'Resume' after Pause by keyboard")
    finally:
        resume = page.get_by_role("button", name="Resume", exact=True)
        if resume.count():
            resume.first.click()  # leave the wave running for the checks after this one
    tab_until(page, "Chat")  # New persona lives on the Chat screen, and the loop above ends on Log
    page.keyboard.press("Enter")
    tab_until(page, "New persona")
    page.keyboard.press("Enter")
    if not name_field(page).is_visible():
        problems.append("'New persona' did not open its form by keyboard")
    page.keyboard.press("Escape")
    if problems:
        raise CheckFail("; ".join(problems))
    return "5 menu items open by click and by Tab+Enter; Pause, Resume and New persona work by keyboard"


def check_03_switch_model_keeps_chat(r):
    page = r.page
    ensure_persona(page)
    send(page, MSG_FIRST)
    need(page.get_by_text(f"Sample reply from {MODEL_1}").first, "reply from the first model")
    ensure_note(page, NOTE_TEA)
    mark = len(r.fake.chat_requests())
    click(page, "Switch model", "'Switch model' link")
    pick_model(page, MODEL_2)
    need(page.get_by_text(f"Now using {MODEL_2}").first, f"'Now using {MODEL_2}' after the switch", timeout=10000)
    send(page, "After the switch")
    need(page.get_by_text(f"Sample reply from {MODEL_2}").first, "reply from the second model", timeout=12000)
    bodies = r.fake.chat_requests()[mark:]
    if not bodies:
        raise CheckFail("no chat request reached the fake Ollama after the switch")
    body = last_body(bodies)
    if body.get("model") != MODEL_2:
        raise CheckFail(f"the next request went to {body.get('model')}, not {MODEL_2}")
    text = as_text(body)
    missing = [what for what in (MSG_FIRST, f"Sample reply from {MODEL_1}", NOTE_TEA) if what not in text]
    if missing:
        raise CheckFail(f"the request to {MODEL_2} lacks: {', '.join(missing)}")
    return f"captured request went to {MODEL_2} with the chat so far and the fridge note"


def check_04_fridge_note_in_request(r):
    page = r.page
    ensure_persona(page)
    ensure_note(page, NOTE_TEA)
    ensure_note(page, NOTE_KEEP)
    mark = len(r.fake.chat_requests())
    send(page, "Second question")
    body = last_body(wait_for_request(r, mark))
    if NOTE_TEA not in as_text(body):
        raise CheckFail(f"the fridge note '{NOTE_TEA}' is not in the captured request")
    open_fridge(page)
    click(page, f"Take down: {NOTE_TEA}", f"'Take down: {NOTE_TEA}' button")
    page.wait_for_timeout(300)
    mark = len(r.fake.chat_requests())
    send(page, "Third question")
    body = last_body(wait_for_request(r, mark))
    if NOTE_TEA in as_text(body):
        raise CheckFail(f"'{NOTE_TEA}' is still in the request after Take down")
    return "note in the captured request; not in the request after Take down"


def check_05_new_chat_and_archive(r):
    page = r.page
    ensure_persona(page)
    click(page, "New chat", "'New chat' button")  # a chat of its own: earlier checks have already named the open one
    send(page, OLD_CHAT)
    need(page.get_by_text("Sample reply from").first, "reply to the old-chat message", timeout=12000)
    click(page, "New chat", "'New chat' button")
    mark = len(r.fake.chat_requests())
    send(page, "Fresh start")
    body = last_body(wait_for_request(r, mark))
    if OLD_CHAT in as_text(body.get("messages", [])):
        raise CheckFail("New chat sent the old chat's message")
    need(page.get_by_role("button", name=re.compile(rf"^Archive: {MOCKUP_CHAT_TITLE}")),
         f"old chat 'Archive: {MOCKUP_CHAT_TITLE}' still in the list")
    click_re(page, re.compile(rf"^Archive: {MOCKUP_CHAT_TITLE}"))
    need(page.get_by_role("button", name="Archived (1)", exact=True), "'Archived (1)' after Archive")
    r.restart()
    need(r.page.get_by_role("button", name="Archived (1)", exact=True), "'Archived (1)' after a restart")
    click(r.page, "Archived (1)")
    click_re(r.page, re.compile(rf"^Bring back: {MOCKUP_CHAT_TITLE}"))
    r.restart()
    if r.page.get_by_role("button", name="Archived (1)", exact=True).count() > 0:
        raise CheckFail("'Bring back' did not survive a restart: still 'Archived (1)'")
    return "New chat request had none of the old message; Archive and Bring back survived a restart"


def check_06_old_format_folder(r):
    """A copy of tests/fixtures/old_persona_v1 in a personas folder of its own, on a server of its own."""
    legacy = r.home.parent / f"{r.home.name}-legacy-{time.time_ns()}"  # a new folder: nothing is deleted
    shutil.copytree(FIXTURE, legacy / "personas" / "old-helper")
    r.hp.stop()
    try:
        hp = Homeport(legacy, r.fake.base_url).start()
        page = r.context.new_page()
        page.set_default_timeout(6000)
        try:
            page.goto(hp.link())
            page.wait_for_load_state("load")
            need(page.get_by_role("button", name=re.compile("Old Helper")).first,
                 "persona 'Old Helper' from the copied old-format folder")
            click_re(page, re.compile("Old Helper"))
            open_fridge(page)  # the facts are in the fridge drawer
            body = page.locator("body").inner_text()
            needed = [f"question {i}" for i in range(3)] + [f"answer {i}" for i in range(3)] + [
                "The user lives in Leeds.", "The user has a cat called Miso."]  # what the fixture holds
            lost = [what for what in needed if what not in body]
            if lost:
                raise CheckFail(f"the old-format folder lost or hid: {', '.join(lost)}")
        finally:
            page.close()
            hp.stop()
    finally:
        r.hp = Homeport(r.home, r.fake.base_url).start()
    return "all 6 fixture messages and both fixture facts show"


def flat(path_d):
    numbers = re.findall(r"-?\d+(?:\.\d+)?", path_d or "")
    return len(set(numbers[1::2])) <= 1


def wave_shape(wave):
    return wave.evaluate("e => [...e.querySelectorAll('path,polyline')].map(p => p.getAttribute('d') || "
                         "p.getAttribute('points') || '').join(' ')")


def check_07_waves(r):
    """Its own fresh server: idle is flat and says 'not reported'; a reply with a known speed draws a peak."""
    r.hp.stop()
    fresh = Homeport(r.home.parent / f"{r.home.name}-waves-{time.time_ns()}", r.fake.base_url).start()
    page = r.context.new_page()
    try:
        page.set_default_timeout(6000)
        page.goto(fresh.link())
        page.wait_for_load_state("load")
        ensure_persona(page)
        page.wait_for_timeout(1500)
        wave = page.locator(f'{PANE} svg[aria-label^="Tokens per second"]').first
        need(wave, "tokens-per-second wave in the live pane")
        problems = []
        if not flat(wave_shape(wave)):
            problems.append("idle wave is not flat")
        if "not reported" not in (wave.get_attribute("aria-label") or "").lower():
            problems.append("a missing speed reading does not say 'not reported'")
        send(page, "Peaks please")
        need(page.get_by_text("10 tok/s").first, "known speed '10 tok/s' from the fake's reply", timeout=12000)
        for _ in range(30):  # the reply can show its speed a moment before the push that samples it
            if not flat(wave_shape(wave)):
                break
            page.wait_for_timeout(200)
        else:
            problems.append("the wave after a known reply is flat: no peak was drawn")
        if problems:
            raise CheckFail("; ".join(problems))
    finally:
        page.close()
        fresh.stop()
        r.hp = Homeport(r.home, r.fake.base_url).start()
    return "idle wave flat; 'not reported' shown; the 10 tok/s reply drew a peak"


MONITOR_WORDS = ["Tokens per second", "Context used", "spill", "Settings", "health", "Recent requests", "Where the time went"]


def check_08_monitor(r):
    page = r.page
    ensure_persona(page)
    send(page, "Monitor check")
    need(page.get_by_text("Sample reply from").first, "reply so Monitor has a request", timeout=12000)
    send(page, "Monitor check two")  # two requests, so picking the older one has something to change
    page.wait_for_timeout(2500)
    click(page, "Monitor")
    page.wait_for_timeout(300)
    body = page.locator("body").inner_text().lower()
    missing = [w for w in MONITOR_WORDS if w.lower() not in body]
    if missing:
        raise CheckFail(f"Monitor lacks: {', '.join(missing)}")
    pickers = page.get_by_role("button", name=re.compile(r"^\d\d:\d\d$"))
    if pickers.count() == 0:
        raise CheckFail("no request button named by its time (like 10:06) to pick")
    before = page.locator("body").inner_text()
    for index in range(min(pickers.count(), 5)):
        pickers.nth(index).click()
        page.wait_for_timeout(300)
        after = page.locator("body").inner_text()
        if after != before:
            return f"all {len(MONITOR_WORDS)} Monitor words shown; picking request {index + 1} changed the panels"
    raise CheckFail("picking a request did not change the panels (tried the first 5)")


AGENT_BOX = re.compile("Keep what my coding apps send", re.I)


def check_09_agent_text_off_and_no_logs(r):
    page = r.page
    click(page, "Agents")
    box = page.get_by_role("checkbox", name=AGENT_BOX)
    need(box, "'Keep what my coding apps send' checkbox")
    if box.is_checked():
        raise CheckFail("agent request text is on by default")
    payload = json.dumps({"model": MODEL_1, "stream": False,
                          "messages": [{"role": "user", "content": AGENT_MARK}]}).encode()
    request = urllib.request.Request(pass_through_url(r) + "/api/chat", data=payload, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            answer.read()
    except (urllib.error.URLError, OSError) as error:
        raise CheckFail(f"the pass-through did not answer the coding-app request: {error}") from None
    time.sleep(0.5)
    if not r.fake.saw(AGENT_MARK):
        raise CheckFail("the marker never reached the fake Ollama, so the file scan proves nothing")
    time.sleep(1)  # let the output-log reader write the last lines
    hits = []
    for path in sorted(r.home.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(r.home)
        # Home Chat's own history store (personas/<id>/chat.db and its SQLite side files) is the one allowed place.
        if rel.parts[:1] == ("personas",) and len(rel.parts) == 3 and rel.name.startswith("chat.db"):
            continue
        if AGENT_MARK.encode() in path.read_bytes():
            hits.append(str(rel))
    if hits:
        raise CheckFail(f"prompt text found in: {', '.join(hits[:5])}")
    return "marker reached the fake; it is in no file under HOMEPORT_HOME (Home Chat history excepted)"


def check_10_island(r):
    page = r.page
    served = page.request.get(r.hp.url + "/models/island.glb")
    if not served.ok:
        raise CheckFail(f"the island model is not served at /models/island.glb (HTTP {served.status})")
    base = subprocess.run(["git", "show", f"{BASE_COMMIT}:agl/ui/homeport_web/models/island.glb"], cwd=WORKTREE,
                          capture_output=True, timeout=60)
    if base.returncode != 0:
        raise CheckFail(f"cannot read the base island model at {BASE_COMMIT}")
    if hashlib.sha256(served.body()).hexdigest() != hashlib.sha256(base.stdout).hexdigest():
        raise CheckFail(f"the island model hash changed from {BASE_COMMIT}")
    island = page.get_by_role("img", name=re.compile("small island", re.I)).first
    need(island, "island canvas")
    first = island.screenshot()
    page.wait_for_timeout(1200)
    second = island.screenshot()
    if first == second:
        raise CheckFail("the island does not move")
    try:
        from PIL import Image

        spread = Image.open(io.BytesIO(second)).convert("L").getextrema()
        if spread[1] - spread[0] < 10:
            raise CheckFail("the island canvas is blank")
    except ImportError:
        if len(second) < 5000:
            raise CheckFail("the island canvas looks blank") from None
    hide = "Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});" \
           "Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>'hidden'});" \
           "document.dispatchEvent(new Event('visibilitychange'));"
    show = "delete document.hidden; delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange'));"
    page.evaluate(f"() => {{ {hide} }}")
    try:
        page.wait_for_timeout(500)
        hidden_a = island.screenshot()
        page.wait_for_timeout(1500)
        hidden_b = island.screenshot()
    finally:
        page.evaluate(f"() => {{ {show} }}")
    if hidden_a != hidden_b:
        raise CheckFail("the island keeps drawing while the page is hidden (visibility emulated in the page)")
    return "model hash matches the base; the island moves; it stops drawing while hidden (emulated)"


def gpu_samples(count):
    values = []
    for _ in range(count):
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20)
        if out.returncode != 0 or not out.stdout.strip():
            raise Skip("no readable graphics card: nvidia-smi gave no reading on this PC")
        values.append(float(out.stdout.split()[0]))
        time.sleep(1)
    return sum(values) / len(values)


def check_11_idle_gpu(r):
    if shutil.which("nvidia-smi") is None:
        raise Skip("no readable graphics card: nvidia-smi is not on this PC")
    open_avg = gpu_samples(12)
    r.page.close()
    closed_avg = gpu_samples(12)
    if open_avg - closed_avg > 5:
        raise CheckFail(f"idle GPU load {open_avg:.1f}% with the page open, {closed_avg:.1f}% closed (over 5 points)")
    return f"idle GPU {open_avg:.1f}% open, {closed_avg:.1f}% closed"


WCAG_NAMES_JS = """() => {
  const out = [];
  for (const e of document.querySelectorAll('button,a[href],input,textarea,select,[role=button],[role=link],[role=checkbox],[role=switch]')) {
    const r = e.getBoundingClientRect();
    const cs = getComputedStyle(e);
    if (r.width === 0 || r.height === 0 || cs.visibility === 'hidden' || cs.display === 'none') continue;
    const byId = e.id ? document.querySelector('label[for="' + e.id + '"]') : null;
    const labelledBy = e.getAttribute('aria-labelledby');
    const name = (e.getAttribute('aria-label') || (labelledBy && document.getElementById(labelledBy)?.innerText)
      || e.innerText || e.value || e.placeholder || (byId && byId.innerText) || e.title || '').trim();
    if (!name) out.push('unnamed ' + e.tagName);
    if (r.width < 24 || r.height < 24) out.push('target ' + Math.round(r.width) + 'x' + Math.round(r.height) + ' "' + name.slice(0, 30) + '"');
  }
  return out;
}"""

WCAG_CONTRAST_JS = """() => {
  const parse = s => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;
    const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const bgOf = el => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor);
    if (c && c.a > 0.5) return c; } return {r: 255, g: 255, b: 255, a: 1}; };
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const texts = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
    if (!texts.length) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (cs.visibility === 'hidden' || cs.display === 'none' || r.width === 0 || r.height === 0) continue;
    const fg = parse(cs.color); if (!fg) continue;
    const a = lum(fg), b = lum(bgOf(el));
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const size = parseFloat(cs.fontSize), weight = parseInt(cs.fontWeight, 10) || 400;
    const need = (size >= 24 || (size >= 18.66 && weight >= 700)) ? 3 : 4.5;
    if (ratio < need) bad.push(ratio.toFixed(2) + ':1 "' + texts.map(n => n.textContent.trim()).join(' ').slice(0, 30) + '"');
  }
  return bad;
}"""


def check_12_wcag(r):
    page = r.page
    problems = []
    page.set_viewport_size(VIEWPORT)
    page.reload()
    page.wait_for_load_state("load")
    names_and_targets = page.evaluate(WCAG_NAMES_JS)
    if names_and_targets:
        problems.append("names/targets: " + "; ".join(names_and_targets[:6]))
    tab_until(page, "Monitor")
    outline = page.evaluate("() => { const s = getComputedStyle(document.activeElement); "
                            "return s.outlineStyle + ' ' + s.boxShadow; }")
    if outline.startswith("none") and outline.endswith("none"):
        problems.append("focus is not visible on the Monitor control")
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        page.wait_for_timeout(300)
        low = page.evaluate(WCAG_CONTRAST_JS)
        if low:
            problems.append(f"{scheme} contrast below AA: " + "; ".join(low[:4]))
    page.emulate_media(color_scheme="light", reduced_motion="reduce")
    page.wait_for_timeout(300)
    click(page, "Chat")
    wave = page.locator(f'{PANE} svg[aria-label^="Tokens per second"]').first
    need(page.get_by_role("button", name="Pause", exact=True), "'Pause' control (WCAG 2.2.2)")
    page.get_by_role("button", name="Pause", exact=True).click()
    frozen_a = wave.evaluate("e => e.innerHTML")
    page.wait_for_timeout(900)
    if wave.evaluate("e => e.innerHTML") != frozen_a:
        problems.append("Pause did not stop the wave")
    page.get_by_role("button", name="Resume", exact=True).click()
    page.emulate_media(reduced_motion="no-preference")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    scroll_w = page.evaluate("document.documentElement.scrollWidth")
    if scroll_w > 390:
        problems.append(f"sideways scroll at 390px: {scroll_w}px wide")
    page.set_viewport_size(VIEWPORT)
    if problems:
        raise CheckFail("; ".join(problems))
    return "names and 24px targets OK; focus visible; contrast OK in light and dark; Pause works; no 390px scroll"


def check_13_suite_and_arch(r):
    del r  # the scripts below need no browser
    for script in ("scripts/check_arch.py", "scripts/check_root_imports.py"):
        out = subprocess.run([sys.executable, script], cwd=WORKTREE, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=300,
                             env={**os.environ, "PYTHONUTF8": "1"})
        if out.returncode != 0:
            raise CheckFail(f"{script} exit {out.returncode}: {(out.stdout + out.stderr).strip()[-160:]}")
    raise Skip("the two scripts pass; the full suite and CI are the coordinator's to run, not this script's")


def check_14_reviewer_accepts(r):
    del r
    raise Skip("needs a fresh reviewer to compare screenshots with mockup/screens; this script only saves them "
               "in the run folder's screens/ subfolder")


CHECKS = [
    (1, "speed, context, graphics card load and memory on five screens, no scroll", check_01_layout),
    (2, "every menu item, button and form works by click and by keyboard", check_02_click_and_keyboard),
    (3, "switch model mid-chat: next request goes to model 2 with chat and notes", check_03_switch_model_keeps_chat),
    (4, "fridge note is in the captured request, gone after Take down", check_04_fridge_note_in_request),
    (5, "New chat sends no old messages; archive and bring back survive restart", check_05_new_chat_and_archive),
    (6, "old-format persona folder opens with every message and fact", check_06_old_format_folder),
    (7, "waves: known peak drawn, idle flat, missing reading 'not reported'", check_07_waves),
    (8, "Monitor shows speed, context, time split, spill, settings, health, requests", check_08_monitor),
    (9, "agent request text off by default; no prompt text in logs or files", check_09_agent_text_off_and_no_logs),
    (10, "island: model hash unchanged, renders, moves, stops drawing when hidden", check_10_island),
    (11, "idle graphics card load with page open within 5 points of closed", check_11_idle_gpu),
    (12, "WCAG 2.2 AA: names, 24px targets, focus, contrast light and dark, reduced motion, Pause, 390px", check_12_wcag),
    (13, "full suite: check_arch and check_root_imports green", check_13_suite_and_arch),
    (14, "fresh reviewer returns ACCEPT on screenshots", check_14_reviewer_accepts),
]


def first_line(error, limit=200):
    return (str(error).splitlines() or [""])[0][:limit]


def report(number, name, check, run):
    try:
        run.fresh_page()
    except (PlaywrightError, PlaywrightTimeout, RuntimeError, OSError) as error:
        return f"FAIL {number} {name}: no fresh page for this check: {first_line(error, 160)}"
    try:
        return f"PASS {number} {name}: {check(run)}"
    except Skip as skipped:
        return f"SKIP {number} {name}: {skipped}"
    except CheckFail as failed:
        return f"FAIL {number} {name}: {failed}"
    except (PlaywrightError, PlaywrightTimeout, RuntimeError, OSError, ValueError, KeyError, TypeError) as error:
        return f"FAIL {number} {name}: {type(error).__name__}: {first_line(error)}"


def main():
    lines = []
    try:
        run = Run()
    except (RuntimeError, OSError, PlaywrightError) as error:
        for number, name, _check in CHECKS:
            lines.append(f"FAIL {number} {name}: the run could not start: {first_line(error, 160)}")
        for line in lines:
            print(line, flush=True)
        return 1
    try:
        for number, name, check in CHECKS:
            line = report(number, name, check, run)
            lines.append(line)
            print(line, flush=True)
    finally:
        run.close()
    print(f"screens and logs: {run.home}", flush=True)
    return 1 if any(line.startswith("FAIL") for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main())

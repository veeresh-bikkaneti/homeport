"""Record the Homeport demo from a real run: python scripts/record_demo.py

It starts Homeport (or borrows the one already running), sends one fixed chat through the pass-through to your current
model, types help and test on the page, and saves site/public/media/brag.mp4 and brag.jpg. Nothing is staged. If
Ollama is quiet or the model is missing, you get one line and no recording. It asks before installing anything, and it
never downloads a model.
"""
import importlib
import importlib.util
import os
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agl.app import homeport_life as life_app  # noqa: E402
from agl.platform import homeport_life as life  # noqa: E402
from agl.platform import ollama, process  # noqa: E402
from agl.platform import state as ledger  # noqa: E402

PROMPT = "Write a Python function that reverses a string."
OLLAMA = "http://127.0.0.1:11434"
MAX_SECONDS = 60
MAX_BYTES = 8_000_000
SIZE = {"width": 1280, "height": 720}
CRFS = (26, 30, 34, 38)  # H.264 quality, best first: a bigger number is a smaller file
CHAT_TIMEOUT_S = 180
TEST_WAIT_MS = 25_000
LATE_TRIES = 100  # looks for a Homeport that is slow to arrive ...
LATE_STEP = 0.6  # ... and the sleep between them: a minute in all
MEDIA = ROOT / "site" / "public" / "media"
WORK = ROOT / ".ai-context" / "demo"  # ignored by git: raw video, drafts and the frames to look at
TEST_RUNNING = "The agent test was still running when the recording ended, so the site's video is unchanged."
STILL_COMING = "Homeport still hasn't shown up. If it appears later, run python homeport.py stop."
NO_OLLAMA = "Ollama isn't answering on 127.0.0.1:11434, so nothing was recorded. Start Ollama and run this again."
NO_MODEL = "No model is installed in Ollama, so nothing was recorded. This script never downloads one."
NO_PICK = "No current model is saved yet, so nothing was recorded. Run python run.py once to pick one."
MISSING_MODEL = "{name} isn't installed in Ollama, so nothing was recorded. This script never downloads one."


def _say(line):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def pick_model(wanted, installed):
    """(model, None) for the current model when Ollama has it, else (None, the one line saying why not)."""
    if not installed:
        return None, NO_MODEL
    if not wanted:
        return None, NO_PICK
    for name in (wanted.lower(), f"{wanted.lower()}:latest"):
        if name in installed:
            return name, None
    return None, MISSING_MODEL.format(name=wanted)


def ensure_tool(present, question, install, missing, ask, say):
    """True when the tool is there. When it isn't, ask first; anything but yes installs nothing."""
    if present():
        return True
    try:
        answer = ask(f"{question} [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        install()
        if present():
            return True
    say(missing)
    return False


def _has_playwright():
    importlib.invalidate_caches()
    return importlib.util.find_spec("playwright") is not None


def _has_chromium():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        return Path(p.chromium.executable_path).is_file()


def _has_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _install_ffmpeg():
    if os.name == "nt":
        process.call(["winget", "install", "--id", "Gyan.FFmpeg", "-e"])


def ready_tools(ask, say):
    """Playwright, its Chromium and ffmpeg, in that order, each behind its own question."""
    steps = (
        (_has_playwright, "Playwright is missing. Install it with pip?",
         lambda: process.call([sys.executable, "-m", "pip", "install", "playwright"]),
         "Playwright is still missing, so nothing was recorded."),
        (_has_chromium, "Playwright's Chromium is missing. Download it?",
         lambda: process.call([sys.executable, "-m", "playwright", "install", "chromium"]),
         "Playwright's Chromium is still missing, so nothing was recorded."),
        (_has_ffmpeg, "ffmpeg is missing. Install it (winget on Windows)?", _install_ffmpeg,
         "ffmpeg still isn't on PATH, so nothing was recorded. Install it, open a new terminal and run this again."),
    )
    return all(ensure_tool(*step, ask, say) for step in steps)


def fits(seconds, size):
    return seconds <= MAX_SECONDS and size <= MAX_BYTES


def encode_args(ffmpeg, source, target, crf):
    """webm to a silent H.264 mp4 at 1280x720, cut at 60 seconds."""
    return [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-t", str(MAX_SECONDS),
            "-vf", f"scale={SIZE['width']}:{SIZE['height']}", "-c:v", "libx264", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(target)]


def convert(encode, measure):
    """Encode, then lower the quality until the file is short and small enough. False when none of them is."""
    for crf in CRFS:
        encode(crf)
        if fits(*measure()):
            return True
    return False


def _seconds(path):
    out = process.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1:nk=1", str(path)], text=True)
    return float(out.strip())


def _frame(source, at, target):
    process.check_call(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(source),
                        "-frames:v", "1", "-q:v", "3", str(target)])


def chat_body(model):
    return {"model": model, "messages": [{"role": "user", "content": PROMPT}], "stream": False}


def drop_credit(page):
    """The old video had music that needed a credit line. The new one is silent, so the line goes with it."""
    return re.sub(r' *<p class="credit">Music:.*?</p>\n', "", page)


class StillRunning(Exception):
    """The scene ended before the agent test did, so the film has no ending."""


def _type(page, words):
    box = page.locator("form[data-cmd-form] input[name=line]")
    box.click()
    box.press_sequentially(words, delay=120)
    box.press("Enter")


def _drive(page, send_chat, say):
    """The scene: one chat, its bar in the timeline, then help and test."""
    page.wait_for_selector("form[data-cmd-form] input")
    page.wait_for_timeout(2000)
    send_chat()
    page.wait_for_selector("[data-req]", timeout=30_000)
    page.wait_for_timeout(3000)
    _type(page, "help")
    page.wait_for_timeout(5000)
    _type(page, "test")
    try:
        page.get_by_text(re.compile("the agent test")).first.wait_for(timeout=TEST_WAIT_MS)
        page.wait_for_timeout(3000)
    except Exception as err:
        raise StillRunning from err


def _film(url, send_chat, say):
    """Open the page at 1280x720 with video on, play the scene, and return the raw webm's path."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport=SIZE, record_video_dir=str(WORK), record_video_size=SIZE)
        page = context.new_page()
        page.goto(url)
        _drive(page, send_chat, say)
        context.close()  # the video file is complete only after this
        path = page.video.path()
        browser.close()
    return Path(path)


def _publish(raw, say):
    """Convert, check, and only then replace the site's video and poster."""
    draft = WORK / "brag.mp4"
    if not convert(lambda crf: process.check_call(encode_args("ffmpeg", raw, draft, crf)),
                   lambda: (_seconds(draft), draft.stat().st_size)):
        say("The video wouldn't fit in 60 seconds and 8 MB, so the site's video is unchanged.")
        return 1
    length = _seconds(draft)
    _frame(draft, length * 0.6, WORK / "brag.jpg")
    for number, share in enumerate((0.2, 0.5, 0.8), 1):
        _frame(draft, length * share, WORK / f"frame{number}.jpg")
    for name in ("brag.mp4", "brag.jpg"):
        shutil.copyfile(WORK / name, MEDIA / name)
    index = ROOT / "site" / "index.html"
    index.write_bytes(drop_credit(index.read_bytes().decode("utf-8").replace("\r\n", "\n")).encode("utf-8"))
    say(f"Saved site/public/media/brag.mp4 ({length:.0f} s, {draft.stat().st_size / 1e6:.1f} MB) and brag.jpg.")
    say("Before you commit, look at the poster and frame1.jpg to frame3.jpg in .ai-context/demo.")
    return 0


def _running():
    saved = life.read_state()
    return bool(saved and life.pid_alive(saved.get("pid")) and life.healthy(saved.get("page_port")))


def _stop_ours():
    saved = life.read_state()
    if saved and not life.request_stop(saved):
        life.signal_stop(saved["pid"])


def _stop_late(say):
    """A Homeport that missed ensure()'s deadline is still ours: wait for it, then stop it."""
    for _ in range(LATE_TRIES):
        if life.read_state():
            _stop_ours()
            return
        time.sleep(LATE_STEP)
    say(STILL_COMING)


def record(model, say):
    """Start (or borrow) Homeport, film the scene, and stop only a Homeport this run started."""
    ours = not _running()
    links = []  # the one-time link Homeport would open; the recorder's own browser uses it
    url = life_app.ensure(life, open_browser=links.append, sleep=time.sleep, out=say)
    if url is None:
        if ours:
            _stop_late(say)
        return 1
    try:
        port = (life.read_state() or {}).get("pass_port")
        if not port:
            say("Homeport has no pass-through running, so nothing was recorded.")
            return 1
        say(f"Loading {model}, then recording. Give it a minute or two.")
        ollama.preload(model, "5m", OLLAMA)
        WORK.mkdir(parents=True, exist_ok=True)
        chat = f"http://127.0.0.1:{port}/v1/chat/completions"
        raw = _film(links[-1] if links else url, lambda: ollama.chat_json(chat, chat_body(model), timeout=CHAT_TIMEOUT_S), say)
        return _publish(raw, say)
    except StillRunning:
        say(TEST_RUNNING)
        return 1
    except Exception as err:  # one plain line beats a stack trace; the site's video is untouched
        say(f"The recording stopped: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else 'no details'}")
        return 1
    finally:
        if ours:
            _stop_ours()


def _answers():
    return ollama.check_service(OLLAMA)


def _installed():
    return ollama.installed_models(OLLAMA)


def _wanted():
    ledger.load_env(ROOT / ".env")
    return os.environ.get("LOCAL_LLM_MODEL", "").strip()


def main(say=_say, ask=None, answers=_answers, installed=_installed, wanted=_wanted, tools=ready_tools, shoot=record):
    ask = ask or input
    if not answers():
        say(NO_OLLAMA)
        return 1
    model, why = pick_model(wanted(), installed())
    if why:
        say(why)
        return 1
    if not tools(ask, say):
        return 1
    return shoot(model, say)


if __name__ == "__main__":
    sys.exit(main())

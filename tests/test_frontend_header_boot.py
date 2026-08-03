"""Static regression tests for quick task 260803-q9p.

Bug locked here: `frontend/index.html`'s header markup carried the own-bot
wizard title ("Свой бот") and its "Шаг 1 из 7" subtitle as static text, so
on EVERY Mini App open (platform bot, blogger's white-label bot, subscriber
deep link) that wrong title/subtitle painted for a fraction of a second
before `initApp()`'s `/api/blogger/settings` round trip resolved and called
`showScreen()`. Same defect class applied to the in-header back chevron,
which was unconditionally visible in markup before the router decided
whether the current screen has a back destination.

Invariant this test locks: `showScreen()` in `frontend/app.js` is the ONLY
writer of `#header-title` / `#header-subtitle` text and of the
`#back-button` hidden state. No static default in `index.html` may compete
with it. Sync, fixture-free, no `app.*` import -- `tests/conftest.py`'s
autouse DB fixtures are pytest_asyncio fixtures under `asyncio_mode =
strict` and do not apply to plain sync tests, so this file needs no
Postgres and runs in milliseconds.
"""
import re
from pathlib import Path

INDEX_HTML_PATH = Path(__file__).resolve().parents[1] / "frontend" / "index.html"
APP_JS_PATH = Path(__file__).resolve().parents[1] / "frontend" / "app.js"

INDEX_HTML = INDEX_HTML_PATH.read_text(encoding="utf-8")
APP_JS = APP_JS_PATH.read_text(encoding="utf-8")

# Built from parts (Cyrillic "Шаг" / "из" words), never as one fixed full
# literal phrase -- so this test file itself can never become the thing
# that trips a file-level grep gate for the step-counter text elsewhere.
_STEP_WORD = "Шаг"
_OF_WORD = "из"
STEP_COUNTER_RE = re.compile(_STEP_WORD + r"\s+\d+\s+" + _OF_WORD + r"\s+\d+")


def _get_element_inner_text(html, tag, element_id):
    """Return the inner text of `<tag ... id="element_id" ...>...</tag>`.

    Attribute order (class before/after id) is not assumed -- matches the
    real markup where order differs between elements.
    """
    pattern = re.compile(
        r"<%s\b[^>]*id=\"%s\"[^>]*>(.*?)</%s>" % (tag, re.escape(element_id), tag),
        re.DOTALL,
    )
    match = pattern.search(html)
    assert match, f"#{element_id} ({tag}) element not found in index.html"
    return match.group(1)


def _get_opening_tag(html, tag, element_id):
    pattern = re.compile(r"<%s\b[^>]*id=\"%s\"[^>]*>" % (tag, re.escape(element_id)))
    match = pattern.search(html)
    assert match, f"#{element_id} ({tag}) opening tag not found in index.html"
    return match.group(0)


def _classes_of(opening_tag):
    class_match = re.search(r'class="([^"]*)"', opening_tag)
    assert class_match, f"no class attribute found on tag: {opening_tag}"
    return class_match.group(1).split()


def test_header_title_starts_empty():
    text = _get_element_inner_text(INDEX_HTML, "div", "header-title")
    assert text.strip() == "", (
        f"#header-title must be empty in static markup (showScreen() is the "
        f"only writer), found: {text!r}"
    )


def test_header_subtitle_starts_empty():
    text = _get_element_inner_text(INDEX_HTML, "div", "header-subtitle")
    assert text.strip() == "", (
        f"#header-subtitle must be empty in static markup (showScreen() is "
        f"the only writer), found: {text!r}"
    )


def test_index_html_has_no_step_counter_text():
    match = STEP_COUNTER_RE.search(INDEX_HTML)
    assert match is None, (
        f"index.html must not contain any static step-counter text, found: "
        f"{match.group(0)!r}"
    )


def test_back_button_starts_hidden():
    tag = _get_opening_tag(INDEX_HTML, "button", "back-button")
    classes = _classes_of(tag)
    assert "hidden" in classes, (
        f"#back-button must carry the 'hidden' class in static markup "
        f"(showScreen() unconditionally toggles it on every screen "
        f"change), found classes: {classes}"
    )


def test_all_sections_start_hidden():
    section_tags = re.findall(r'<section\b[^>]*id="[^"]+"[^>]*>', INDEX_HTML)
    assert section_tags, "no <section id=...> elements found in index.html"

    offenders = []
    for tag in section_tags:
        classes = _classes_of(tag)
        if "hidden" not in classes:
            id_match = re.search(r'id="([^"]+)"', tag)
            offenders.append(id_match.group(1) if id_match else tag)

    assert not offenders, f"sections missing the 'hidden' class: {offenders}"


def test_screen_meta_bot_setup_and_step_subtitles_intact():
    bot_setup_re = re.compile(
        r'bot(?:SetupInstructions|SetupWaiting|SetupAdmin):\s*'
        r'\{\s*title:\s*"Свой бот",\s*subtitle:\s*"' + _STEP_WORD +
        r' \d+ ' + _OF_WORD + r' 7"\s*\}'
    )
    bot_setup_matches = bot_setup_re.findall(APP_JS)
    assert len(bot_setup_matches) == 3, (
        f"expected exactly 3 bot-setup SCREEN_META entries with the own-bot "
        f"title and a step subtitle, found {len(bot_setup_matches)}"
    )

    step_subtitle_re = re.compile(
        r'subtitle:\s*"' + _STEP_WORD + r' \d+ ' + _OF_WORD + r' 7"'
    )
    step_subtitle_matches = step_subtitle_re.findall(APP_JS)
    assert len(step_subtitle_matches) == 7, (
        f"expected exactly 7 step subtitles in SCREEN_META, found "
        f"{len(step_subtitle_matches)}"
    )

    assert 'botSetupEntry !== "onboarding"' in APP_JS, (
        "the botSetupEntry !== \"onboarding\" blanking guard in showScreen() "
        "must remain intact (Settings -> own-bot row re-entry relies on it)"
    )


def test_build_id_consistent_across_all_four_references():
    meta_match = re.search(
        r'<meta name="app-build" content="([^"]+)"', INDEX_HTML
    )
    assert meta_match, "app-build meta tag not found in index.html"
    build_id = meta_match.group(1)

    styles_match = re.search(
        r'<link rel="stylesheet" href="/styles\.css\?v=([^"]+)"', INDEX_HTML
    )
    assert styles_match, "styles.css cache-bust query string not found"
    assert styles_match.group(1) == build_id, (
        f"styles.css ?v= ({styles_match.group(1)!r}) must match app-build "
        f"meta ({build_id!r})"
    )

    app_js_match = re.search(
        r'<script src="/app\.js\?v=([^"]+)"></script>', INDEX_HTML
    )
    assert app_js_match, "app.js cache-bust query string not found"
    assert app_js_match.group(1) == build_id, (
        f"app.js ?v= ({app_js_match.group(1)!r}) must match app-build meta "
        f"({build_id!r})"
    )

    marker_match = re.search(
        r'<div id="build-marker"[^>]*>build ([^<]+)</div>', INDEX_HTML
    )
    assert marker_match, "#build-marker element not found"
    assert marker_match.group(1) == build_id, (
        f"#build-marker text ({marker_match.group(1)!r}) must match "
        f"app-build meta ({build_id!r})"
    )

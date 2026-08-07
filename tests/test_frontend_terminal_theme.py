"""Static regression tests for Phase 6 (dark terminal reskin of the Mini App).

`styles.css` and `index.html` are repainted across this phase; `app.js` is
never touched (06-CONTEXT.md `<domain>`). Since a purely-visual reskin's only
way to break the product is severing a DOM reference `app.js` relies on --
an id, a JS-toggled class, or a queried selector -- this module locks that
contract loudly, before any markup edit lands, rather than letting it fail
silently at runtime as a dead screen.

Sync, fixture-free, no `app.*` import -- mirrors
`tests/test_frontend_header_boot.py` exactly (module-level file reads via
`Path(__file__).resolve().parents[1]`, `encoding="utf-8"`), so
`tests/conftest.py`'s autouse `pytest_asyncio` DB fixtures (under
`asyncio_mode = strict`) never bind and this module needs no Postgres.

Later plans in this phase (06-02, 06-03) append tests to this same module as
their own new markup/CSS lands -- do not add assertions here for components
that do not exist yet.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML_PATH = REPO_ROOT / "frontend" / "index.html"
APP_JS_PATH = REPO_ROOT / "frontend" / "app.js"
STYLES_CSS_PATH = REPO_ROOT / "frontend" / "styles.css"

INDEX_HTML = INDEX_HTML_PATH.read_text(encoding="utf-8")
APP_JS = APP_JS_PATH.read_text(encoding="utf-8")
STYLES_CSS = STYLES_CSS_PATH.read_text(encoding="utf-8")


def _get_opening_tag(html, tag, element_id):
    pattern = re.compile(r"<%s\b[^>]*id=\"%s\"[^>]*>" % (tag, re.escape(element_id)))
    match = pattern.search(html)
    assert match, f"#{element_id} ({tag}) opening tag not found in index.html"
    return match.group(0)


def _classes_of(opening_tag):
    class_match = re.search(r'class="([^"]*)"', opening_tag)
    assert class_match, f"no class attribute found on tag: {opening_tag}"
    return class_match.group(1).split()


# The 19 <section> ids this phase's In-Scope Screen Contract marks with
# `terminal-scope` (06-01-PLAN.md "In-Scope Screen Contract").
IN_SCOPE_SECTION_IDS = frozenset(
    {
        # Onboarding (6)
        "channel-list-section",
        "empty-state-section",
        "about-section",
        "price-section",
        "compliance-section",
        "published-section",
        # Settings (9)
        "settings-section",
        "price-edit-section",
        "about-edit-section",
        "settings-compliance-section",
        "background-edit-section",
        "bot-setup-instructions-section",
        "bot-setup-waiting-section",
        "bot-setup-admin-section",
        "bot-setup-done-section",
        # Dashboard (2)
        "dashboard-section",
        "subscribers-section",
        # Subscriber offer (2)
        "offer-section",
        "offer-fulltext-section",
    }
)
assert len(IN_SCOPE_SECTION_IDS) == 19

# The 6 <section> ids that must NEVER receive terminal-scope this phase.
OUT_OF_SCOPE_SECTION_IDS = frozenset(
    {
        "payment-section",
        "status-section",
        "cabinet-section",
        "cabinet-empty-section",
        "subscription-section",
        "support-section",
    }
)

# The five custom properties applyTelegramTheme() (app.js) overwrites live
# from tg.themeParams -- their pre-phase literal fallback values.
RUNTIME_SYNCED_TOKENS = {
    "--color-bg": "#EFEFF4",
    "--color-card": "#FFFFFF",
    "--color-accent": "#007AFF",
    "--color-text": "#000000",
    "--color-text-secondary": "rgba(60, 60, 67, 0.6)",
}


def test_every_app_js_element_id_exists_in_index_html():
    app_js_ids = set(re.findall(r'getElementById\(\s*"([^"]+)"\s*\)', APP_JS))
    assert len(app_js_ids) == 165, (
        f"expected exactly 165 distinct getElementById ids in app.js -- a "
        f"changed count means a call site was added or removed; update this "
        f"guard deliberately, not incidentally, found {len(app_js_ids)}"
    )

    html_ids = set(re.findall(r'id="([^"]+)"', INDEX_HTML))
    missing = sorted(app_js_ids - html_ids)
    assert not missing, (
        f"app.js references getElementById ids missing from index.html "
        f"(a reskin edit severed a DOM reference): {missing}"
    )


def test_app_js_classlist_literals_still_styled_or_structural():
    expected = {
        "channel-row--selected",
        "hidden",
        "invisible",
        "offer-section--has-bg",
        "setup-step--done",
        "skeleton",
        "toggle--disabled",
        "toggle--on",
    }
    found = set(
        re.findall(r'classList\.(?:add|remove|toggle|contains)\(\s*"([^"]+)"', APP_JS)
    )
    assert found == expected, (
        f"app.js classList literal set changed -- expected {sorted(expected)}, "
        f"found {sorted(found)}"
    )

    missing_from_css = sorted(literal for literal in expected if literal not in STYLES_CSS)
    assert not missing_from_css, (
        f"classList literals no longer appear as a selector token in "
        f"styles.css (a reskin edit renamed a JS-toggled class): {missing_from_css}"
    )


def test_app_js_query_selectors_still_present_in_markup():
    expected = {".channel-row", ".list-row__icon", ".setup-step[data-step]"}
    found = set(re.findall(r'\.querySelector(?:All)?\(\s*"([^"]+)"', APP_JS))
    assert found == expected, (
        f"app.js querySelector/querySelectorAll literal set changed -- "
        f"expected {sorted(expected)}, found {sorted(found)}"
    )

    # .channel-row is never present in *static* index.html -- app.js creates
    # channel rows dynamically (li.className = "channel-row", line ~819) and
    # then queries them back via .channel-row. The literal never occurs in
    # markup, so the meaningful guard here is that the class is still styled
    # (styles.css) rather than searching for it in index.html.
    assert ".channel-row" in STYLES_CSS, (
        "styles.css no longer styles .channel-row (app.js dynamically "
        "creates elements with this class and queries them via .channel-row)"
    )
    assert "list-row__icon" in INDEX_HTML, (
        "index.html no longer has a list-row__icon class token (app.js "
        "queries .list-row__icon)"
    )
    assert "data-step=" in INDEX_HTML, (
        "index.html no longer has a data-step attribute (app.js queries "
        ".setup-step[data-step])"
    )


def test_terminal_scope_marks_exactly_the_in_scope_sections():
    section_tags = re.findall(r'<section\b[^>]*id="[^"]+"[^>]*>', INDEX_HTML)
    assert section_tags, "no <section id=...> elements found in index.html"

    classes_by_id = {}
    for tag in section_tags:
        id_match = re.search(r'id="([^"]+)"', tag)
        classes_by_id[id_match.group(1)] = _classes_of(tag)

    offenders = []
    scoped_count = 0
    for section_id, classes in classes_by_id.items():
        has_scope = "terminal-scope" in classes
        if has_scope:
            scoped_count += 1
        if section_id in IN_SCOPE_SECTION_IDS and not has_scope:
            offenders.append(f"{section_id}: missing terminal-scope")
        if section_id in OUT_OF_SCOPE_SECTION_IDS and has_scope:
            offenders.append(f"{section_id}: must not carry terminal-scope")
        if section_id == "setup-checklist" and has_scope:
            offenders.append(
                "setup-checklist: must not carry terminal-scope (nested inside "
                "settings-section, already covered as a descendant)"
            )

    assert not offenders, f"terminal-scope scoping violations: {offenders}"
    assert scoped_count == 19, (
        f"expected exactly 19 <section> elements carrying terminal-scope, "
        f"found {scoped_count}"
    )


def test_all_sections_still_start_hidden():
    section_tags = re.findall(r'<section\b[^>]*id="[^"]+"[^>]*>', INDEX_HTML)
    assert section_tags, "no <section id=...> elements found in index.html"

    offenders = []
    for tag in section_tags:
        classes = _classes_of(tag)
        if "hidden" not in classes:
            id_match = re.search(r'id="([^"]+)"', tag)
            offenders.append(id_match.group(1) if id_match else tag)

    assert not offenders, f"sections missing the 'hidden' class: {offenders}"


def test_runtime_synced_tokens_are_not_repainted_dark():
    for token, expected_value in RUNTIME_SYNCED_TOKENS.items():
        pattern = re.compile(re.escape(token) + r":\s*([^;]+);")
        match = pattern.search(STYLES_CSS)
        assert match, f"{token} declaration not found in styles.css :root"
        actual_value = match.group(1).strip()
        assert actual_value == expected_value, (
            f"{token} must stay byte-identical to its pre-phase literal -- "
            f"applyTelegramTheme() overwrites it live from tg.themeParams on "
            f"load and on every themeChanged event, so a dark value here "
            f"would be clobbered or cause a flicker/revert. Expected "
            f"{expected_value!r}, found {actual_value!r}"
        )

    terminal_token_names = set(re.findall(r"(--color-terminal-[a-z-]+):", STYLES_CSS))
    collisions = terminal_token_names & set(RUNTIME_SYNCED_TOKENS)
    assert not collisions, (
        f"a --color-terminal-* declaration reuses a runtime-synced token "
        f"name: {collisions}"
    )


def test_no_decorative_file_path_label_matches_a_real_repo_path():
    labels = re.findall(r"~/[A-Za-z0-9_./-]+", INDEX_HTML)
    offenders = []
    for label in labels:
        relative = label[2:]  # strip leading "~/"
        if (REPO_ROOT / relative).exists():
            offenders.append(label)

    assert not offenders, (
        f"decorative file-path label(s) resolve to a real repo path, "
        f"leaking repo structure and implying navigability that does not "
        f"exist: {offenders}"
    )

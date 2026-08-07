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
    # 166, not the phase's original 165: the post-launch loading-cursor fix added
    # one new getElementById("app-loading") call site (hideAllSections()). This is
    # a deliberate, tracked addition -- update this guard deliberately, not
    # incidentally, if the count changes again.
    assert len(app_js_ids) == 166, (
        f"expected exactly 166 distinct getElementById ids in app.js -- a "
        f"changed count means a call site was added or removed; update this "
        f"guard deliberately, not incidentally, found {len(app_js_ids)}"
    )

    html_ids = set(re.findall(r'id="([^"]+)"', INDEX_HTML))
    missing = sorted(app_js_ids - html_ids)
    assert not missing, (
        f"app.js references getElementById ids missing from index.html "
        f"(a reskin edit severed a DOM reference): {missing}"
    )


def test_app_loading_cursor_visible_by_default_and_hidden_by_hideallsections():
    # The loading cursor must NOT start .hidden -- it exists precisely to be
    # visible during the gap before initApp() picks a real screen.
    match = re.search(r'<div id="app-loading"([^>]*)>', INDEX_HTML)
    assert match, "expected a <div id=\"app-loading\"> in index.html"
    opening_tag_attrs = match.group(1)
    assert "terminal-scope" in opening_tag_attrs, (
        "app-loading must carry the terminal-scope class so the dark canvas "
        "paints from the first frame, before initApp() resolves"
    )
    assert "hidden" not in re.findall(r'class="([^"]*)"', opening_tag_attrs + ">")[0].split(), (
        "app-loading must not start .hidden -- it is the pre-content loading state"
    )

    # hideAllSections() must hide it, exactly like every real section, so it never
    # lingers behind (or reappears over) a real screen.
    hide_fn_match = re.search(r"function hideAllSections\(\) \{([\s\S]*?)\n  \}", APP_JS)
    assert hide_fn_match, "expected a hideAllSections() function in app.js"
    assert re.search(r'appLoadingEl\.classList\.add\(\s*"hidden"\s*\)', hide_fn_match.group(1)), (
        "hideAllSections() must hide #app-loading (via appLoadingEl) alongside "
        "every real section"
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


def _strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _css_selector_body_pairs(css):
    """Approximate (selector, body) pairs for every leaf rule in styles.css.

    Strips comments, then drops `@media (...) {` wrapper openings (this
    file's only nesting -- the reduced-motion guards) so the inner rule's
    selector/body still split cleanly on the next top-level `{`/`}` pair.
    Not a general CSS parser -- sufficient for this file's flat, hand-authored
    shape (mirrors this module's existing regex-over-source-text approach
    rather than introducing a CSS parsing dependency).
    """
    text = _strip_css_comments(css)
    text = re.sub(r"@media[^{]*\{", "", text)
    pairs = []
    for chunk in text.split("}"):
        if "{" not in chunk:
            continue
        selector, body = chunk.split("{", 1)
        pairs.append((selector.strip(), body))
    return pairs


# Terminal-chrome placement contract (06-02-PLAN.md) -- one occurrence per
# in-scope screen/panel, disambiguated by id where a screen has more than
# one .card-white.
EXPECTED_CHROME_PATH_COUNTS = {
    "~/settings/config.json": 7,
    "~/offer/terms.md": 2,
    "~/onboarding/channels.ts": 1,
    "~/onboarding/about.md": 1,
    "~/onboarding/pricing.json": 1,
    "~/onboarding/compliance.env": 1,
    "~/onboarding/deploy.log": 1,
    "~/dashboard/revenue.ts": 1,
    "~/dashboard/period.ts": 1,
    "~/dashboard/subscribers.ts": 1,
}


def test_terminal_chrome_rows_match_the_placement_contract():
    assert INDEX_HTML.count('class="terminal-chrome"') == 17
    assert INDEX_HTML.count("terminal-chrome__path") == 17
    assert len(re.findall(r"terminal-chrome__dot ", INDEX_HTML)) == 51

    labels = re.findall(r'terminal-chrome__path">([^<]*)<', INDEX_HTML)
    counts = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    assert counts == EXPECTED_CHROME_PATH_COUNTS, (
        f"terminal-chrome__path label multiset changed -- expected "
        f"{EXPECTED_CHROME_PATH_COUNTS}, found {counts}"
    )

    chrome_tags = re.findall(r'<div class="terminal-chrome"[^>]*>', INDEX_HTML)
    assert len(chrome_tags) == 17
    for tag in chrome_tags:
        assert 'aria-hidden="true"' in tag, f"chrome row missing aria-hidden: {tag}"
        for forbidden in ("role=", "tabindex=", "href=", "onclick="):
            assert forbidden not in tag, f"chrome row carries {forbidden}: {tag}"


def test_pulse_dot_is_dashboard_revenue_only():
    assert INDEX_HTML.count("pulse-dot") == 1

    dashboard_start = INDEX_HTML.index('<section id="dashboard-section"')
    next_section = INDEX_HTML.index("<section", dashboard_start + 1)
    dashboard_slice = INDEX_HTML[dashboard_start:next_section]
    assert "pulse-dot" in dashboard_slice, (
        "pulse-dot span is not inside dashboard-section"
    )

    for line in INDEX_HTML.splitlines():
        if "pulse-dot" in line:
            assert "dashboard-metric-joined" not in line
            assert "dashboard-metric-left" not in line


def test_pulse_animation_respects_reduced_motion():
    assert "@keyframes pulse-dot-glow" in STYLES_CSS

    media_blocks = re.findall(
        r"@media \(prefers-reduced-motion: reduce\) \{(.*?)\n\}",
        STYLES_CSS,
        re.S,
    )
    assert any(
        ".pulse-dot" in block and "animation: none" in block
        for block in media_blocks
    ), "no prefers-reduced-motion block sets .pulse-dot { animation: none }"

    # 3, not the phase's original 2 (pre-existing screen-enter guard + pulse-dot):
    # the post-launch loading-cursor fix added a third prefers-reduced-motion
    # block for .app-loading__cursor's blink animation.
    assert STYLES_CSS.count("prefers-reduced-motion") == 3


def test_status_badge_pill_preserved_outside_terminal_scope():
    base_match = re.search(r"^\.status-badge \{([^}]*)\}", STYLES_CSS, re.M)
    assert base_match, "base .status-badge rule not found"
    base_body = base_match.group(1)
    for expected in ("border-radius: 999px", "text-transform: uppercase", "padding: 4px 10px"):
        assert expected in base_body, (
            f"base .status-badge rule no longer declares {expected!r} -- "
            f"the reskin must not touch the shared pill"
        )

    for variant in ("success", "warning", "neutral", "destructive"):
        variant_match = re.search(
            r"^\.status-badge--%s \{([^}]*)\}" % variant, STYLES_CSS, re.M
        )
        assert variant_match, f"base .status-badge--{variant} rule not found"
        assert f"--color-badge-{variant}" in variant_match.group(1), (
            f".status-badge--{variant} no longer references its "
            f"--color-badge-{variant}-* token pair"
        )

    for pseudo in ("::before", "::after"):
        for match in re.finditer(re.escape(f".status-badge{pseudo}"), STYLES_CSS):
            preceding = STYLES_CSS[max(0, match.start() - len(".terminal-scope ")) : match.start()]
            assert preceding == ".terminal-scope ", (
                f"unscoped .status-badge{pseudo} rule found -- every bracket "
                f"pseudo-element must be .terminal-scope prefixed"
            )


def test_reserved_accent_is_not_over_applied():
    total = STYLES_CSS.count("var(--color-terminal-accent)")
    assert total == 2, (
        f"var(--color-terminal-accent) must occur exactly twice (pulse dot "
        f"background, focused-input border) -- found {total}"
    )

    matched = 0
    for selector, body in _css_selector_body_pairs(STYLES_CSS):
        occurrences = body.count("var(--color-terminal-accent)")
        if occurrences:
            matched += occurrences
            assert ".pulse-dot" in selector or ":focus" in selector, (
                f"var(--color-terminal-accent) used outside .pulse-dot/:focus "
                f"rules: selector={selector!r}"
            )
    assert matched == 2


def test_shared_base_rules_untouched_by_the_reskin():
    expectations = {
        r"^\.card-white \{([^}]*)\}": "background: var(--color-card)",
        r"^\.channel-list \{([^}]*)\}": "background: var(--color-card)",
        r"^\.setup-checklist \{([^}]*)\}": "background: var(--color-card)",
        r"^\.dashboard-sub-list \{([^}]*)\}": "box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06)",
    }
    for pattern, expected_declaration in expectations.items():
        match = re.search(pattern, STYLES_CSS, re.M)
        assert match, f"base rule matching {pattern!r} not found"
        assert expected_declaration in match.group(1), (
            f"base rule {pattern!r} no longer declares {expected_declaration!r} "
            f"-- every dark repaint this phase adds must be an additive "
            f"scoped override, never an edit to the shared base rule"
        )


def test_terminal_scope_selectors_never_leak_to_out_of_scope_sections():
    for selector, body in _css_selector_body_pairs(STYLES_CSS):
        for section_id in OUT_OF_SCOPE_SECTION_IDS:
            id_selector = f"#{section_id}"
            if id_selector in selector:
                assert "terminal-scope" not in selector, (
                    f"selector combines terminal-scope with out-of-scope "
                    f"section id: {selector!r}"
                )
                assert (
                    "var(--color-terminal-panel)" not in body
                    and "var(--color-terminal-bg)" not in body
                ), (
                    f"out-of-scope section id {section_id!r} styled with a "
                    f"terminal background in selector {selector!r}"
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

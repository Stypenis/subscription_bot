"""Multibank PDF receipt verification tests (260721-md0).

Extends receipt_verification.check_pdf() so a subscriber's OWN bank-app PDF
receipt (T-Bank / Sberbank / Alfa-Bank) auto-verifies correctly, WITHOUT
depending on the blogger issuing a "Мой Налог" чек back. Additive,
zero-regression: tests/test_receipt_flow.py's existing Мой Налог fixtures
are re-asserted unchanged at the bottom of this module (point 7).

The 4 fixture strings below are VERBATIM real bank-issued PDF receipt text
(transcribed by the user this session, GROUND TRUTH per 260721-md0-PLAN.md
Task 3 -- do not paraphrase, do not "clean up" the "i"/"RUR"/newlines).

Blogger fixtures are built purely in-memory (no DB) -- check_pdf() and the
extraction helpers are pure functions that only read attributes off the
blogger object, matching how tests/test_receipt_flow.py's
_seed_blogger_with_channel sets the same fields, just without a session.
"""
from app.db.models import Blogger
from app.services import receipt_verification as rv

# --- Fixture A: T-Bank incoming SBP -----------------------------------
# amount 1000; ref = normalized SBP id "B61991716095650S0B101300" +
# "11810101" (wrapped across two lines); also has "Квитанция №
# 2-2-090-000-339-586-197" (lower priority, not the winning candidate).
# Recipient is not shown in this fixture at all.
FIXTURE_A = (
    "18.07.2026 20:16:13\nСумма 1 000 i\nОперация Пополнение. Система\n"
    "быстрых платежей\n"
    "Статус Успешно\nОтправитель Кермен М.\nТелефон отправителя +7 (909) 976-81-14\n"
    "Банк отправителя Альфа-Банк\nСчет зачисления 408178109000****5044\nИдентификатор\n"
    "операции СБП\nB61991716095650S0B101300\n11810101\nДоговор получателя 5833946246\n"
    "Межбанковский код\n(RRN)\n0009ZTcw51bZ\nСлужба поддержки fb@tbank.ru\n"
    "Квитанция № 2-2-090-000-339-586-197\n"
)
FIXTURE_A_AMOUNT = 1000
FIXTURE_A_REF = "B61991716095650S0B101300" + "11810101"
FIXTURE_A_REF_LABEL = "sbp_identifier"

# --- Fixture B: T-Bank outgoing SBP -------------------------------------
# amount 100; ref = normalized SBP id "A61781736163380H0G100700117" +
# "91103"; recipient masked "Получатель Михаил М." (2-part masked shape).
FIXTURE_B = (
    "27.06.2026 20:36:15\nИтого 100 i\nПеревод По номеру телефона\nСтатус Успешно\nСумма 100 i\n"
    "Комиссия 0 i\nОтправитель Артем Болдырев\nТелефон получателя +7 (977) 665-99-95\n"
    "Получатель Михаил М.\nБанк получателя Сбербанк\nИдентификатор операции\nСБП\n"
    "A61781736163380H0G100700117\n91103\nСчет списания 408178104000****3124\n"
    "Служба поддержки fb@tbank.ru\nПо вопросам зачисления обращайтесь к получателю\n"
    "Квитанция № 1-127-277-096-589\n"
)
FIXTURE_B_AMOUNT = 100
FIXTURE_B_REF = "A61781736163380H0G100700117" + "91103"
FIXTURE_B_REF_LABEL = "sbp_identifier"

# --- Fixture C: Sberbank справка -----------------------------------------
# amount 100; ref = "Код авторизации" 603292 (weakest candidate -- no SBP
# id, no чек/квитанция number at all in this format); full unmasked
# ALL-CAPS name "АРТЕМ АРСЛАНГОВИЧ БОЛДЫРЕВ".
FIXTURE_C = (
    "ПАО «Сбербанк» сообщает, что указанная ниже операция зачисления была\nсовершена по "
    "платёжному счёту *2490, держателем которого является\nАРТЕМ АРСЛАНГОВИЧ БОЛДЫРЕВ\n"
    "Операция совершена\n28 июня 2026 в 13:46\nСтатус операции\nИсполнена\n"
    "Сумма в валюте операции\n100,00 руб.\nСумма в валюте счета\n100,00 руб.\n"
    "Тип операции\nПеревод по СБП\nОписание\nТ-Банк\nКод авторизации\n603292\n"
)
FIXTURE_C_AMOUNT = 100
FIXTURE_C_REF = "603292"
FIXTURE_C_REF_LABEL = "auth_code"
FIXTURE_C_FULL_NAME = "Артем Арслангович Болдырев"

# --- Fixture D: Alfa-Bank квитанция СБП -----------------------------------
# amount 10; ref = SBP id "B62021301228331L0B10120011810101" (single line,
# not wrapped); recipient masked NO-dot "Получатель\nАртем Арслангович Б"
# (3-part masked shape); also has "Номер операции C422107260980213" (lower
# priority, not the winning candidate since SBP id is tried first).
FIXTURE_D = (
    "Сформирована\n21.07.2026 16:01 мск\nКвитанция о переводе по СБП\nСумма перевода\n10 RUR\n"
    "Комиссия\n0 RUR\nДата и время перевода\n21.07.2026 16:01:27 мск\n"
    "Номер операции\nC422107260980213\nПолучатель\nАртем Арслангович Б\n"
    "Номер телефона получателя\n+7 (965) 419-15-09\nБанк получателя\nТ-Банк\n"
    "Счёт списания\n40817810006230195802\nИдентификатор операции в СБП\n"
    "B62021301228331L0B10120011810101\nСообщение получателю\nПеревод денежных средств\n"
)
FIXTURE_D_AMOUNT = 10
FIXTURE_D_REF = "B62021301228331L0B10120011810101"
FIXTURE_D_REF_LABEL = "sbp_identifier"
FIXTURE_D_FULL_NAME = "Артем Арслангович Болдырев"


def _blogger(*, inn: str | None = None, recipient_full_name: str | None = None) -> Blogger:
    """In-memory-only Blogger (no DB session) -- check_pdf()/the extraction
    helpers are pure functions reading only .inn/.recipient_full_name."""
    return Blogger(inn=inn, recipient_full_name=recipient_full_name)


# ---------------------------------------------------------------------
# (1) Amount extraction, per fixture.
# ---------------------------------------------------------------------


def test_fixture_a_amount_extracted():
    assert rv._extract_amount(FIXTURE_A) == FIXTURE_A_AMOUNT


def test_fixture_b_amount_extracted():
    assert rv._extract_amount(FIXTURE_B) == FIXTURE_B_AMOUNT


def test_fixture_c_amount_extracted():
    assert rv._extract_amount(FIXTURE_C) == FIXTURE_C_AMOUNT


def test_fixture_d_amount_extracted():
    assert rv._extract_amount(FIXTURE_D) == FIXTURE_D_AMOUNT


# ---------------------------------------------------------------------
# (2) Reference-number extraction + which label sourced it.
# ---------------------------------------------------------------------


def test_fixture_a_reference_number_sourced_from_sbp_identifier():
    value, label = rv._extract_reference_number(FIXTURE_A)
    assert value == FIXTURE_A_REF
    assert label == FIXTURE_A_REF_LABEL


def test_fixture_b_reference_number_sourced_from_sbp_identifier():
    value, label = rv._extract_reference_number(FIXTURE_B)
    assert value == FIXTURE_B_REF
    assert label == FIXTURE_B_REF_LABEL


def test_fixture_c_reference_number_sourced_from_auth_code():
    value, label = rv._extract_reference_number(FIXTURE_C)
    assert value == FIXTURE_C_REF
    assert label == FIXTURE_C_REF_LABEL


def test_fixture_d_reference_number_sourced_from_sbp_identifier():
    value, label = rv._extract_reference_number(FIXTURE_D)
    assert value == FIXTURE_D_REF
    assert label == FIXTURE_D_REF_LABEL
    # D also contains "Номер операции C422107260980213" -- confirm the
    # higher-priority SBP identifier wins, not the operation number.
    assert value != "C422107260980213"


# ---------------------------------------------------------------------
# (3) Recipient-match success with recipient_full_name set correctly.
# ---------------------------------------------------------------------


def test_fixture_b_masked_recipient_name_matches_2part():
    blogger = _blogger(recipient_full_name="Михаил Матвеев")
    assert rv._recipient_name_matches(FIXTURE_B, blogger) is True


def test_fixture_b_masked_recipient_name_matches_any_stored_order():
    blogger = _blogger(recipient_full_name="Матвеев Михаил")
    assert rv._recipient_name_matches(FIXTURE_B, blogger) is True


def test_fixture_c_unmasked_recipient_name_matches_all_caps():
    blogger = _blogger(recipient_full_name=FIXTURE_C_FULL_NAME)
    assert rv._recipient_name_matches(FIXTURE_C, blogger) is True


def test_fixture_c_unmasked_recipient_name_matches_any_stored_order():
    blogger = _blogger(recipient_full_name="Болдырев Артем Арслангович")
    assert rv._recipient_name_matches(FIXTURE_C, blogger) is True


def test_fixture_d_masked_recipient_name_matches_3part_no_dot():
    blogger = _blogger(recipient_full_name=FIXTURE_D_FULL_NAME)
    assert rv._recipient_name_matches(FIXTURE_D, blogger) is True


def test_fixture_d_masked_recipient_name_matches_any_stored_order():
    blogger = _blogger(recipient_full_name="Болдырев Артем Арслангович")
    assert rv._recipient_name_matches(FIXTURE_D, blogger) is True


def test_fixture_a_recipient_not_shown_rests_on_nothing_on_file():
    # A's recipient is never printed -- no name set, degrades to "not
    # disprovable" (True), same precedent as empty ИНН.
    blogger = _blogger(recipient_full_name=None)
    assert rv._recipient_name_matches(FIXTURE_A, blogger) is True


# ---------------------------------------------------------------------
# (4) Recipient-match failure for an unrelated name.
# ---------------------------------------------------------------------


def test_fixture_b_unrelated_name_does_not_match():
    blogger = _blogger(recipient_full_name="Петр Сидоров")
    assert rv._recipient_name_matches(FIXTURE_B, blogger) is False


def test_fixture_c_unrelated_name_does_not_match():
    blogger = _blogger(recipient_full_name="Иван Петров Сидоров")
    assert rv._recipient_name_matches(FIXTURE_C, blogger) is False


def test_fixture_d_unrelated_name_does_not_match():
    blogger = _blogger(recipient_full_name="Иван Иванович Петров")
    assert rv._recipient_name_matches(FIXTURE_D, blogger) is False


# ---------------------------------------------------------------------
# (5) Graceful True when recipient_full_name empty/None.
# ---------------------------------------------------------------------


def test_recipient_name_matches_degrades_true_when_none():
    blogger = _blogger(recipient_full_name=None)
    assert rv._recipient_name_matches(FIXTURE_C, blogger) is True


def test_recipient_name_matches_degrades_true_when_blank_string():
    blogger = _blogger(recipient_full_name="   ")
    assert rv._recipient_name_matches(FIXTURE_C, blogger) is True


# ---------------------------------------------------------------------
# (6) Full check_pdf() end-to-end outcome, per fixture.
# ---------------------------------------------------------------------


def test_check_pdf_fixture_a_ok_via_no_recipient_info_on_file(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_A)
    blogger = _blogger(inn=None, recipient_full_name=None)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_A_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"
    assert result.chek_number == FIXTURE_A_REF
    assert result.amount == FIXTURE_A_AMOUNT


def test_check_pdf_fixture_b_ok_via_masked_recipient_name(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_B)
    blogger = _blogger(inn=None, recipient_full_name="Михаил Матвеев")
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_B_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"
    assert result.chek_number == FIXTURE_B_REF
    assert result.amount == FIXTURE_B_AMOUNT


def test_check_pdf_fixture_b_recipient_mismatch_when_name_wrong(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_B)
    blogger = _blogger(inn=None, recipient_full_name="Петр Сидоров")
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_B_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "recipient_mismatch"


def test_check_pdf_fixture_c_ok_via_unmasked_recipient_name(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_C)
    blogger = _blogger(inn=None, recipient_full_name=FIXTURE_C_FULL_NAME)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_C_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"
    assert result.chek_number == FIXTURE_C_REF
    assert result.amount == FIXTURE_C_AMOUNT


def test_check_pdf_fixture_d_ok_via_masked_recipient_name(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_D)
    blogger = _blogger(inn=None, recipient_full_name=FIXTURE_D_FULL_NAME)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_D_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"
    assert result.chek_number == FIXTURE_D_REF
    assert result.amount == FIXTURE_D_AMOUNT


def test_check_pdf_fixture_d_amount_mismatch_when_expected_amount_wrong(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_D)
    blogger = _blogger(inn=None, recipient_full_name=FIXTURE_D_FULL_NAME)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=999, existing_chek_numbers=set()
    )
    assert result.outcome == "amount_mismatch"


# ---------------------------------------------------------------------
# A genuinely wrong ИНН must still be flagged even when recipient_full_name
# is unset (true for every blogger as of this migration) -- the OR-gate
# must NOT let an empty second field silently cancel a real ИНН mismatch.
# Regression-guard for the field-presence-gated combination logic.
# ---------------------------------------------------------------------


def test_check_pdf_wrong_inn_still_mismatches_when_recipient_name_unset(monkeypatch):
    moy_nalog_text = (
        "Чек №bbb-222\nСамозанятый Петров Пётр Петрович\nИНН 9999999999\n"
        "Итого 500,00 ₽\n"
    )
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: moy_nalog_text)
    blogger = _blogger(inn="1234567890", recipient_full_name=None)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=500, existing_chek_numbers=set()
    )
    assert result.outcome == "recipient_mismatch"


def test_check_pdf_wrong_inn_but_correct_recipient_name_still_ok(monkeypatch):
    # Both fields on file: a wrong ИНН is forgiven when the recipient
    # name DOES match (the OR the plan asks for) -- e.g. a blogger who
    # updated their bank ИНН but the receipt text still shows the old one.
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_C)
    blogger = _blogger(inn="9999999999", recipient_full_name=FIXTURE_C_FULL_NAME)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=FIXTURE_C_AMOUNT, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"


# ---------------------------------------------------------------------
# (7) REGRESSION -- a synthetic Мой Налог fixture, identical in shape to
# tests/test_receipt_flow.py:248, still extracts + verifies unchanged.
# ---------------------------------------------------------------------


def test_moy_nalog_regression_extraction_and_outcome_unchanged(monkeypatch):
    moy_nalog_text = (
        "Чек №aaa-111\nСамозанятый Иванов Иван Иванович\nИНН 1234567890\n"
        "Итого 500,00 ₽\n"
    )
    assert rv._extract_amount(moy_nalog_text) == 500
    value, label = rv._extract_reference_number(moy_nalog_text)
    assert value == "aaa-111"
    assert label == "chek_number"

    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: moy_nalog_text)
    blogger = _blogger(inn="1234567890", recipient_full_name=None)
    result = rv.check_pdf(
        file_bytes=b"fake", blogger=blogger, expected_amount=500, existing_chek_numbers=set()
    )
    assert result.outcome == "ok"
    assert result.chek_number == "aaa-111"
    assert result.amount == 500


# ---------------------------------------------------------------------
# (8) DEDUP -- a duplicate SBP-identifier-sourced reference number is
# caught by the existing existing_chek_numbers mechanism, not just a
# duplicate Мой Налог чек number.
# ---------------------------------------------------------------------


def test_dedup_catches_duplicate_sbp_identifier_reference_number(monkeypatch):
    monkeypatch.setattr(rv, "_extract_text_from_pdf", lambda _bytes: FIXTURE_D)
    blogger = _blogger(inn=None, recipient_full_name=FIXTURE_D_FULL_NAME)

    result = rv.check_pdf(
        file_bytes=b"fake",
        blogger=blogger,
        expected_amount=FIXTURE_D_AMOUNT,
        existing_chek_numbers={FIXTURE_D_REF},
    )
    assert result.outcome == "duplicate"
    assert result.chek_number == FIXTURE_D_REF

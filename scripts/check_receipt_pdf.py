#!/usr/bin/env python3
"""Diagnostic tool for app.services.receipt_verification.check_pdf.

The PDF extraction regexes (AMOUNT_PATTERN, CHEK_NUMBER_PATTERN in
receipt_verification.py) were written against public FNS "Мой налог"
documentation, never against a real receipt (see that module's own
docstring: "LOW confidence ... Revisit once a real sample is available").

Run this against any real "Мой налог" PDF to see exactly what the bot
would extract and decide, WITHOUT needing to go through Telegram/DB:

    PYTHONPATH=. .venv/bin/python scripts/check_receipt_pdf.py path/to/receipt.pdf --amount 500 --inn 123456756809

If --amount/--inn are omitted, the script only shows what text/fields it
can extract, without simulating a full pass/fail decision.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.receipt_verification import (  # noqa: E402
    AMOUNT_PATTERN,
    CHEK_NUMBER_PATTERN,
    _extract_amount,
    _extract_chek_number,
    _extract_text_from_pdf,
    check_pdf,
)


class _FakeBlogger:
    def __init__(self, inn: str | None, recipient_full_name: str | None = None):
        self.inn = inn
        # 260721-md0: check_pdf's OR-gate also reads recipient_full_name.
        self.recipient_full_name = recipient_full_name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf_path", help="Path to a real 'Мой налог' PDF receipt")
    parser.add_argument("--amount", type=int, default=None, help="Expected subscription price in RUB, to simulate the amount check")
    parser.add_argument("--inn", default=None, help="Blogger's ИНН, to simulate the recipient check")
    parser.add_argument("--show-text", action="store_true", help="Print the full extracted text (for debugging the regexes)")
    args = parser.parse_args()

    file_bytes = Path(args.pdf_path).read_bytes()

    text = _extract_text_from_pdf(file_bytes)
    if not text.strip():
        print("RESULT: unreadable — pdfplumber extracted no text at all from page 1.")
        print("(Could be a scanned/image-only PDF, or a parse failure — see below.)")
        sys.exit(1)

    if args.show_text:
        print("=" * 60)
        print("EXTRACTED TEXT (page 1):")
        print("=" * 60)
        print(text)
        print("=" * 60)
        print()

    chek_number = _extract_chek_number(text)
    amount = _extract_amount(text)

    print(f"Чек number extracted : {chek_number!r}  (pattern: {CHEK_NUMBER_PATTERN.pattern})")
    print(f"Amount extracted     : {amount!r}  (pattern: {AMOUNT_PATTERN.pattern})")

    if chek_number is None:
        print("  -> Чек number pattern did NOT match. Run with --show-text to see the raw text")
        print("     and check what the actual receipt-number line looks like.")
    if amount is None:
        print("  -> Amount pattern did NOT match. Run with --show-text to see the raw text")
        print("     and check what the actual total-amount line looks like.")

    if args.amount is not None or args.inn is not None:
        print()
        print("Simulating check_pdf() with:")
        print(f"  expected_amount = {args.amount}")
        print(f"  blogger.inn     = {args.inn!r}")
        result = check_pdf(
            file_bytes=file_bytes,
            blogger=_FakeBlogger(inn=args.inn),
            expected_amount=args.amount if args.amount is not None else -1,
            existing_chek_numbers=set(),
        )
        print(f"  -> outcome: {result.outcome}")
        print(f"     chek_number={result.chek_number!r} amount={result.amount!r}")
    else:
        print()
        print("(Pass --amount and --inn to simulate the full check_pdf() decision.)")


if __name__ == "__main__":
    main()

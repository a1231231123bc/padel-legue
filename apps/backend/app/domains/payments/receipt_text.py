"""What a payment receipt says, found in the text recognised on its picture.

Receipts come from any bank, wallet or Ziina itself, in English or Russian, and
the recognition makes mistakes. So nothing is guessed here: what can't be read
for sure is reported as missing, and an admin looks at the picture.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher

# How long ago a receipt may have been paid to be counted without an admin.
MAX_AGE = timedelta(days=3)

_CURRENCIES = {
    "AED": r"AED|DHS?|د\.?\s?إ|درهم|дирхам\w*",
    "USD": r"USD|US\$|\$",
    "EUR": r"EUR|€",
    "GBP": r"GBP|£",
    "INR": r"INR|₹|RS\.?",
    "RUB": r"RUB|RUR|₽|руб\w*",
    "SAR": r"SAR",
    "KZT": r"KZT|₸",
    "UAH": r"UAH|₴",
    "QAR": r"QAR",
    "PKR": r"PKR",
}
_NUMBER = r"\d{1,3}(?:[ ,\u00a0\u202f']\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_ANY = "|".join(f"(?P<{code}{{side}}>{pattern})" for code, pattern in _CURRENCIES.items())
_BEFORE = re.compile(
    rf"(?<![^\W\d_])(?:{_ANY.format(side='_b')})[ \t:\u00a0]*[-−–+]?[ \t]*(?P<n>{_NUMBER})(?![\d]|[.,]\d)",
    re.I,
)
_AFTER = re.compile(
    rf"(?<![\d.,])(?P<n>{_NUMBER})[ \t\u00a0]*(?:{_ANY.format(side='_a')})(?![^\W\d_])", re.I
)
_BARE = re.compile(rf"(?<![\d.,:/-])(?P<n>{_NUMBER})(?![\d:/%-]|[.,]\d)")
# Money the payer has, not money that was paid.
_BALANCE = re.compile(r"balance|available|limit|остаток|баланс|доступно|лимит", re.I)

_MONTHS = (
    "jan(?:uary)?|янв[а-я]*", "feb(?:ruary)?|фев[а-я]*", "mar(?:ch)?|мар(?:та?)?",
    "apr(?:il)?|апр[а-я]*", "may|ма[йя]", "june?|июн[а-я]*",
    "july?|июл[а-я]*", "aug(?:ust)?|авг[а-я]*", "sept?(?:ember)?|сен[а-я]*",
    "oct(?:ober)?|окт[а-я]*", "nov(?:ember)?|ноя[а-я]*", "dec(?:ember)?|дек[а-я]*",
)
_MONTH = rf"(?P<m>{'|'.join(_MONTHS)})(?![^\W\d_])\.?"


def _month(name: str) -> int:
    return next(i for i, p in enumerate(_MONTHS, 1) if re.fullmatch(p, name, re.I))


_NAMED = (
    re.compile(rf"(?<!\d)(?P<d>\d{{1,2}})(?:st|nd|rd|th)?[ .,-]*{_MONTH}(?:[ ,.-]*(?P<y>20\d\d)(?!\d))?", re.I),
    re.compile(rf"(?<![^\W\d_]){_MONTH}[ .-]*(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?![\d:])(?:[ ,.-]*(?P<y>20\d\d)(?!\d))?", re.I),
)
_ISO = re.compile(r"(?<!\d)(20\d\d)[-./](\d{1,2})[-./](\d{1,2})(?!\d)")
_NUMERIC = re.compile(r"(?<![\d.])(\d{1,2})[-./](\d{1,2})[-./](20\d\d|\d\d)(?![\d.])")

_NOT_PAID = re.compile(
    r"\b(?:unsuccessful|failed|declined|rejected|cancell?ed|pending|processing|refunded|reversed)\b"
    r"|не\s?удал\w+|не\s?прош[её]?л\w*|неуспешн\w*|отклон[её]н\w*|отмен[её]н\w*|в\s?обработке|возвращ[её]н\w*",
    re.I,
)

_PAYEE = re.compile(r"\bpaid to\s+(\S.{2,})", re.I)

_REFERENCE_LABEL = re.compile(
    r"\b(?:ref|reference|transaction|receipt|payment id|order|rrn|auth\w* code)\b"
    r"|номер|операци|квитанц|транзакц|\bid\b",
    re.I,
)
_REFERENCE = re.compile(r"(?<![\w-])[A-Z0-9][A-Z0-9-]{7,}(?![\w-])", re.I)
# "22.12.2026, 12:59:54": a Ziina page has no payment number, but a time to the second.
_MOMENT = re.compile(r"(\d{1,4})[-./](\d{1,2})[-./](\d{1,4})[ ,T]+(\d{1,2}):(\d\d):(\d\d)")
# The sum that reached the club, without the fee the payer was charged on top.
_AMOUNT_LABEL = re.compile(r"^\W*(?:amount|сумма(?! комис))\b", re.I)
_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,}$", re.I)


@dataclass(frozen=True)
class Receipt:
    amounts: dict[str, list[int]] = field(default_factory=dict)  # currency → hundredths
    bare: list[int] = field(default_factory=list)  # numbers with no readable currency
    dates: list[date] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    not_paid: str | None = None  # the word that says so
    payee: str | None = None  # "Paid to …" on a Ziina page


def _hundredths(raw: str) -> int:
    raw = re.sub(r"[ \u00a0\u202f']", "", raw)
    head, sep, tail = raw, "", ""
    if m := re.search(r"[.,](\d{1,2})$", raw):
        head, sep, tail = raw[: m.start()], ".", m.group(1)
    whole = int(re.sub(r"\D", "", head) or 0)
    return whole * 100 + (int(tail.ljust(2, "0")) if sep else 0)


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _dates(text: str, today: date) -> list[date]:
    found: list[date | None] = []
    for pattern in _NAMED:
        for m in pattern.finditer(text):
            month, day = _month(m["m"]), int(m["d"])
            if m["y"]:
                found.append(_date(int(m["y"]), month, day))
            else:  # "23 Dec": the nearest one that is not in the future
                this = _date(today.year, month, day)
                late = this and this > today
                found.append(_date(today.year - 1, month, day) if late else this)
    for y, mo, d in _ISO.findall(text):
        found.append(_date(int(y), int(mo), int(d)))
    for a, b, y in _NUMERIC.findall(text):
        year = int(y) if len(y) == 4 else 2000 + int(y)
        # Day first, as in the UAE and Russia; a US bank writes the month first.
        found += [_date(year, int(b), int(a)), _date(year, int(a), int(b))]
    return list(dict.fromkeys(d for d in found if d))


def _references(lines: list[str]) -> list[str]:
    """Numbers that identify the payment: next to their label or on the line below it."""
    found = []
    for i, line in enumerate(lines):
        if not _REFERENCE_LABEL.search(line):
            continue
        for candidate in _REFERENCE.findall(" \n".join(lines[i:i + 2])):
            code = candidate.upper().replace("-", "")
            if sum(c.isdigit() for c in code) >= 4 and not _IBAN.match(code) and not _ISO.match(candidate):
                found.append(code)
    for line in lines:
        found += ["T" + "".join(m).zfill(14) for m in _MOMENT.findall(line)]
    return list(dict.fromkeys(found))[:10]


def read_receipt(text: str, today: date) -> Receipt:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    amounts: dict[str, list[int]] = {}
    bare: list[int] = []
    labelled = [line for line in lines if _AMOUNT_LABEL.search(line) and _BARE.search(line)]
    for line in labelled or lines:
        if _BALANCE.search(line):
            continue
        for pattern in (_BEFORE, _AFTER):
            for m in pattern.finditer(line):
                code = next(k[:3] for k, v in m.groupdict().items() if v and k != "n")
                value = _hundredths(m["n"])
                if value not in amounts.setdefault(code, []):
                    amounts[code].append(value)
        bare += [_hundredths(m["n"]) for m in _BARE.finditer(line)]
    payee = next((m[1].strip() for line in lines if (m := _PAYEE.search(line))), None)
    not_paid = _NOT_PAID.search(" ".join(lines))
    return Receipt(
        amounts=amounts,
        bare=list(dict.fromkeys(bare)),
        dates=_dates("\n".join(lines), today),
        references=_references(lines),
        not_paid=not_paid.group(0) if not_paid else None,
        payee=payee[:100] if payee else None,
    )


def same_name(a: str, b: str) -> bool:
    """The same person or business, allowing for a letter or two read wrong."""
    a, b = (re.sub(r"[^\w]", "", name).casefold() for name in (a, b))
    return SequenceMatcher(None, a, b).ratio() >= 0.85


def is_recent(day: date, today: date) -> bool:
    return today - MAX_AGE <= day <= today

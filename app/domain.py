"""Pure rules: volume numbers, money, ISBNs, ranges and gap detection. No I/O."""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

ZERO_DECIMAL = {"JPY", "KRW", "VND", "CLP", "ISK"}
MAX_NUMBER = 9999


# --- volume numbers -------------------------------------------------------
def parse_number(value) -> int:
    """'14.5' -> 14500. Exact: never goes through a float."""
    text = str(value).strip()
    if not re.fullmatch(r"\d{1,4}(\.\d{1,3})?", text):
        raise ValueError("Use a volume number such as 7 or 14.5")
    return int(Decimal(text) * 1000)


def format_number(milli: int) -> str:
    whole, frac = divmod(milli, 1000)
    return str(whole) if not frac else f"{whole}.{frac:03d}".rstrip("0")


def is_main(milli: int) -> bool:
    """Whole volumes from 1 up count toward completion; 0 and 14.5 are extras."""
    return milli >= 1000 and milli % 1000 == 0


def parse_ranges(text: str) -> list[int]:
    """'1-6, 8-10, 14.5' -> sorted unique milli-numbers."""
    out: set[int] = set()
    for part in re.split(r"[,;\s]+", re.sub(r"\s*[-–—]\s*", "-", text.strip())):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,4})-(\d{1,4})", part)
        if m:
            lo, hi = int(m[1]), int(m[2])
            if hi < lo:
                raise ValueError(f"'{part}' runs backwards")
            if hi - lo >= 500:
                raise ValueError("Add at most 500 volumes at a time")
            out.update(n * 1000 for n in range(lo, hi + 1))
        else:
            out.add(parse_number(part))
    if not out:
        raise ValueError("Enter volumes such as 1-6, 8, 14.5")
    if len(out) > 500:
        raise ValueError("Add at most 500 volumes at a time")
    return sorted(out)


# --- money ----------------------------------------------------------------
def exponent(currency: str) -> int:
    return 0 if currency in ZERO_DECIMAL else 2


def plain_amount(text: str) -> str:
    """'1 234,50 zł', '1.234,50' and '1,234.50' -> '1234.50'. A comma before 1-2 final digits is a decimal."""
    text = re.sub(r"[\s\u00a0£$€¥]|zł|zl|pln", "", text, flags=re.I)
    if re.search(r",\d{1,2}$", text):
        whole, _, pence = text.rpartition(",")
        return re.sub(r"[.,]", "", whole) + "." + pence
    return text.replace(",", "")


def parse_money(value, currency: str) -> int | None:
    """'£1,234.50' -> 123450 minor units. Rejects anything it cannot hold exactly."""
    text = plain_amount(str(value if value is not None else ""))
    if not text:
        return None
    try:
        minor = Decimal(text).scaleb(exponent(currency))
    except InvalidOperation:
        raise ValueError(f"'{value}' is not a price") from None
    if not minor.is_finite() or minor < 0 or minor > 10**9 or minor != minor.to_integral_value():
        raise ValueError(f"'{value}' is not a valid {currency} price")
    return int(minor)


def money_text(minor: int | None, currency: str) -> str:
    if minor is None:
        return ""
    e = exponent(currency)
    return str(minor) if not e else f"{minor // 10**e}.{minor % 10**e:0{e}d}"


def average(total: int, count: int) -> int | None:
    """Integer mean, rounded half up."""
    return (2 * total + count) // (2 * count) if count else None


# --- ISBN / ASIN ----------------------------------------------------------
def _check10(body: str) -> str:
    r = -sum((10 - i) * int(c) for i, c in enumerate(body)) % 11
    return "X" if r == 10 else str(r)


def _check13(body: str) -> str:
    return str(-sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(body)) % 10)


def clean_isbn(value) -> str:
    return re.sub(r"[\s\-–]", "", str(value or "")).upper()


def valid13(s: str) -> bool:
    return bool(re.fullmatch(r"97[89]\d{10}", s)) and _check13(s[:12]) == s[12]


def valid10(s: str) -> bool:
    return bool(re.fullmatch(r"\d{9}[\dX]", s)) and _check10(s[:9]) == s[9]


def to13(isbn10: str) -> str:
    body = "978" + isbn10[:9]
    return body + _check13(body)


def to10(isbn13: str) -> str | None:
    """Only 978- ISBNs have a 10-digit form; 979- ones do not."""
    return isbn13[3:12] + _check10(isbn13[3:12]) if isbn13.startswith("978") else None


# --- gaps -----------------------------------------------------------------
@dataclass
class Progress:
    owned_main: int      # distinct whole volumes owned (any format)
    owned_extra: int     # distinct side volumes owned (0, 4.5 ...)
    target: int          # expected whole volumes
    target_known: bool   # False when it is only the highest volume recorded
    gaps: list[int]      # milli-numbers missing below the highest volume held
    next_number: int     # first whole volume after the highest one held
    side_slots: list[int]  # whole numbers reserved for side stories
    split: dict[int, str]  # main volume -> combined state of its audiobook parts


def audiobook_parts(numbers: set[int]) -> dict[int, set[int]]:
    """Recognise 3.1 + 3.2 (and consecutive later parts), never a lone side story."""
    groups = {}
    for n in numbers:
        base = n - 100
        if not is_main(base) or base in numbers or base + 200 not in numbers:
            continue
        parts = {n, base + 200}
        for part in range(base + 300, base + 1000, 100):
            if part not in numbers:
                break
            parts.add(part)
        groups[base] = parts
    return groups


def progress(volumes: list[tuple[int, str]], total: int | None, *, audiobook=False,
             side_stories: tuple[tuple[int, str], ...] = ()) -> Progress:
    """volumes: (number_milli, status) pairs for one series.

    A gap is a whole volume below the highest one you own or have pre-ordered that
    you neither own nor have pre-ordered, plus anything explicitly marked 'missing'.
    """
    owned = {n for n, s in volumes if s == "owned"}
    held = owned | {n for n, s in volumes if s == "preorder"}
    top = max((n // 1000 for n in held if n >= 1000), default=0)
    gaps = {n * 1000 for n in range(1, top + 1)} - held
    gaps |= {n for n, s in volumes if s == "missing"} - held
    highest = max((n // 1000 for n, _ in volumes if is_main(n)), default=0)
    split = {}
    extras = {n for n in owned if not is_main(n)}
    if audiobook:
        for base, parts in audiobook_parts({n for n, _ in volumes}).items():
            highest = max(highest, base // 1000)
            extras -= parts
            gaps.discard(base)
            if parts <= owned:
                split[base] = "owned"
            elif parts <= held:
                split[base] = "preorder"
            else:
                # Point to actual part numbers when a later volume is held.
                if base < top * 1000:
                    gaps.update(parts - held)
                split[base] = "gap" if parts & gaps else ""
    # Manual side stories keep their own ownership and spending. They must not
    # advance the main sequence, generate gaps, or join automatic split volumes.
    side_numbers = {n for n, _ in side_stories}
    side_owned = {n for n, status in side_stories if status == "owned"}
    side_held = side_owned | {n for n, status in side_stories if status == "preorder"}
    extras.update(side_owned)
    reserved = {n for n in side_numbers if is_main(n)} - {n for n, _ in volumes} - split.keys()
    gaps -= reserved
    gaps |= {n for n, status in side_stories if status == "missing"} - side_held - held
    target = max(total or 0, highest, top)
    next_number = (top + 1) * 1000
    while next_number in reserved:
        next_number += 1000
    return Progress(
        owned_main=sum(is_main(n) for n in owned) + sum(s == "owned" for s in split.values()),
        owned_extra=len(extras),
        split=split,
        side_slots=sorted(reserved),
        target=target - sum(n <= target * 1000 for n in reserved),
        target_known=total is not None,
        gaps=sorted(gaps),
        next_number=next_number,
    )

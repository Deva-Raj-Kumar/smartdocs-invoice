"""Normalization utilities for vendors, invoice numbers, dates, currencies, and Decimals."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from difflib import SequenceMatcher
import re
from typing import Any, Optional, Tuple

_LEGAL_SUFFIXES = (
    "private limited",
    "pvt ltd",
    "pvt. ltd.",
    "limited",
    "ltd",
    "llc",
    "inc",
    "corp",
    "corporation",
    "co",
    "llp",
)

_CURRENCY_ALIASES = {
    "₹": "INR",
    "RS": "INR",
    "RS.": "INR",
    "INR": "INR",
    "RUPEES": "INR",
    "$": "USD",
    "USD": "USD",
    "US$": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "AUD": "AUD",
    "CAD": "CAD",
    "SGD": "SGD",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


def normalize_vendor_name(name: Optional[str]) -> str:
    """Normalize a supplier name for conservative matching and indexing."""
    if not name:
        return ""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower()).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    for suffix in _LEGAL_SUFFIXES:
        pattern = rf"\b{re.escape(suffix.replace('.', ''))}\b$"
        cleaned = re.sub(pattern, "", cleaned).strip()
    return re.sub(r"\s+", " ", cleaned).strip()


def vendor_name_similarity(name_a: Optional[str], name_b: Optional[str]) -> float:
    """Return similarity ratio [0.0, 1.0] between two normalized vendor names."""
    norm_a = normalize_vendor_name(name_a)
    norm_b = normalize_vendor_name(name_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    return SequenceMatcher(None, norm_a, norm_b).ratio()


def normalize_invoice_number(invoice_number: Optional[str]) -> str:
    """Normalize invoice number by uppercasing and stripping whitespace/separators."""
    if not invoice_number:
        return ""
    return re.sub(r"[^A-Z0-9]", "", invoice_number.strip().upper())


def normalize_currency(currency: Optional[str], default: str = "INR") -> str:
    """Normalize currency token into a 3-letter ISO code."""
    if not currency or not currency.strip():
        return default
    raw = currency.strip().upper()
    if raw in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[raw]
    alpha = re.sub(r"[^A-Z]", "", raw)
    if len(alpha) == 3:
        return alpha
    return default


def parse_decimal(
    value: Any,
    places: str = "0.01",
    default: Optional[Decimal] = None,
) -> Optional[Decimal]:
    """Safely convert numeric or formatted currency strings into quantized Decimal."""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        dec = value
    else:
        text = str(value).strip()
        if not text:
            return default
        # Remove currency symbols, commas, and spaces while keeping minus/decimal point.
        text = re.sub(r"[,₹$€£\s]", "", text)
        text = re.sub(r"^[A-Za-z]{3}", "", text).strip()
        try:
            dec = Decimal(text)
        except InvalidOperation:
            return default

    if places:
        return dec.quantize(Decimal(places), rounding=ROUND_HALF_UP)
    return dec


def parse_date_value(value: Any) -> Tuple[Optional[date], Optional[str]]:
    """Parse common date strings into a date object, returning (date, error_message)."""
    if value is None or value == "":
        return None, None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value, None
    if isinstance(value, datetime):
        return value.date(), None

    raw = str(value).strip()
    if not raw:
        return None, None

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date(), None
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(raw).date(), None
    except ValueError:
        return None, f"Unrecognized date format: '{raw}'"

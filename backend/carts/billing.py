"""Deterministic bill from CartLine snapshots.

The bill never reads a current catalogue price. Unit price, tax rate and name
were captured when the line was created, so a later catalogue edit cannot
rewrite a bill (ADR-0004). All money is integer paise.

`CONFIRMED_UNPAID` describes how the bill was checked, never whether money
moved. No bill decision reads payment state (ADR-0003).
"""

from decimal import ROUND_HALF_UP, Decimal

from carts.models import CartLine
from carts.models import Exception as ReviewException


def open_exceptions(session):
    """The one definition of "still needs a person" for a session."""
    return ReviewException.objects.filter(
        event__session=session, status=ReviewException.Status.OPEN
    ).select_related("event", "event__product", "event__session__store")


def _tax_paise(line_total, tax_rate):
    rate = Decimal(tax_rate) / Decimal("100")
    return int((Decimal(line_total) * rate).quantize(Decimal("1"), ROUND_HALF_UP))


def compute_bill(session):
    rows = CartLine.objects.filter(session=session).select_related("product")
    lines, subtotal, tax_total, warnings = [], 0, 0, []
    unpriced = False

    for row in rows:
        if row.unit_price_paise is None:
            unpriced = True
            warnings.append(f"{row.product.sku_code}: unpriced")
            lines.append(
                {
                    "sku_code": row.product.sku_code,
                    "name": row.name_snapshot,
                    "qty": row.qty,
                    "unit_price_paise": None,
                    "tax_paise": None,
                    "line_total_paise": None,
                    "total_paise": None,
                }
            )
            continue
        line_total = row.unit_price_paise * row.qty
        tax_paise = _tax_paise(line_total, row.tax_rate)
        subtotal += line_total
        tax_total += tax_paise
        lines.append(
            {
                "sku_code": row.product.sku_code,
                "name": row.name_snapshot,
                "qty": row.qty,
                "unit_price_paise": row.unit_price_paise,
                "tax_paise": tax_paise,
                "line_total_paise": line_total,
                "total_paise": line_total + tax_paise,
            }
        )

    unresolved = list(open_exceptions(session))
    if unresolved:
        warnings.append(
            f"{len(unresolved)} event(s) need review - not included in bill"
        )

    return {
        "lines": lines,
        "subtotal_paise": subtotal,
        "tax_paise": tax_total,
        "total_paise": subtotal + tax_total,
        "currency": session.store.currency,
        "status": ("PROVISIONAL" if (unresolved or unpriced) else "CONFIRMED_UNPAID"),
        "warnings": warnings,
        "unresolved_events": [review.event.event_id for review in unresolved],
    }

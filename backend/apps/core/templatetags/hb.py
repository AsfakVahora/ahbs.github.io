from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()


def _group(s: str) -> str:
    """12345678 -> 1,23,45,678"""
    if len(s) <= 3:
        return s
    head, tail, parts = s[:-3], s[-3:], []
    while len(head) > 2:
        parts.insert(0, head[-2:]); head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


@register.filter
def inr(value):
    """₹1,25,000 (paise shown only when present)."""
    try:
        n = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    sign = "-" if n < 0 else ""
    whole, frac = divmod(abs(n), 1)
    out = f"₹{sign}{_group(str(int(whole)))}"
    return out + (f".{int(frac * 100):02d}" if frac else "")


PAY_CLASSES = {"paid": "bg-emerald-100 text-emerald-800", "partial": "bg-amber-100 text-amber-800",
               "pending": "bg-rose-100 text-rose-800"}
STATUS_CLASSES = {"pending": "bg-amber-100 text-amber-800", "tentative": "bg-slate-100 text-slate-700",
                  "confirmed": "bg-teal-100 text-teal-800", "completed": "bg-blue-100 text-blue-800",
                  "cancelled": "bg-red-100 text-red-700 line-through", "rejected": "bg-rose-100 text-rose-800 line-through"}


@register.filter
def pay_class(v): return PAY_CLASSES.get(v, "")
@register.filter
def status_class(v): return STATUS_CLASSES.get(v, "")


@register.filter
def can_access(user,key):
    return user.can_access(key)

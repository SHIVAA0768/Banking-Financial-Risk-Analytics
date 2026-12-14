"""Small formatting helpers shared by all modules."""
import math
import config

NA = "Not available in the supplied data"


def _bad(v):
    try:
        return v is None or (isinstance(v, float) and math.isnan(v))
    except Exception:
        return True


def fmt_money(v):
    return NA if _bad(v) else f"{config.CURRENCY} {float(v):,.0f}"


def fmt_pct(v, d=2):
    return NA if _bad(v) else f"{float(v):,.{d}f}%"


def fmt_int(v):
    return NA if _bad(v) else f"{float(v):,.0f}"


def fmt_kpi(key, value):
    kind = config.KPI_LABELS.get(key, (key, "count"))[1]
    return {"money": fmt_money, "pct": fmt_pct}.get(kind, fmt_int)(value)

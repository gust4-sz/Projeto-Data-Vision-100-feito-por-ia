"""Comparação entre intervalos consecutivos com duração inclusiva igual."""
from datetime import date, timedelta
from decimal import Decimal


def date_bounds(query):
    try:
        start, end = (date.fromisoformat(query[key]) if query.get(key) else None for key in ("start", "end"))
    except ValueError as error:
        raise ValueError("Informe datas válidas no formato AAAA-MM-DD.") from error
    if start and end and start > end:
        raise ValueError("A data inicial deve preceder ou coincidir com a final.")
    return start, end


def previous_period(query):
    mode = query.get("compare")
    if not mode:
        return None
    start, end = date_bounds(query)
    if mode != "previous" or start is None or end is None:
        raise ValueError("Informe as duas datas para comparar com o período anterior.")
    try:
        return start - (end - start + timedelta(days=1)), start - timedelta(days=1)
    except OverflowError as error:
        raise ValueError("O período anterior está fora do calendário suportado.") from error


def comparison(period, current, previous):
    metrics = {}
    for key, value in current.items():
        baseline = previous[key]
        metrics[key] = {"previous": float(baseline) if baseline is not None else None,
                        "growthPct": float((Decimal(str(value)) / Decimal(str(baseline)) - 1) * 100)
                        if value is not None and baseline else None}
    return {"start": period[0].isoformat(), "end": period[1].isoformat(), "metrics": metrics}

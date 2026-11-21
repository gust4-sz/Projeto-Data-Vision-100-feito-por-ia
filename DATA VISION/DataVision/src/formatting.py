# -*- coding: utf-8 -*-
"""Formatação de números para exibição no padrão brasileiro."""
import math


def _numero_valido(valor):
    if valor is None:
        return False
    try:
        return math.isfinite(float(valor))
    except (TypeError, ValueError):
        return False


def formatar_moeda_br(valor, casas=2):
    """Formata um valor monetário como ``R$ 1.234,56``."""
    if not _numero_valido(valor):
        return "—"
    numero = f"{float(valor):,.{casas}f}"
    numero = numero.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return f"R$ {numero}"


def formatar_percentual_br(valor, casas=2):
    """Formata um percentual como ``12,34%`` sem multiplicar o valor."""
    if not _numero_valido(valor):
        return "—"
    return f"{float(valor):.{casas}f}%".replace(".", ",")


def formatar_inteiro_br(valor):
    """Formata inteiros com ponto como separador de milhar."""
    if not _numero_valido(valor):
        return "—"
    return f"{int(valor):,}".replace(",", ".")

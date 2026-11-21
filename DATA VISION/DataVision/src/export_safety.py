# -*- coding: utf-8 -*-
"""Proteções para dados tabulares exportados e abertos em planilhas."""

import pandas as pd


PREFIXOS_FORMULA = ("=", "+", "-", "@")


def proteger_dados_para_planilha(tabela):
    """Escapa textos que poderiam ser executados como fórmulas em planilhas.

    A proteção ocorre somente na cópia exportada; valores numéricos e o
    DataFrame original permanecem intactos.
    """
    resultado = tabela.copy()
    colunas_texto = resultado.select_dtypes(include=["object", "string"]).columns
    for coluna in colunas_texto:
        resultado[coluna] = resultado[coluna].map(_proteger_texto)
    return resultado


def _proteger_texto(valor):
    if isinstance(valor, str) and valor.lstrip(" \t\r\n").startswith(PREFIXOS_FORMULA):
        return "'" + valor
    return valor

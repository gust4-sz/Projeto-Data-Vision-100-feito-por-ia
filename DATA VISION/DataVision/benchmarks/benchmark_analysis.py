# -*- coding: utf-8 -*-
"""Compara a análise consolidada ao fluxo repetido do dashboard."""

import argparse
from statistics import median
from time import perf_counter

import numpy as np
import pandas as pd

from src.sales_analysis import (
    analisar_vendas,
    calcular_indicadores,
    desempenho_mensal,
    preparar_vendas,
    resumo_por_dimensao,
)


def criar_vendas_sinteticas(quantidade):
    """Gera uma base determinística para comparar os dois caminhos."""
    sequencia = np.arange(quantidade)
    return pd.DataFrame(
        {
            "id_venda": [f"V{i:08d}" for i in sequencia],
            "data": pd.date_range("2026-01-01", periods=365).take(sequencia % 365),
            "produto": np.take(
                ["Notebook", "Mouse", "Teclado", "Monitor", "Webcam"],
                sequencia % 5,
            ),
            "categoria": np.take(
                ["Computadores", "Periféricos", "Acessórios"], sequencia % 3
            ),
            "quantidade": sequencia % 5 + 1,
            "preco_unitario": (sequencia % 100 + 20).astype(float),
            "custo_unitario": (sequencia % 60 + 10).astype(float),
            "vendedor": np.take(
                ["Ana", "Bruno", "Carla", "Diego"], sequencia % 4
            ),
        }
    )


def fluxo_repetido(dados):
    """Imita o dashboard anterior, que recalculava cada bloco separadamente."""
    indicadores = calcular_indicadores(dados)
    mensal = desempenho_mensal(dados)
    resumos = {
        dimensao: resumo_por_dimensao(dados, dimensao)
        for dimensao in ("categoria", "produto", "vendedor")
    }
    preparar_vendas(dados)  # Preparação adicional usada pelo gráfico diário.
    return indicadores, mensal, resumos


def verificar_resultados_equivalentes(dados):
    """Confere KPIs e agregações antes de comparar os tempos."""
    indicadores_antigos, mensal_antigo, resumos_antigos = fluxo_repetido(dados)
    analise = analisar_vendas(dados)

    for nome, valor_antigo in indicadores_antigos.items():
        valor_novo = analise["indicadores"][nome]
        if isinstance(valor_antigo, float):
            if not np.isclose(valor_antigo, valor_novo, rtol=1e-12, atol=1e-12):
                raise AssertionError(f"Indicador divergente: {nome}")
        elif valor_antigo != valor_novo:
            raise AssertionError(f"Indicador divergente: {nome}")

    pd.testing.assert_frame_equal(
        mensal_antigo.reset_index(drop=True),
        analise["mensal"].reset_index(drop=True),
        check_dtype=False,
    )
    for dimensao, resumo_antigo in resumos_antigos.items():
        resumo_novo = analise[
            {"categoria": "categorias", "produto": "produtos", "vendedor": "vendedores"}[
                dimensao
            ]
        ]
        pd.testing.assert_frame_equal(
            resumo_antigo.sort_values(dimensao).reset_index(drop=True),
            resumo_novo.sort_values(dimensao).reset_index(drop=True),
            check_dtype=False,
            check_like=True,
        )


def medir(funcao, dados, repeticoes):
    tempos = []
    for _ in range(repeticoes):
        inicio = perf_counter()
        funcao(dados)
        tempos.append(perf_counter() - inicio)
    return median(tempos)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000, help="Número de vendas sintéticas.")
    parser.add_argument("--repeat", type=int, default=5, help="Repetições usadas na mediana.")
    argumentos = parser.parse_args()
    if argumentos.rows < 1 or argumentos.repeat < 1:
        parser.error("--rows e --repeat precisam ser maiores que zero.")

    dados = criar_vendas_sinteticas(argumentos.rows)
    verificar_resultados_equivalentes(dados)
    tempo_repetido = medir(fluxo_repetido, dados, argumentos.repeat)
    tempo_consolidado = medir(analisar_vendas, dados, argumentos.repeat)
    reducao = (1 - tempo_consolidado / tempo_repetido) * 100

    print(f"Registros: {argumentos.rows:,}")
    print(f"Repetições: {argumentos.repeat} (mediana)")
    print(f"Fluxo repetido: {tempo_repetido:.3f} s")
    print(f"Análise consolidada: {tempo_consolidado:.3f} s")
    print(f"Redução medida: {reducao:.1f}%")
    print("KPIs e agregações: equivalentes")


if __name__ == "__main__":
    main()

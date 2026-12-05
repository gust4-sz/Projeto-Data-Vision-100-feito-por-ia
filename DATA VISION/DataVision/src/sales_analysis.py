# -*- coding: utf-8 -*-
"""Métricas comerciais calculadas a partir das vendas já tratadas."""
from pathlib import Path

import numpy as np
import pandas as pd

from .formatting import formatar_moeda_br, formatar_percentual_br


BASE_DIR = Path(__file__).resolve().parent.parent
ARQUIVO_PROCESSADO = BASE_DIR / "data" / "processed" / "vendas_processadas.csv"
COLUNAS_NECESSARIAS = (
    "id_venda",
    "data",
    "produto",
    "categoria",
    "quantidade",
    "preco_unitario",
    "custo_unitario",
    "vendedor",
)


def preparar_vendas(df):
    """Valida e enriquece uma cópia com faturamento, custo e lucro por linha."""
    faltantes = [coluna for coluna in COLUNAS_NECESSARIAS if coluna not in df.columns]
    if faltantes:
        raise ValueError("Colunas necessárias ausentes: " + ", ".join(faltantes))
    if df.empty:
        raise ValueError("Não há vendas para analisar.")

    vendas = df.copy()
    vendas["data"] = pd.to_datetime(vendas["data"], errors="coerce")
    for coluna in ("quantidade", "preco_unitario", "custo_unitario"):
        vendas[coluna] = pd.to_numeric(vendas[coluna], errors="coerce")

    colunas_texto = ("id_venda", "produto", "categoria", "vendedor")
    for coluna in colunas_texto:
        vazio = vendas[coluna].isna() | vendas[coluna].astype("string").str.strip().eq("")
        if vazio.fillna(False).any():
            raise ValueError(f"Há venda(s) com {coluna} ausente(s).")

    colunas_numericas_e_data = [
        "data",
        "quantidade",
        "preco_unitario",
        "custo_unitario",
    ]
    invalidos = vendas[colunas_numericas_e_data].isna().any(axis=1)
    invalidos |= vendas["quantidade"].le(0)
    invalidos |= vendas["preco_unitario"].lt(0) | vendas["custo_unitario"].lt(0)
    for coluna in ("quantidade", "preco_unitario", "custo_unitario"):
        invalidos |= ~np.isfinite(vendas[coluna].astype(float))
    invalidos |= vendas["quantidade"].mod(1).ne(0)
    if invalidos.any():
        raise ValueError(
            f"Há {int(invalidos.sum())} linha(s) inválida(s); passe somente vendas tratadas."
        )

    # Inputs finitos ainda podem gerar overflow durante a multiplicação.
    with np.errstate(over="ignore", invalid="ignore"):
        vendas["faturamento"] = vendas["quantidade"] * vendas["preco_unitario"].astype(float)
        vendas["custo_total"] = vendas["quantidade"] * vendas["custo_unitario"].astype(float)
        vendas["lucro_bruto"] = vendas["faturamento"] - vendas["custo_total"]

    colunas_financeiras = ("faturamento", "custo_total", "lucro_bruto")
    valores_nao_finitos = ~np.isfinite(vendas.loc[:, colunas_financeiras].to_numpy(dtype=float))
    if valores_nao_finitos.any():
        linhas_invalidas = int(valores_nao_finitos.any(axis=1).sum())
        raise ValueError(
            f"Há {linhas_invalidas} linha(s) cujo cálculo financeiro excede o limite numérico."
        )
    return vendas


def _agrupar_metricas(vendas, dimensao):
    """Agrega valores financeiros e unidades por uma dimensão comercial."""
    resumo = (
        vendas.groupby(dimensao, dropna=False)
        .agg(
            faturamento=("faturamento", "sum"),
            custo_total=("custo_total", "sum"),
            lucro_bruto=("lucro_bruto", "sum"),
            unidades_vendidas=("quantidade", "sum"),
            quantidade_vendas=("id_venda", "nunique"),
        )
        .reset_index()
    )
    colunas_financeiras = ("faturamento", "custo_total", "lucro_bruto")
    somas_nao_finitas = ~np.isfinite(
        resumo.loc[:, colunas_financeiras].to_numpy(dtype=float)
    )
    if somas_nao_finitas.any():
        raise ValueError(
            "A agregação financeira excede o limite numérico para uma dimensão."
        )

    receita = resumo["faturamento"].to_numpy(dtype=float)
    lucro = resumo["lucro_bruto"].to_numpy(dtype=float)
    resumo["margem_lucro_pct"] = np.divide(
        lucro,
        receita,
        out=np.full(len(resumo), np.nan),
        where=receita != 0,
    ) * 100
    return resumo


def _calcular_indicadores_preparados(vendas, produtos, categorias, vendedores):
    with np.errstate(over="ignore", invalid="ignore"):
        faturamento = float(vendas["faturamento"].sum())
        custo = float(vendas["custo_total"].sum())
        lucro = float(vendas["lucro_bruto"].sum())
    if not np.isfinite([faturamento, custo, lucro]).all():
        raise ValueError("A soma dos indicadores financeiros excede o limite numérico.")
    numero_vendas = int(vendas["id_venda"].nunique())
    margem = (lucro / faturamento * 100) if faturamento else None

    return {
        "faturamento_total": faturamento,
        "custo_total": custo,
        "lucro_bruto": lucro,
        "margem_lucro_pct": margem,
        "ticket_medio": faturamento / numero_vendas if numero_vendas else 0.0,
        "quantidade_vendas": numero_vendas,
        "unidades_vendidas": int(vendas["quantidade"].sum()),
        "produto_mais_vendido": produtos.iloc[0]["produto"],
        "categoria_mais_rentavel": categorias.iloc[0]["categoria"],
        "melhor_vendedor": vendedores.iloc[0]["vendedor"],
    }


def calcular_indicadores(df):
    """Calcula KPIs. Produto usa unidades, categoria usa lucro e vendedor usa receita."""
    vendas = preparar_vendas(df)
    produtos = _agrupar_metricas(vendas, "produto").sort_values(
        ["unidades_vendidas", "produto"], ascending=[False, True], kind="stable"
    )
    categorias = _agrupar_metricas(vendas, "categoria").sort_values(
        ["lucro_bruto", "categoria"], ascending=[False, True], kind="stable"
    )
    vendedores = _agrupar_metricas(vendas, "vendedor").sort_values(
        ["faturamento", "vendedor"], ascending=[False, True], kind="stable"
    )
    return _calcular_indicadores_preparados(vendas, produtos, categorias, vendedores)


def _desempenho_mensal_preparado(vendas):
    vendas_mensais = vendas.assign(mes=vendas["data"].dt.to_period("M").astype(str))
    resumo = _agrupar_metricas(vendas_mensais, "mes")
    return resumo.sort_values("mes").reset_index(drop=True)


def desempenho_mensal(df):
    """Retorna faturamento, custos, lucro, margem e volume por mês."""
    return _desempenho_mensal_preparado(preparar_vendas(df))


def _resumo_dimensao_preparado(vendas, dimensao):
    resumo = _agrupar_metricas(vendas, dimensao)
    return resumo.sort_values(
        ["faturamento", dimensao], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)


def resumo_por_dimensao(df, dimensao):
    """Resume faturamento, custos, lucro e unidades por produto, categoria ou vendedor."""
    dimensoes_permitidas = {"produto", "categoria", "vendedor"}
    if dimensao not in dimensoes_permitidas:
        opcoes = ", ".join(sorted(dimensoes_permitidas))
        raise ValueError(f"Dimensão inválida: {dimensao}. Use: {opcoes}.")

    vendas = preparar_vendas(df)
    return _resumo_dimensao_preparado(vendas, dimensao)


def analisar_vendas(df):
    """Calcula uma análise completa após preparar os dados uma única vez."""
    vendas = preparar_vendas(df)
    produtos = _agrupar_metricas(vendas, "produto").sort_values(
        ["unidades_vendidas", "produto"], ascending=[False, True], kind="stable"
    )
    categorias = _agrupar_metricas(vendas, "categoria").sort_values(
        ["lucro_bruto", "categoria"], ascending=[False, True], kind="stable"
    )
    vendedores = _agrupar_metricas(vendas, "vendedor").sort_values(
        ["faturamento", "vendedor"], ascending=[False, True], kind="stable"
    )
    return {
        "vendas": vendas,
        "indicadores": _calcular_indicadores_preparados(
            vendas, produtos, categorias, vendedores
        ),
        "mensal": _desempenho_mensal_preparado(vendas),
        "categorias": categorias.reset_index(drop=True),
        "produtos": produtos.reset_index(drop=True),
        "vendedores": vendedores.reset_index(drop=True),
    }


def carregar_dados_processados(caminho=ARQUIVO_PROCESSADO):
    """Lê o CSV produzido pelo módulo de limpeza."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(
            f"Base processada não encontrada: {caminho}. Execute data_cleaner.py primeiro."
        )
    return pd.read_csv(caminho, encoding="utf-8-sig")


if __name__ == "__main__":
    dados = carregar_dados_processados()
    indicadores = calcular_indicadores(dados)
    print("===== INDICADORES COMERCIAIS =====")
    for nome, valor in indicadores.items():
        if isinstance(valor, float):
            exibido = (
                formatar_percentual_br(valor)
                if "pct" in nome
                else formatar_moeda_br(valor)
            )
            print(f"{nome}: {exibido}")
        else:
            print(f"{nome}: {valor}")

    print("\n===== DESEMPENHO MENSAL =====")
    print(desempenho_mensal(dados).to_string(index=False))

# -*- coding: utf-8 -*-
"""Geração de gráficos comerciais em PNG com Matplotlib e Seaborn."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import seaborn as sns

from .sales_analysis import ARQUIVO_PROCESSADO, carregar_dados_processados, preparar_vendas
from .formatting import formatar_moeda_br


BASE_DIR = Path(__file__).resolve().parent.parent
DIRETORIO_GRAFICOS = BASE_DIR / "data" / "reports" / "graficos"
AZUL_ESCURO = "#12304A"
AZUL = "#2F80ED"
VERDE = "#27AE60"
def _configurar_estilo():
    sns.set_theme(
        style="whitegrid",
        context="notebook",
        rc={
            "axes.titleweight": "bold",
            "axes.titlesize": 14,
            "axes.labelcolor": AZUL_ESCURO,
            "text.color": AZUL_ESCURO,
            "xtick.color": AZUL_ESCURO,
            "ytick.color": AZUL_ESCURO,
            "grid.color": "#E6EDF2",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        },
    )


def _formatar_reais(valor, _posicao):
    return formatar_moeda_br(valor, casas=0)


def _salvar(figura, caminho):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    figura.tight_layout()
    figura.savefig(caminho, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(figura)
    return caminho


def _dados_mensais(vendas):
    mensal = vendas.assign(mes=vendas["data"].dt.to_period("M").astype(str))
    return (
        mensal.groupby("mes", as_index=False)
        .agg(
            faturamento=("faturamento", "sum"),
            custo_total=("custo_total", "sum"),
            lucro_bruto=("lucro_bruto", "sum"),
        )
        .sort_values("mes")
    )


def gerar_graficos(df, diretorio_saida=DIRETORIO_GRAFICOS):
    """Gera os seis gráficos pedidos e retorna os caminhos dos arquivos.

    A função recebe vendas limpas, enriquece uma cópia e não altera o DataFrame
    original. Os arquivos são salvos no diretório indicado pelo chamador.
    """
    vendas = preparar_vendas(df)
    mensal = _dados_mensais(vendas)
    return _gerar_graficos_preparados(vendas, mensal, diretorio_saida)


def gerar_graficos_da_analise(analise, diretorio_saida=DIRETORIO_GRAFICOS):
    """Gera gráficos a partir de ``analisar_vendas`` sem preparar a base de novo."""
    return _gerar_graficos_preparados(
        analise["vendas"], analise["mensal"], diretorio_saida
    )


def _gerar_graficos_preparados(vendas, mensal, diretorio_saida):
    _configurar_estilo()
    destino = Path(diretorio_saida)
    arquivos = {}

    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.lineplot(data=mensal, x="mes", y="faturamento", marker="o", color=AZUL, ax=eixo)
    eixo.set(title="Faturamento mensal", xlabel="Mês", ylabel="Faturamento")
    eixo.set_ylim(bottom=0)
    eixo.yaxis.set_major_formatter(FuncFormatter(_formatar_reais))
    eixo.tick_params(axis="x", rotation=30)
    arquivos["faturamento_mensal"] = _salvar(figura, destino / "faturamento_mensal.png")

    categoria = (
        vendas.groupby("categoria", as_index=False)["lucro_bruto"]
        .sum()
        .sort_values("lucro_bruto", ascending=False)
    )
    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.barplot(data=categoria, x="lucro_bruto", y="categoria", color=VERDE, ax=eixo)
    eixo.set(title="Lucro bruto por categoria", xlabel="Lucro bruto", ylabel="Categoria")
    eixo.xaxis.set_major_formatter(FuncFormatter(_formatar_reais))
    arquivos["lucro_por_categoria"] = _salvar(figura, destino / "lucro_por_categoria.png")

    produtos = (
        vendas.groupby("produto", as_index=False)["quantidade"]
        .sum()
        .rename(columns={"quantidade": "unidades_vendidas"})
        .sort_values(["unidades_vendidas", "produto"], ascending=[False, True])
        .head(10)
        .sort_values("unidades_vendidas")
    )
    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.barplot(data=produtos, x="unidades_vendidas", y="produto", color=AZUL, ax=eixo)
    eixo.set(title="Produtos mais vendidos", xlabel="Unidades vendidas", ylabel="Produto")
    arquivos["produtos_mais_vendidos"] = _salvar(
        figura, destino / "produtos_mais_vendidos.png"
    )

    vendedores = (
        vendas.groupby("vendedor", as_index=False)["faturamento"]
        .sum()
        .sort_values(["faturamento", "vendedor"], ascending=[False, True])
        .head(10)
        .sort_values("faturamento")
    )
    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.barplot(data=vendedores, x="faturamento", y="vendedor", color=VERDE, ax=eixo)
    eixo.set(title="Faturamento por vendedor", xlabel="Faturamento", ylabel="Vendedor")
    eixo.xaxis.set_major_formatter(FuncFormatter(_formatar_reais))
    arquivos["desempenho_vendedores"] = _salvar(
        figura, destino / "desempenho_vendedores.png"
    )

    diario = (
        vendas.assign(dia=vendas["data"].dt.normalize())
        .groupby("dia", as_index=False)["faturamento"]
        .sum()
        .sort_values("dia")
    )
    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.lineplot(data=diario, x="dia", y="faturamento", marker="o", color=AZUL, ax=eixo)
    eixo.set(title="Evolução diária das vendas", xlabel="Data", ylabel="Faturamento")
    eixo.yaxis.set_major_formatter(FuncFormatter(_formatar_reais))
    figura.autofmt_xdate()
    arquivos["evolucao_vendas"] = _salvar(figura, destino / "evolucao_vendas.png")

    comparativo = mensal.melt(
        id_vars="mes",
        value_vars=("faturamento", "custo_total"),
        var_name="indicador",
        value_name="valor",
    )
    comparativo["indicador"] = comparativo["indicador"].map(
        {"faturamento": "Faturamento", "custo_total": "Custos"}
    )
    figura, eixo = plt.subplots(figsize=(10, 5.5))
    sns.barplot(
        data=comparativo,
        x="mes",
        y="valor",
        hue="indicador",
        palette={"Faturamento": AZUL, "Custos": VERDE},
        ax=eixo,
    )
    eixo.set(title="Faturamento e custos por mês", xlabel="Mês", ylabel="Valor")
    eixo.yaxis.set_major_formatter(FuncFormatter(_formatar_reais))
    eixo.legend(title="")
    arquivos["faturamento_vs_custos"] = _salvar(
        figura, destino / "faturamento_vs_custos.png"
    )

    return arquivos


if __name__ == "__main__":
    dados = carregar_dados_processados(ARQUIVO_PROCESSADO)
    resultados = gerar_graficos(dados)
    print("Gráficos gerados:")
    for nome, caminho in resultados.items():
        print(f"- {nome}: {caminho}")

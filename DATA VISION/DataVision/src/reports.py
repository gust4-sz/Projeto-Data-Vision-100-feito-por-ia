# -*- coding: utf-8 -*-
"""Exportação de análises comerciais para CSV e Excel."""
from pathlib import Path
from io import BytesIO

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .export_safety import proteger_dados_para_planilha
from .sales_analysis import (
    BASE_DIR,
    analisar_vendas,
)


DIRETORIO_RELATORIOS = BASE_DIR / "data" / "reports"
COR_CABECALHO = "12304A"
COLUNAS_MOEDA = {"faturamento", "custo_total", "lucro_bruto", "ticket_medio"}


def _tabela_indicadores(indicadores):
    """Transforma os KPIs em formato tabular para Excel e CSV."""
    return pd.DataFrame(
        [{"indicador": nome, "valor": valor} for nome, valor in indicadores.items()]
    )


def _formatar_planilha(planilha):
    """Aplica cabeçalho, filtros, congelamento e formatos numéricos básicos."""
    planilha.freeze_panes = "A2"
    planilha.auto_filter.ref = planilha.dimensions
    for celula in planilha[1]:
        celula.fill = PatternFill("solid", fgColor=COR_CABECALHO)
        celula.font = Font(color="FFFFFF", bold=True)
        celula.alignment = Alignment(vertical="center")

    titulos = {celula.column: str(celula.value) for celula in planilha[1]}
    for indice, titulo in titulos.items():
        letra = get_column_letter(indice)
        largura = max(
            (len(str(celula.value or "")) for celula in planilha[letra]),
            default=12,
        )
        planilha.column_dimensions[letra].width = min(max(largura + 2, 12), 42)

        if titulo in COLUNAS_MOEDA:
            for celula in planilha[letra][1:]:
                celula.number_format = '"R$" #,##0.00'
        elif titulo == "margem_lucro_pct":
            for celula in planilha[letra][1:]:
                celula.number_format = '0.00"%"'

    if planilha.title == "Indicadores":
        for linha in planilha.iter_rows(min_row=2, min_col=1, max_col=2):
            indicador, valor = linha[0].value, linha[1]
            if indicador in COLUNAS_MOEDA or indicador == "faturamento_total":
                valor.number_format = '"R$" #,##0.00'
            elif indicador == "margem_lucro_pct":
                valor.number_format = '0.00"%"'


def _abas_relatorio(analise, custo_disponivel=True, quantidade_disponivel=True):
    indicadores = _tabela_indicadores(analise["indicadores"])
    abas = {
        "Indicadores": indicadores,
        "Mensal": analise["mensal"],
        "Categorias": analise["categorias"],
        "Produtos": analise["produtos"],
        "Vendedores": analise["vendedores"],
        "Vendas": analise["vendas"],
    }
    indicadores_indisponiveis = set()
    if not custo_disponivel:
        indicadores_indisponiveis.update(
            {"custo_total", "lucro_bruto", "margem_lucro_pct", "categoria_mais_rentavel"}
        )
        colunas_financeiras = {"custo_total", "lucro_bruto", "margem_lucro_pct"}
        for nome in ("Mensal", "Categorias", "Produtos", "Vendedores", "Vendas"):
            abas[nome] = abas[nome].drop(
                columns=[coluna for coluna in colunas_financeiras | {"custo_unitario"} if coluna in abas[nome]]
            )
    if not quantidade_disponivel:
        indicadores_indisponiveis.update({"unidades_vendidas", "produto_mais_vendido"})
        for nome in ("Mensal", "Categorias", "Produtos", "Vendedores", "Vendas"):
            abas[nome] = abas[nome].drop(
                columns=[coluna for coluna in ("unidades_vendidas", "quantidade", "preco_unitario") if coluna in abas[nome]]
            )
    if indicadores_indisponiveis:
        abas["Indicadores"] = abas["Indicadores"].loc[
            ~abas["Indicadores"]["indicador"].isin(indicadores_indisponiveis)
        ]
    return abas


def _excel_em_memoria(abas):
    arquivo = BytesIO()
    with pd.ExcelWriter(arquivo, engine="openpyxl") as escritor:
        for nome, tabela in abas.items():
            proteger_dados_para_planilha(tabela).to_excel(
                escritor, sheet_name=nome, index=False
            )
        for planilha in escritor.book.worksheets:
            _formatar_planilha(planilha)
    return arquivo.getvalue()


def gerar_excel_em_memoria(df, custo_disponivel=True, quantidade_disponivel=True):
    """Retorna o relatório Excel como bytes, sem criar arquivos no disco."""
    return _excel_em_memoria(
        _abas_relatorio(analisar_vendas(df), custo_disponivel, quantidade_disponivel)
    )


def gerar_relatorio(df, diretorio_saida=DIRETORIO_RELATORIOS):
    """Gera CSVs de resumo e uma pasta Excel com abas temáticas.

    O DataFrame recebido não é alterado. O Excel reúne indicadores, resultados
    mensais e por dimensão, além das vendas com os cálculos financeiros.
    """
    return gerar_relatorio_da_analise(analisar_vendas(df), diretorio_saida)


def gerar_relatorio_da_analise(analise, diretorio_saida=DIRETORIO_RELATORIOS):
    """Exporta os resultados de ``analisar_vendas`` sem recalcular métricas."""
    vendas = analise["vendas"]
    indicadores = analise["indicadores"]
    tabela_kpis = _tabela_indicadores(indicadores)

    destino = Path(diretorio_saida)
    destino.mkdir(parents=True, exist_ok=True)
    arquivos = {
        "indicadores_csv": destino / "indicadores_vendas.csv",
        "vendas_csv": destino / "vendas_analisadas.csv",
        "relatorio_excel": destino / "relatorio_vendas.xlsx",
    }
    proteger_dados_para_planilha(tabela_kpis).to_csv(
        arquivos["indicadores_csv"], index=False, encoding="utf-8-sig"
    )
    proteger_dados_para_planilha(vendas).to_csv(
        arquivos["vendas_csv"], index=False, encoding="utf-8-sig"
    )
    arquivos["relatorio_excel"].write_bytes(
        _excel_em_memoria(_abas_relatorio(analise))
    )

    return arquivos


if __name__ == "__main__":
    from .sales_analysis import carregar_dados_processados

    dados = carregar_dados_processados()
    resultados = gerar_relatorio(dados)
    print("Relatórios gerados:")
    for nome, caminho in resultados.items():
        print(f"- {nome}: {caminho}")

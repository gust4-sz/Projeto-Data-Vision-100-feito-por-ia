"""Geração de relatórios alinhados aos filtros da sessão."""
from io import BytesIO

import pandas as pd
import streamlit as st

from dashboard.shared import (
    cabecalho_pagina,
    exibir_estado_vazio,
    filtrar_base,
    obter_contexto,
    remover_colunas_indisponiveis,
)
from src.export_safety import proteger_dados_para_planilha
from src.sales_analysis import analisar_vendas


cabecalho_pagina("Relatórios", "Prepare arquivos CSV ou Excel a partir dos filtros selecionados.")
dados, _, _, custo_disponivel, quantidade_disponivel, _ = obter_contexto()
if dados.empty:
    exibir_estado_vazio()
    st.stop()
filtrados = filtrar_base(dados, "relatorios")
if filtrados.empty:
    st.info("Nenhuma venda corresponde aos filtros selecionados.")
    st.stop()

tipo = st.selectbox(
    "Tipo de relatório",
    ["Vendas", "Financeiro mensal", "Produtos", "Categorias", "Vendedores"],
)
analise = analisar_vendas(filtrados)
tabelas = {
    "Vendas": analise["vendas"],
    "Financeiro mensal": analise["mensal"],
    "Produtos": analise["produtos"],
    "Categorias": analise["categorias"],
    "Vendedores": analise["vendedores"],
}
relatorio = tabelas[tipo]
relatorio = remover_colunas_indisponiveis(relatorio, custo_disponivel, quantidade_disponivel)
st.caption(f"{len(relatorio)} linha(s) no relatório · Os filtros atuais foram aplicados.")
st.dataframe(relatorio, hide_index=True, width="stretch")

protegido = proteger_dados_para_planilha(relatorio)
csv = protegido.to_csv(index=False).encode("utf-8-sig")
saida_excel = BytesIO()
with pd.ExcelWriter(saida_excel, engine="openpyxl") as escritor:
    protegido.to_excel(escritor, index=False, sheet_name=tipo[:31])
    planilha = escritor.sheets[tipo[:31]]
    planilha.freeze_panes = "A2"
    planilha.auto_filter.ref = planilha.dimensions
    for coluna in planilha.columns:
        largura = min(max(max(len(str(celula.value or "")) for celula in coluna) + 2, 12), 42)
        planilha.column_dimensions[coluna[0].column_letter].width = largura

col_csv, col_excel = st.columns(2)
nome_base = tipo.lower().replace(" ", "_")
col_csv.download_button("Baixar CSV", csv, f"relatorio_{nome_base}.csv", "text/csv")
col_excel.download_button(
    "Baixar Excel", saida_excel.getvalue(), f"relatorio_{nome_base}.xlsx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
st.caption("PDF não está disponível nesta versão. Use Excel para preservar tabelas e filtros.")

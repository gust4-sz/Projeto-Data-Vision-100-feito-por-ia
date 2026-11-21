"""Comparativo de desempenho entre vendedores."""
import streamlit as st

from dashboard.shared import (
    cabecalho_pagina,
    exibir_estado_vazio,
    exibir_grafico,
    filtrar_base,
    obter_contexto,
    mostrar_tabela_com_download,
)
from src.sales_analysis import analisar_vendas


cabecalho_pagina("Desempenho Comercial", "Compare indicadores individuais sem depender de uma única métrica.")
dados, _, _, custo_disponivel, quantidade_disponivel, _ = obter_contexto()
if dados.empty:
    exibir_estado_vazio()
    st.stop()
filtrados = filtrar_base(dados, "comercial")
if filtrados.empty:
    st.info("Nenhuma venda corresponde aos filtros selecionados.")
    st.stop()

vendedores = analisar_vendas(filtrados)["vendedores"].copy()
if not custo_disponivel:
    st.warning("A base não contém custos; os valores de lucro e margem não são conclusivos.")
exibir_grafico(vendedores, "vendedor", "faturamento", "Faturamento por vendedor")
vendedores["ticket_medio"] = vendedores["faturamento"] / vendedores["quantidade_vendas"]
colunas_ocultas = []
if not custo_disponivel:
    colunas_ocultas.extend(["custo_total", "lucro_bruto", "margem_lucro_pct"])
if not quantidade_disponivel:
    colunas_ocultas.append("unidades_vendidas")
vendedores = vendedores.drop(columns=colunas_ocultas)
mostrar_tabela_com_download(vendedores, "desempenho_vendedores.csv", "Baixar desempenho")
st.caption("A tabela apresenta faturamento, lucro, margem, unidades, vendas e ticket médio para uma leitura equilibrada.")

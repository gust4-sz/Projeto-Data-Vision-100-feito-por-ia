"""Análise de produtos e categorias."""
import streamlit as st

from dashboard.shared import (
    cabecalho_pagina,
    exibir_estado_vazio,
    exibir_grafico,
    filtrar_base,
    obter_contexto,
)
from src.sales_analysis import analisar_vendas


cabecalho_pagina("Produtos e Categorias", "Compare volume, faturamento, lucro e margem.")
dados, _, _, custo_disponivel, quantidade_disponivel, _ = obter_contexto()
if dados.empty:
    exibir_estado_vazio()
    st.stop()
filtrados = filtrar_base(dados, "produtos")
if filtrados.empty:
    st.info("Nenhuma venda corresponde aos filtros selecionados.")
    st.stop()

analise = analisar_vendas(filtrados)
if not custo_disponivel:
    st.warning("A base não contém custo; lucro e margem não podem ser calculados com segurança.")
produtos = analise["produtos"].copy()
categorias = analise["categorias"].copy()
opcoes_indicador = ["faturamento"]
if quantidade_disponivel:
    opcoes_indicador.insert(0, "unidades_vendidas")
if custo_disponivel:
    opcoes_indicador.extend(["lucro_bruto", "margem_lucro_pct"])
coluna = st.selectbox(
    "Classificar produtos por",
    opcoes_indicador,
    format_func=lambda valor: {
        "unidades_vendidas": "Unidades vendidas",
        "faturamento": "Faturamento",
        "lucro_bruto": "Lucro bruto",
        "margem_lucro_pct": "Margem (%)",
    }[valor],
)
top_produtos = produtos.sort_values(coluna, ascending=False).head(15)
exibir_grafico(top_produtos, "produto", coluna, "Produtos em destaque", "bar")
st.subheader("Menores resultados na métrica selecionada")
st.caption("Este recorte aponta os menores valores observados; não determina a causa do desempenho.")
st.dataframe(
    produtos.sort_values(coluna, ascending=True).head(5)[["produto", coluna]],
    hide_index=True,
    width="stretch",
)
if custo_disponivel:
    exibir_grafico(categorias, "categoria", "lucro_bruto", "Lucro por categoria", "bar")
opcoes = produtos["produto"].tolist()
produto_selecionado = st.selectbox("Ver detalhes do produto", opcoes)
detalhe = produtos.loc[produtos["produto"].eq(produto_selecionado)].iloc[0]
descricao_unidades = (
    f"{int(detalhe['unidades_vendidas'])} unidades, " if quantidade_disponivel else ""
)
st.write(
    f"**{produto_selecionado}** registrou {descricao_unidades}"
    f"faturamento de R$ {detalhe['faturamento']:,.2f} e "
    f"{int(detalhe['quantidade_vendas'])} venda(s) no período filtrado."
)

"""Exploração detalhada das transações comerciais."""
import streamlit as st

from dashboard.shared import (
    base_widget_key,
    cabecalho_pagina,
    exibir_estado_vazio,
    filtrar_base,
    obter_contexto,
    remover_colunas_indisponiveis,
)
from src.export_safety import proteger_dados_para_planilha
from src.sales_analysis import analisar_vendas


cabecalho_pagina("Análise de Vendas", "Pesquise, filtre e exporte as transações.")
dados, pendencias, _, custo_disponivel, quantidade_disponivel, nome_base = obter_contexto()
st.caption(f"Base ativa: {nome_base}")
if dados.empty:
    exibir_estado_vazio()
    st.stop()

filtrados = filtrar_base(dados, "vendas")
if filtrados.empty:
    st.info("Nenhuma venda corresponde aos filtros selecionados.")
    st.stop()

analise = analisar_vendas(filtrados)
indicadores = analise["indicadores"]
cards = st.columns(3)
cards[0].metric(
    "Faturamento",
    f"R$ {indicadores['faturamento_total']:,.2f}",
    help="Soma do faturamento das transações que atendem aos filtros.",
)
cards[1].metric(
    "Vendas",
    f"{indicadores['quantidade_vendas']:,}",
    help="Quantidade de identificadores de venda únicos no período.",
)
cards[2].metric(
    "Unidades",
    f"{indicadores['unidades_vendidas']:,}" if quantidade_disponivel else "Indisponível",
    help="Soma das unidades vendidas; indisponível se a base não informa quantidades."
    if quantidade_disponivel else "A base ativa não informa a quantidade de itens.",
)
termo = st.text_input("Pesquisar vendas", placeholder="ID, produto, categoria ou vendedor")
exibir = analise["vendas"]
exibir = remover_colunas_indisponiveis(exibir, custo_disponivel, quantidade_disponivel)
if termo.strip():
    colunas = ["id_venda", "produto", "categoria", "vendedor"]
    mascara = exibir[colunas].astype("string").apply(
        lambda coluna: coluna.str.contains(termo.strip(), case=False, na=False)
    ).any(axis=1)
    exibir = exibir.loc[mascara]
st.caption(f"{len(exibir)} transação(ões) encontrada(s). Clique nos cabeçalhos para ordenar.")
linhas_por_pagina = st.selectbox(
    "Linhas por página", [10, 25, 50, 100], index=1,
    key=base_widget_key("vendas_linhas_por_pagina"),
)
paginas = max(1, (len(exibir) + linhas_por_pagina - 1) // linhas_por_pagina)
chave_pagina = base_widget_key("vendas_pagina")
if st.session_state.get(chave_pagina, 1) > paginas:
    st.session_state[chave_pagina] = paginas
pagina = st.number_input(
    "Página", min_value=1, max_value=paginas, value=1, step=1, key=chave_pagina
)
inicio = (pagina - 1) * linhas_por_pagina
st.caption(f"Página {pagina} de {paginas}")
st.dataframe(exibir.iloc[inicio:inicio + linhas_por_pagina], hide_index=True, width="stretch")
csv = proteger_dados_para_planilha(exibir).to_csv(index=False).encode("utf-8-sig")
st.download_button("Baixar vendas filtradas", csv, "vendas_filtradas.csv", "text/csv")

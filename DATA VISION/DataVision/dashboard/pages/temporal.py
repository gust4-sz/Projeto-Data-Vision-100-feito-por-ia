"""Evolução temporal, variações e comparação de períodos."""
import streamlit as st

from dashboard.shared import (
    base_widget_key,
    cabecalho_pagina,
    exibir_estado_vazio,
    exibir_grafico,
    filtrar_base,
    obter_contexto,
)
from src.sales_analysis import analisar_vendas


cabecalho_pagina("Análise Temporal", "Acompanhe a evolução e compare períodos equivalentes.")
dados, _, _, custo_disponivel, _, _ = obter_contexto()
if dados.empty:
    exibir_estado_vazio()
    st.stop()
filtrados = filtrar_base(dados, "temporal")
if filtrados.empty:
    st.info("Nenhuma venda corresponde aos filtros selecionados.")
    st.stop()

analise = analisar_vendas(filtrados)
mensal = analise["mensal"]
exibir_grafico(mensal, "mes", "faturamento", "Faturamento mensal", "line")
if custo_disponivel:
    exibir_grafico(mensal, "mes", "lucro_bruto", "Lucro bruto mensal", "line")
else:
    st.info("A evolução de lucro fica indisponível porque a base não contém custos.")
if len(mensal) < 2:
    st.info("Há menos de dois meses com vendas; não é possível comparar a variação mensal.")
else:
    mensal = mensal.sort_values("mes")
    atual, anterior = mensal.iloc[-1], mensal.iloc[-2]
    if anterior["faturamento"] == 0:
        st.info("O mês anterior não teve faturamento; a variação percentual não é definida.")
    else:
        variacao = (atual["faturamento"] / anterior["faturamento"] - 1) * 100
        st.metric(
            f"Variação de {anterior['mes']} para {atual['mes']}",
            f"{variacao:+.1f}%",
            help="Comparação do faturamento do último mês disponível com o mês anterior.",
        )

periodos = analise["vendas"]["data"].dt.to_period("M")
meses_com_dados = periodos.nunique()
amplitude_meses = (
    periodos.max().ordinal - periodos.min().ordinal + 1 if meses_com_dados else 0
)
st.subheader("Sazonalidade")
if meses_com_dados >= 24 and amplitude_meses >= 24:
    vendas_sazonais = analise["vendas"].assign(
        periodo=analise["vendas"]["data"].dt.to_period("M")
    )
    totais_mensais = (
        vendas_sazonais.groupby("periodo", as_index=False)["faturamento"]
        .sum()
        .assign(mes_numero=lambda tabela: tabela["periodo"].dt.month)
    )
    sazonalidade = (
        totais_mensais.groupby("mes_numero", as_index=False)["faturamento"]
        .mean()
        .rename(columns={"faturamento": "faturamento_medio"})
    )
    meses_pt = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    sazonalidade["mês"] = sazonalidade["mes_numero"].map(lambda mes: meses_pt[mes - 1])
    exibir_grafico(
        sazonalidade,
        "mês",
        "faturamento_medio",
        "Faturamento médio por mês do ano",
    )
else:
    st.info("São necessários pelo menos 24 meses com dados para observar um padrão sazonal entre anos.")

datas = filtrados["data"].dt.date
st.subheader("Comparar dois períodos")
col_a, col_b = st.columns(2)
with col_a:
    periodo_a = st.date_input(
        "Período A",
        value=(datas.min(), datas.max()),
        min_value=datas.min(),
        max_value=datas.max(),
        key=base_widget_key("temporal_a"),
    )
with col_b:
    periodo_b = st.date_input(
        "Período B",
        value=(datas.min(), datas.max()),
        min_value=datas.min(),
        max_value=datas.max(),
        key=base_widget_key("temporal_b"),
    )

def faturamento_periodo(intervalo):
    if not isinstance(intervalo, (tuple, list)):
        intervalo = (intervalo, intervalo)
    elif len(intervalo) == 1:
        intervalo = (intervalo[0], intervalo[0])
    mascara = datas.between(intervalo[0], intervalo[1])
    linhas = filtrados.loc[mascara]
    return float(analisar_vendas(linhas)["indicadores"]["faturamento_total"]) if not linhas.empty else 0.0

valor_a, valor_b = faturamento_periodo(periodo_a), faturamento_periodo(periodo_b)
st.write(f"Período A: R$ {valor_a:,.2f} · Período B: R$ {valor_b:,.2f}")
if valor_a == 0:
    st.info("A comparação percentual não está disponível porque o período A não teve faturamento.")
else:
    st.caption(f"Variação de B em relação a A: {(valor_b / valor_a - 1) * 100:+.1f}%.")

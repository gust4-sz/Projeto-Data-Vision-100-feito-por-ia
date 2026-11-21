"""Orientações de uso do DataVision em linguagem simples."""
import streamlit as st


st.title("Central de Ajuda")
st.caption("Orientações rápidas para explorar o DataVision.")

st.subheader("Como começar")
st.markdown(
    """
    1. Abra **Visão geral** na navegação lateral.
    2. Se quiser analisar outra base, use **Importar vendas**.
    3. Ajuste o período e os filtros de produto, categoria e vendedor.
    4. Baixe as vendas filtradas em CSV ou o relatório em Excel.
    """
)

with st.expander("Como importar meus dados?"):
    st.markdown(
        "Envie um arquivo CSV ou Excel na **Central de Dados**, confira a prévia e "
        "associe cada coluna ao campo correspondente. A data e os valores de "
        "faturamento (ou quantidade e preço unitário) são necessários para análise. "
        "O arquivo original não é sobrescrito."
    )

with st.expander("Como interpretar filtros e gráficos?"):
    st.markdown(
        "Os filtros de período, produto, categoria e vendedor limitam os registros "
        "usados nos indicadores e tabelas da página. Gráficos mostram os valores "
        "calculados; eles não explicam sozinhos as causas de uma mudança."
    )

with st.expander("Como exportar relatórios?"):
    st.markdown(
        "Abra **Relatórios**, escolha o tipo e baixe CSV ou Excel. O arquivo contém "
        "os mesmos registros e filtros exibidos na tela."
    )

st.subheader("O que significam os indicadores?")
st.markdown(
    """
    - **Faturamento:** quantidade vendida multiplicada pelo preço unitário.
    - **Custos:** quantidade vendida multiplicada pelo custo unitário.
    - **Lucro bruto:** faturamento menos custos.
    - **Margem:** parcela do faturamento que corresponde ao lucro bruto.
    - **Ticket médio:** faturamento dividido pela quantidade de vendas.
    - **Unidades:** soma das quantidades vendidas.
    """
)

st.info(
    "Os indicadores refletem os registros válidos e os filtros selecionados. "
    "Registros com inconsistências ficam separados para investigação. Insights são "
    "descrições calculadas, não recomendações causais."
)

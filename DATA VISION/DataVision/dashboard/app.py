# -*- coding: utf-8 -*-
"""Dashboard interativo do DataVision para a Nexus Commerce."""
from pathlib import Path
import sys

import streamlit as st

st.set_page_config(
    page_title="DataVision | Nexus Commerce",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

PROJETO = Path(__file__).resolve().parents[1]
if str(PROJETO) not in sys.path:
    sys.path.insert(0, str(PROJETO))

from src.data_cleaner import (  # noqa: E402
    ARQUIVO_TESTE,
    padronizar_dados,
    separar_para_investigacao,
)
from src.data_loader import carregar_upload  # noqa: E402
from src.reports import gerar_excel_em_memoria  # noqa: E402
from src.export_safety import proteger_dados_para_planilha  # noqa: E402
from src.formatting import (  # noqa: E402
    formatar_inteiro_br,
    formatar_moeda_br,
    formatar_percentual_br,
)
from src.sales_analysis import (  # noqa: E402
    analisar_vendas,
)


ARQUIVO_PADRAO = PROJETO / "data" / "raw" / "vendas.csv"


@st.cache_data(show_spinner=False, max_entries=8)
def carregar_e_limpar(nome_arquivo, conteudo):
    """Lê CSV/Excel, valida o esquema e devolve dados válidos e pendências."""
    original = carregar_upload(nome_arquivo, conteudo)
    padronizados = padronizar_dados(original)
    validos, pendencias = separar_para_investigacao(padronizados)
    return validos, pendencias, len(original)


@st.cache_data(show_spinner=False, max_entries=8)
def analisar_dados_cacheados(dados):
    """Calcula KPIs e agregações uma vez para cada conjunto filtrado."""
    return analisar_vendas(dados)


def obter_periodo(selecao, data_minima, data_maxima):
    if isinstance(selecao, (tuple, list)):
        if len(selecao) == 2:
            return selecao[0], selecao[1]
        if len(selecao) == 1:
            return selecao[0], selecao[0]
        return data_minima, data_maxima
    return selecao, selecao


def gerar_csv_download(dados):
    """Cria CSV UTF-8 protegido contra texto interpretado como fórmula."""
    dados_exportados = proteger_dados_para_planilha(dados)
    return dados_exportados.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner="Preparando relatório Excel...", max_entries=8)
def gerar_excel_cache(dados):
    return gerar_excel_em_memoria(dados)


def aplicar_filtros(dados, periodo, produtos, categorias, vendedores):
    inicio, fim = obter_periodo(periodo, dados["data"].min().date(), dados["data"].max().date())
    datas = dados["data"].dt.date
    filtro = datas.between(inicio, fim)
    filtro &= dados["produto"].isin(produtos)
    filtro &= dados["categoria"].isin(categorias)
    filtro &= dados["vendedor"].isin(vendedores)
    return dados.loc[filtro].copy()


def main():
    st.markdown(
        """
        <style>
        .stApp { background: #F5F8FA; color: #12304A; }
        .block-container { padding-top: 1.5rem; }
        [data-testid="stMetric"] {
            background: #FFFFFF; border: 1px solid #E2EAF0;
            padding: 1rem; border-radius: 12px;
        }
        h1, h2, h3 { color: #12304A; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.title("DataVision")
    st.caption("Inteligência comercial · Nexus Commerce")
    st.markdown("Acompanhe faturamento, custos, lucro e desempenho das vendas.")

    st.sidebar.header("Dados e filtros")
    arquivo_enviado = st.sidebar.file_uploader(
        "Importar vendas",
        type=("csv", "xlsx"),
        help="O arquivo precisa conter as colunas de vendas do DataVision.",
    )
    if arquivo_enviado is None:
        arquivo = ARQUIVO_PADRAO if ARQUIVO_PADRAO.is_file() else ARQUIVO_TESTE
        nome = arquivo.name
        conteudo = arquivo.read_bytes()
        st.sidebar.caption(f"Usando arquivo de exemplo: {nome}")
    else:
        nome = arquivo_enviado.name
        conteudo = arquivo_enviado.getvalue()

    try:
        dados, pendencias, total_original = carregar_e_limpar(nome, conteudo)
    except Exception as erro:
        st.error(f"Não foi possível carregar os dados: {erro}")
        st.stop()

    if dados.empty:
        st.warning("Nenhum registro válido para análise. Consulte as pendências abaixo.")
        st.dataframe(pendencias, width="stretch", hide_index=True)
        if not pendencias.empty:
            st.download_button(
                "Baixar pendências CSV",
                gerar_csv_download(pendencias),
                file_name="inconsistencias_vendas.csv",
                mime="text/csv",
            )
        st.stop()

    data_minima = dados["data"].min().date()
    data_maxima = dados["data"].max().date()
    periodo = st.sidebar.date_input(
        "Período",
        value=(data_minima, data_maxima),
        min_value=data_minima,
        max_value=data_maxima,
    )
    produtos_disponiveis = sorted(dados["produto"].dropna().unique().tolist())
    categorias_disponiveis = sorted(dados["categoria"].dropna().unique().tolist())
    vendedores_disponiveis = sorted(dados["vendedor"].dropna().unique().tolist())
    produtos = st.sidebar.multiselect(
        "Produtos", produtos_disponiveis, default=produtos_disponiveis
    )
    categorias = st.sidebar.multiselect(
        "Categorias", categorias_disponiveis, default=categorias_disponiveis
    )
    vendedores = st.sidebar.multiselect(
        "Vendedores", vendedores_disponiveis, default=vendedores_disponiveis
    )

    filtrados = aplicar_filtros(dados, periodo, produtos, categorias, vendedores)
    if filtrados.empty:
        st.info("Nenhuma venda corresponde aos filtros selecionados.")
        st.stop()

    analise = analisar_dados_cacheados(filtrados)
    indicadores = analise["indicadores"]
    st.caption(
        f"{len(filtrados)} vendas exibidas de {total_original} registros recebidos · "
        f"{len(pendencias)} registro(s) separado(s) para investigação"
    )
    kpis = st.columns(4)
    kpis[0].metric("Faturamento", formatar_moeda_br(indicadores["faturamento_total"]))
    kpis[1].metric("Custos", formatar_moeda_br(indicadores["custo_total"]))
    kpis[2].metric("Lucro bruto", formatar_moeda_br(indicadores["lucro_bruto"]))
    margem = indicadores["margem_lucro_pct"]
    margem_formatada = formatar_percentual_br(margem)
    kpis[3].metric("Margem", margem_formatada)
    kpis_volume = st.columns(3)
    kpis_volume[0].metric("Ticket médio", formatar_moeda_br(indicadores["ticket_medio"]))
    kpis_volume[1].metric("Vendas", formatar_inteiro_br(indicadores["quantidade_vendas"]))
    kpis_volume[2].metric("Unidades", formatar_inteiro_br(indicadores["unidades_vendidas"]))
    destaques = st.columns(3)
    destaques[0].metric("Produto mais vendido", indicadores["produto_mais_vendido"])
    destaques[1].metric("Categoria mais rentável", indicadores["categoria_mais_rentavel"])
    destaques[2].metric("Melhor vendedor", indicadores["melhor_vendedor"])

    if not pendencias.empty:
        with st.expander(f"Registros para investigação ({len(pendencias)})"):
            st.dataframe(pendencias, width="stretch", hide_index=True)

    mensal = analise["mensal"].set_index("mes")
    categoria = analise["categorias"].set_index("categoria")
    produto = analise["produtos"].head(10).sort_values(
        "unidades_vendidas"
    ).set_index("produto")
    vendedor = analise["vendedores"].set_index("vendedor")
    diario = analise["vendas"]
    diario = diario.groupby(diario["data"].dt.date)["faturamento"].sum().to_frame()
    diario.index.name = "data"

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        st.subheader("Faturamento mensal")
        st.line_chart(mensal[["faturamento"]], height=300)
    with coluna_direita:
        st.subheader("Faturamento e custos")
        st.bar_chart(mensal[["faturamento", "custo_total"]], height=300)

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        st.subheader("Lucro por categoria")
        st.bar_chart(categoria[["lucro_bruto"]], height=300)
    with coluna_direita:
        st.subheader("Produtos mais vendidos")
        st.bar_chart(produto[["unidades_vendidas"]], height=300)

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        st.subheader("Faturamento por vendedor")
        st.bar_chart(vendedor[["faturamento"]], height=300)
    with coluna_direita:
        st.subheader("Evolução diária")
        st.line_chart(diario, height=300)

    st.subheader("Vendas filtradas")
    st.dataframe(filtrados, width="stretch", hide_index=True)

    csv_vendas = gerar_csv_download(filtrados)
    excel = gerar_excel_cache(filtrados)
    botoes = st.columns(3)
    botoes[0].download_button(
        "Baixar vendas CSV", csv_vendas, "vendas_filtradas.csv", mime="text/csv"
    )
    botoes[1].download_button(
        "Baixar relatório Excel", excel, "relatorio_vendas.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    if not pendencias.empty:
        botoes[2].download_button(
            "Baixar pendências CSV",
            gerar_csv_download(pendencias),
            "inconsistencias_vendas.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()

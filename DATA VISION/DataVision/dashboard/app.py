# -*- coding: utf-8 -*-
"""Dashboard interativo do DataVision para a Nexus Commerce."""
from pathlib import Path
import hashlib
import sys

import streamlit as st
import pandas as pd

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
from src.data_loader import carregar_upload, normalizar_nome_arquivo_upload  # noqa: E402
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
from dashboard.shared import (  # noqa: E402
    base_widget_key,
    exibir_grafico,
    remover_colunas_indisponiveis,
)


ARQUIVO_PADRAO = PROJETO / "data" / "raw" / "vendas.csv"


def configurar_estilo():
    """Aplica a identidade visual compartilhada pelas páginas do dashboard."""
    st.markdown(
        """
        <style>
        .stApp { background: #F5F8FA; color: #12304A; }
        .block-container { padding-top: 1.5rem; }
        section[data-testid="stSidebar"] {
            background: #FFFFFF;
            border-right: 1px solid #E2EAF0;
        }
        [data-testid="stMetric"] {
            background: #FFFFFF; border: 1px solid #E2EAF0;
            padding: 1rem; border-radius: 12px;
        }
        [data-testid="stMetricValue"] { color: #12304A; font-weight: 700; }
        button[kind="primary"] {
            background: #1769E0;
            border-color: #1769E0;
        }
        h1, h2, h3 { color: #12304A; }
        @media (max-width: 720px) {
            .block-container { padding: 1rem 0.75rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False, max_entries=4)
def carregar_e_limpar(nome_arquivo, conteudo):
    """Lê CSV/Excel, valida o esquema e devolve dados válidos e pendências."""
    original = carregar_upload(nome_arquivo, conteudo)
    padronizados = padronizar_dados(original)
    validos, pendencias = separar_para_investigacao(padronizados)
    return validos, pendencias, len(original)


@st.cache_data(show_spinner=False, max_entries=4)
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


def gerar_csv_download(dados, custo_disponivel=True, quantidade_disponivel=True):
    """Cria CSV UTF-8 protegido contra texto interpretado como fórmula."""
    disponiveis = remover_colunas_indisponiveis(
        dados, custo_disponivel, quantidade_disponivel
    )
    dados_exportados = proteger_dados_para_planilha(disponiveis)
    return dados_exportados.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner="Preparando relatório Excel...", max_entries=4)
def gerar_excel_cache(dados, custo_disponivel=True, quantidade_disponivel=True):
    return gerar_excel_em_memoria(dados, custo_disponivel, quantidade_disponivel)


def aplicar_filtros(dados, periodo, produtos, categorias, vendedores):
    inicio, fim = obter_periodo(periodo, dados["data"].min().date(), dados["data"].max().date())
    datas = dados["data"].dt.date
    filtro = datas.between(inicio, fim)
    filtro &= dados["produto"].isin(produtos)
    filtro &= dados["categoria"].isin(categorias)
    filtro &= dados["vendedor"].isin(vendedores)
    return dados.loc[filtro].copy()


def main():
    st.title("DataVision")
    st.caption("Business Intelligence & Analytics · Nexus Commerce")
    st.markdown("Acompanhe faturamento, custos, lucro e desempenho das vendas.")

    st.sidebar.header("Dados e filtros")
    arquivo_enviado = st.sidebar.file_uploader(
        "Importar vendas",
        type=("csv", "xlsx"),
        max_upload_size=50,
        help="O arquivo precisa conter as colunas de vendas do DataVision.",
    )
    base_importada = arquivo_enviado is None and "dv_dados_validos" in st.session_state
    if base_importada:
        dados = st.session_state["dv_dados_validos"]
        pendencias = st.session_state.get("dv_pendencias", pd.DataFrame())
        total_original = st.session_state.get("dv_total_original", len(dados))
        nome = st.session_state.get("dv_nome_base", "Base importada")
        st.sidebar.caption(f"Usando base ativa: {nome}")
    elif arquivo_enviado is None:
        arquivo = ARQUIVO_PADRAO if ARQUIVO_PADRAO.is_file() else ARQUIVO_TESTE
        nome = arquivo.name
        conteudo = arquivo.read_bytes()
        st.sidebar.caption(f"Usando arquivo de exemplo: {nome}")
    else:
        nome = arquivo_enviado.name
        conteudo = arquivo_enviado.getvalue()

    if not base_importada:
        try:
            nome = normalizar_nome_arquivo_upload(nome)
            dados, pendencias, total_original = carregar_e_limpar(nome, conteudo)
            st.session_state["dv_dados_validos"] = dados
            st.session_state["dv_pendencias"] = pendencias
            st.session_state["dv_total_original"] = total_original
            st.session_state["dv_custo_disponivel"] = True
            st.session_state["dv_quantidade_disponivel"] = True
            st.session_state["dv_nome_base"] = nome
            st.session_state["dv_dataset_id"] = hashlib.sha256(conteudo).hexdigest()[:16]
        except ValueError as erro:
            st.error(f"Não foi possível carregar os dados: {erro}")
            st.stop()
        except Exception:
            st.error(
                "Não foi possível carregar esse arquivo. Confira o formato, o conteúdo "
                "e os limites de importação."
            )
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
        key=base_widget_key("overview_periodo"),
    )
    produtos_disponiveis = sorted(dados["produto"].dropna().unique().tolist())
    categorias_disponiveis = sorted(dados["categoria"].dropna().unique().tolist())
    vendedores_disponiveis = sorted(dados["vendedor"].dropna().unique().tolist())
    produtos = st.sidebar.multiselect(
        "Produtos", produtos_disponiveis, default=produtos_disponiveis,
        key=base_widget_key("overview_produtos"),
    )
    categorias = st.sidebar.multiselect(
        "Categorias", categorias_disponiveis, default=categorias_disponiveis,
        key=base_widget_key("overview_categorias"),
    )
    vendedores = st.sidebar.multiselect(
        "Vendedores", vendedores_disponiveis, default=vendedores_disponiveis,
        key=base_widget_key("overview_vendedores"),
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
    kpis[0].metric(
        "Faturamento",
        formatar_moeda_br(indicadores["faturamento_total"]),
        help="Soma do valor gerado pelas vendas que atendem aos filtros selecionados.",
    )
    custo_disponivel = st.session_state.get("dv_custo_disponivel", True)
    quantidade_disponivel = st.session_state.get("dv_quantidade_disponivel", True)
    if custo_disponivel:
        kpis[1].metric(
            "Custos",
            formatar_moeda_br(indicadores["custo_total"]),
            help="Quantidade vendida multiplicada pelo custo unitário.",
        )
        kpis[2].metric(
            "Lucro bruto",
            formatar_moeda_br(indicadores["lucro_bruto"]),
            help="Faturamento menos custos dos produtos vendidos.",
        )
        margem = indicadores["margem_lucro_pct"]
        kpis[3].metric(
            "Margem",
            formatar_percentual_br(margem),
            help="Lucro bruto dividido pelo faturamento, em percentual.",
        )
    else:
        kpis[1].metric("Custos", "Indisponível", help="A base não possui uma coluna de custo.")
        kpis[2].metric("Lucro bruto", "Indisponível", help="O lucro depende dos custos.")
        kpis[3].metric("Margem", "Indisponível", help="A margem depende dos custos.")
    kpis_volume = st.columns(3)
    kpis_volume[0].metric(
        "Ticket médio",
        formatar_moeda_br(indicadores["ticket_medio"]),
        help="Faturamento dividido pela quantidade de vendas únicas.",
    )
    kpis_volume[1].metric(
        "Vendas",
        formatar_inteiro_br(indicadores["quantidade_vendas"]),
        help="Quantidade de identificadores de venda únicos após os filtros.",
    )
    kpis_volume[2].metric(
        "Unidades" if quantidade_disponivel else "Unidades",
        formatar_inteiro_br(indicadores["unidades_vendidas"])
        if quantidade_disponivel else "Indisponível",
        help=None if quantidade_disponivel else "A base informa faturamento, mas não informa quantidades.",
    )
    destaques = st.columns(3)
    if quantidade_disponivel:
        destaques[0].metric("Produto mais vendido", indicadores["produto_mais_vendido"])
    else:
        maior_faturamento = analise["produtos"].sort_values(
            "faturamento", ascending=False
        ).iloc[0]["produto"]
        destaques[0].metric("Maior faturamento por produto", maior_faturamento)
    if custo_disponivel:
        destaques[1].metric("Categoria mais rentável", indicadores["categoria_mais_rentavel"])
    else:
        destaques[1].metric("Categoria mais rentável", "Indisponível")
    destaques[2].metric("Maior faturamento por vendedor", indicadores["melhor_vendedor"])

    if not pendencias.empty:
        with st.expander(f"Registros para investigação ({len(pendencias)})"):
            st.dataframe(pendencias, width="stretch", hide_index=True)

    mensal = analise["mensal"]
    categoria = analise["categorias"]
    coluna_ranking = "unidades_vendidas" if quantidade_disponivel else "faturamento"
    produto = analise["produtos"].sort_values(
        coluna_ranking, ascending=False
    ).head(10).sort_values(coluna_ranking)
    vendedor = analise["vendedores"]
    diario = analise["vendas"].groupby(
        analise["vendas"]["data"].dt.date, as_index=False
    )["faturamento"].sum()
    diario = diario.rename(columns={"data": "dia"})

    produto_top = indicadores["produto_mais_vendido"]
    categoria_top = analise["categorias"].sort_values(
        "faturamento", ascending=False
    ).iloc[0]
    receita_total = indicadores["faturamento_total"]
    participacao = (
        float(categoria_top["faturamento"]) / receita_total * 100
        if receita_total else None
    )
    st.subheader("Insights do DataVision")
    descricao_produto = "mais vendido" if quantidade_disponivel else "com maior faturamento"
    st.write(f"O produto {descricao_produto} no período filtrado foi **{produto_top}**.")
    if participacao is not None:
        st.write(
            f"A categoria **{categoria_top['categoria']}** representa "
            f"{participacao:.1f}% do faturamento filtrado."
        )
    if not custo_disponivel:
        st.info("Insights de lucro e margem indisponíveis: a base ativa não informa custos.")

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        exibir_grafico(mensal, "mes", "faturamento", "Faturamento mensal", "line")
    with coluna_direita:
        colunas_mensais = ["faturamento", "custo_total"] if custo_disponivel else ["faturamento"]
        titulo_mensal = "Faturamento e custos" if custo_disponivel else "Faturamento mensal"
        exibir_grafico(mensal, "mes", colunas_mensais, titulo_mensal)

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        coluna_categoria = "lucro_bruto" if custo_disponivel else "faturamento"
        exibir_grafico(
            categoria,
            "categoria",
            coluna_categoria,
            "Lucro por categoria" if custo_disponivel else "Faturamento por categoria",
        )
    with coluna_direita:
        exibir_grafico(
            produto,
            "produto",
            coluna_ranking,
            "Produtos mais vendidos" if quantidade_disponivel else "Faturamento por produto",
        )

    coluna_esquerda, coluna_direita = st.columns(2)
    with coluna_esquerda:
        exibir_grafico(vendedor, "vendedor", "faturamento", "Faturamento por vendedor")
    with coluna_direita:
        exibir_grafico(diario, "dia", "faturamento", "Evolução diária", "line")

    st.subheader("Vendas filtradas")
    st.dataframe(filtrados, width="stretch", hide_index=True)

    csv_vendas = gerar_csv_download(filtrados, custo_disponivel, quantidade_disponivel)
    excel = gerar_excel_cache(filtrados, custo_disponivel, quantidade_disponivel)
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


def executar_plataforma():
    """Configura a navegação multipágina do DataVision."""
    paginas = st.navigation(
        {
            "Análises": [
                st.Page(main, title="Visão geral", icon="📊", default=True),
                st.Page("pages/vendas.py", title="Análise de Vendas", icon="🧾"),
                st.Page("pages/produtos.py", title="Produtos e Categorias", icon="📦"),
                st.Page("pages/comercial.py", title="Desempenho Comercial", icon="👥"),
                st.Page("pages/temporal.py", title="Análise Temporal", icon="📈"),
            ],
            "Gestão": [
                st.Page("pages/dados.py", title="Central de Dados", icon="🗂️"),
                st.Page("pages/relatorios.py", title="Relatórios", icon="📄"),
            ],
            "Ajuda": [
                st.Page("pages/ajuda.py", title="Central de Ajuda", icon="❔"),
            ],
        }
    )
    configurar_estilo()
    paginas.run()


if __name__ == "__main__":
    executar_plataforma()

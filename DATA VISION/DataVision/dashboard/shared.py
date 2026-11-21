"""Funções reutilizadas pelas páginas analíticas do DataVision."""
from datetime import date
from pathlib import Path
import re
import sys

import pandas as pd
import streamlit as st


PROJETO = Path(__file__).resolve().parents[1]
if str(PROJETO) not in sys.path:
    sys.path.insert(0, str(PROJETO))

from src.data_cleaner import (  # noqa: E402
    ARQUIVO_TESTE,
    padronizar_dados,
    separar_para_investigacao,
)


def obter_contexto():
    """Retorna dados válidos, pendências e metadados da base ativa."""
    if "dv_dados_validos" in st.session_state:
        return (
            st.session_state["dv_dados_validos"],
            st.session_state.get("dv_pendencias", pd.DataFrame()),
            st.session_state.get("dv_total_original", 0),
            st.session_state.get("dv_custo_disponivel", True),
            st.session_state.get("dv_quantidade_disponivel", True),
            st.session_state.get("dv_nome_base", "Base de demonstração"),
        )

    arquivo = PROJETO / "data" / "raw" / "vendas.csv"
    if not arquivo.is_file():
        arquivo = ARQUIVO_TESTE
    bruto = pd.read_csv(arquivo, encoding="utf-8-sig")
    padronizados = padronizar_dados(bruto)
    validos, pendencias = separar_para_investigacao(padronizados)
    return validos, pendencias, len(bruto), True, True, arquivo.name


def filtrar_base(dados, chave=""):
    """Renderiza filtros comuns e devolve apenas os registros selecionados."""
    if dados.empty:
        return dados.copy()

    prefixo = base_widget_key(chave)
    st.sidebar.subheader("Filtros")
    inicio = dados["data"].min().date()
    fim = dados["data"].max().date()
    periodo = st.sidebar.date_input(
        "Período",
        value=(inicio, fim),
        min_value=inicio,
        max_value=fim,
        key=f"{prefixo}periodo",
    )
    if not isinstance(periodo, (tuple, list)):
        periodo = (periodo, periodo)
    elif len(periodo) == 1:
        periodo = (periodo[0], periodo[0])

    selecoes = {}
    for coluna, rotulo in (
        ("produto", "Produtos"),
        ("categoria", "Categorias"),
        ("vendedor", "Vendedores"),
    ):
        opcoes = sorted(dados[coluna].dropna().astype(str).unique().tolist())
        selecoes[coluna] = st.sidebar.multiselect(
            rotulo,
            opcoes,
            default=opcoes,
            key=f"{prefixo}{coluna}",
        )

    datas = pd.to_datetime(dados["data"], errors="coerce").dt.date
    mascara = datas.between(periodo[0], periodo[1])
    for coluna, selecionados in selecoes.items():
        mascara &= dados[coluna].isin(selecionados)
    return dados.loc[mascara].copy()


def exibir_estado_vazio(mensagem="Não há vendas válidas para analisar."):
    st.info(f"{mensagem} Importe uma base válida na Central de Dados.")


def cabecalho_pagina(titulo, descricao):
    st.title(titulo)
    st.caption(descricao)


def mostrar_tabela_com_download(dados, nome_arquivo, rotulo="Baixar CSV"):
    from src.export_safety import proteger_dados_para_planilha

    st.dataframe(dados, hide_index=True, width="stretch")
    conteudo = proteger_dados_para_planilha(dados).to_csv(index=False).encode("utf-8-sig")
    st.download_button(rotulo, conteudo, nome_arquivo, mime="text/csv")


def remover_colunas_indisponiveis(dados, custo_disponivel=True, quantidade_disponivel=True):
    """Evita exportar valores derivados de campos ausentes na base importada."""
    colunas = []
    if not custo_disponivel:
        colunas.extend(["custo_unitario", "custo_total", "lucro_bruto", "margem_lucro_pct"])
    if not quantidade_disponivel:
        colunas.extend(["quantidade", "preco_unitario", "unidades_vendidas"])
    return dados.drop(columns=[coluna for coluna in colunas if coluna in dados.columns])


def exibir_grafico(dados, x, y, titulo, tipo="bar"):
    """Usa Plotly quando instalado e mantém gráfico nativo como fallback."""
    if dados.empty:
        st.subheader(titulo)
        st.info("Não há dados suficientes para desenhar este gráfico.")
        return
    try:
        import plotly.express as px
    except ImportError:
        st.subheader(titulo)
        tabela = dados.set_index(x)[y]
        if tipo == "line":
            st.line_chart(tabela, width="stretch")
        else:
            st.bar_chart(tabela, width="stretch")
        return

    if tipo == "line":
        figura = px.line(dados, x=x, y=y, markers=True, title=titulo)
    elif tipo == "pie":
        figura = px.pie(dados, names=x, values=y, hole=0.45, title=titulo)
    else:
        figura = px.bar(dados, x=x, y=y, title=titulo, barmode="group")
    figura.update_layout(
        template="plotly_white",
        margin={"l": 16, "r": 16, "t": 48, "b": 16},
        font={"color": "#12304A"},
    )
    st.plotly_chart(figura, width="stretch", theme=None)


def periodo_para_intervalo(periodo):
    """Normaliza seleção de data para início e fim do intervalo."""
    if isinstance(periodo, date):
        return periodo, periodo
    if len(periodo) == 1:
        return periodo[0], periodo[0]
    return periodo[0], periodo[1]


def base_widget_key(sufixo=""):
    """Cria chaves de widgets específicas da base ativa para evitar filtros obsoletos."""
    identificador = st.session_state.get(
        "dv_dataset_id", st.session_state.get("dv_nome_base", "demonstracao")
    )
    identificador = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(identificador))[:48]
    parte_sufixo = f"_{sufixo}" if sufixo else ""
    return f"dv_{identificador}{parte_sufixo}_"

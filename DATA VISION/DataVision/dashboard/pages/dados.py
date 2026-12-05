"""Importação, mapeamento, diagnóstico e processamento de bases externas."""
import pandas as pd
import streamlit as st

from dashboard.shared import cabecalho_pagina, obter_contexto
from src.data_cleaner import padronizar_dados, separar_para_investigacao
from src.data_loader import carregar_upload_bruto, normalizar_nome_arquivo_upload
from src.export_safety import proteger_dados_para_planilha
from src.database import (
    consultar_base,
    consultar_arquivo_original,
    consultar_bases,
    consultar_pendencias_base,
    salvar_base,
)
from src.data_mapping import (
    ALIAS_COLUNAS,
    CAMPOS_EXIBICAO,
    IGNORAR_COLUNA,
    mapear_para_vendas,
    sugerir_mapeamento,
)


cabecalho_pagina("Central de Dados", "Importe, confira e prepare uma base sem alterar o arquivo original.")

bases_salvas = consultar_bases()
if not bases_salvas.empty:
    with st.expander(f"Bases salvas no DataVision ({len(bases_salvas)})"):
        opcoes_base = bases_salvas["dataset_id"].tolist()
        base_selecionada = st.selectbox(
            "Escolha uma base salva",
            opcoes_base,
            format_func=lambda dataset_id: (
                f"{bases_salvas.loc[bases_salvas['dataset_id'].eq(dataset_id), 'nome'].iloc[0]} · "
                f"{int(bases_salvas.loc[bases_salvas['dataset_id'].eq(dataset_id), 'registros_validos'].iloc[0])} registros"
            ),
            key="base_salva_selecionada",
        )
        if st.button("Abrir base salva"):
            registros = consultar_base(base_selecionada)
            registros["data"] = pd.to_datetime(registros["data"], errors="coerce")
            pendencias_salvas = consultar_pendencias_base(base_selecionada)
            metadados = bases_salvas.loc[
                bases_salvas["dataset_id"].eq(base_selecionada)
            ].iloc[0]
            st.session_state["dv_dados_validos"] = registros
            st.session_state["dv_pendencias"] = pendencias_salvas
            st.session_state["dv_total_original"] = int(metadados["registros_recebidos"])
            st.session_state["dv_custo_disponivel"] = bool(metadados["custo_disponivel"])
            st.session_state["dv_quantidade_disponivel"] = bool(metadados["quantidade_disponivel"])
            st.session_state["dv_duplicatas_removidas"] = int(metadados["duplicatas_removidas"])
            st.session_state["dv_nome_base"] = metadados["nome"]
            st.session_state["dv_dataset_id"] = base_selecionada
            st.session_state["dv_arquivo_original"] = consultar_arquivo_original(base_selecionada)
            st.success(f"Base '{metadados['nome']}' carregada para análise.")

arquivo = st.file_uploader(
    "Escolha um arquivo CSV ou Excel",
    type=["csv", "xlsx"],
    key="data_hub_upload",
    max_upload_size=50,
)
if arquivo is not None:
    conteudo_original = arquivo.getvalue()
    try:
        nome_arquivo = normalizar_nome_arquivo_upload(arquivo.name)
        bruto = carregar_upload_bruto(nome_arquivo, conteudo_original)
    except ValueError as erro:
        st.error(f"Não foi possível ler o arquivo: {erro}")
        st.stop()
    except Exception:
        st.error(
            "Não foi possível ler esse arquivo. Confira o formato, o conteúdo "
            "e os limites de importação."
        )
        st.stop()

    st.success(f"Arquivo lido: {len(bruto)} registros e {len(bruto.columns)} colunas.")
    duplicatas_removidas = int(bruto.duplicated().sum())
    if duplicatas_removidas:
        st.info(f"A prévia encontrou {duplicatas_removidas} linha(s) completamente duplicada(s); elas serão removidas no processamento.")
    with st.expander("Prévia dos dados originais", expanded=True):
        st.dataframe(bruto.head(20), hide_index=True, width="stretch")
    st.write("Associe as colunas do arquivo aos campos usados nas análises.")
    opcoes = [IGNORAR_COLUNA, *bruto.columns.astype(str).tolist()]
    mapeamento = {}
    colunas = st.columns(2)
    sugestoes = sugerir_mapeamento(bruto.columns)
    for indice, campo in enumerate(ALIAS_COLUNAS):
        sugestao = sugestoes[campo]
        with colunas[indice % 2]:
            mapeamento[campo] = st.selectbox(
                CAMPOS_EXIBICAO[campo],
                opcoes,
                index=opcoes.index(sugestao),
                key=f"mapa_{campo}",
            )

    receita_disponivel = mapeamento["faturamento"] != IGNORAR_COLUNA
    quantidade_preco_disponiveis = (
        mapeamento["quantidade"] != IGNORAR_COLUNA
        and mapeamento["preco_unitario"] != IGNORAR_COLUNA
    )
    pode_processar = (
        mapeamento["data"] != IGNORAR_COLUNA
        and (receita_disponivel or quantidade_preco_disponiveis)
    )
    if not pode_processar:
        st.info("Para analisar a base, selecione uma data e o faturamento total ou quantidade mais preço unitário.")

    if st.button("Processar base", type="primary", disabled=not pode_processar):
        try:
            linhas, custo_disponivel, quantidade_dados_disponivel = mapear_para_vendas(
                bruto, mapeamento
            )
        except ValueError as erro:
            st.error(str(erro))
            st.stop()
        if quantidade_preco_disponiveis and receita_disponivel:
            st.warning("Quantidade e preço unitário serão usados para calcular faturamento; a coluna de total não será usada.")

        padronizados = padronizar_dados(linhas)
        validos, pendencias = separar_para_investigacao(padronizados)
        try:
            dataset_id = salvar_base(
                validos,
                nome_arquivo,
                registros_recebidos=len(bruto),
                custo_disponivel=custo_disponivel,
                quantidade_disponivel=quantidade_dados_disponivel,
                duplicatas_removidas=duplicatas_removidas,
                pendencias=pendencias,
                arquivo_original=conteudo_original,
            )
        except Exception:
            st.error("Os dados foram tratados, mas não puderam ser salvos no banco local.")
        else:
            st.session_state["dv_dados_validos"] = validos
            st.session_state["dv_pendencias"] = pendencias
            st.session_state["dv_total_original"] = len(bruto)
            st.session_state["dv_custo_disponivel"] = custo_disponivel
            st.session_state["dv_quantidade_disponivel"] = quantidade_dados_disponivel
            st.session_state["dv_duplicatas_removidas"] = duplicatas_removidas
            st.session_state["dv_nome_base"] = nome_arquivo
            st.session_state["dv_dataset_id"] = dataset_id
            st.session_state["dv_base_bruta"] = bruto
            st.session_state["dv_arquivo_original"] = conteudo_original
            st.success(
                f"Processamento concluído: {len(validos)} registro(s) válido(s), "
                f"{len(pendencias)} para investigação. Base salva no SQLite."
            )

if "dv_dados_validos" in st.session_state:
    dados, pendencias, total, custo_disponivel, quantidade_disponivel, nome_base = obter_contexto()
    st.divider()
    st.subheader("Qualidade da base ativa")
    st.caption(f"{nome_base} · {total} registro(s) recebidos")
    kpis = st.columns(4)
    kpis[0].metric("Registros válidos", len(dados))
    kpis[1].metric("Para investigação", len(pendencias))
    kpis[2].metric("Coluna de custos", "Disponível" if custo_disponivel else "Ausente")
    kpis[3].metric(
        "Duplicatas completas removidas",
        st.session_state.get("dv_duplicatas_removidas", 0),
    )
    st.caption(
        "Quantidades: " + ("disponíveis" if quantidade_disponivel else "não informadas")
    )
    st.dataframe(dados.head(20), hide_index=True, width="stretch")
    if not pendencias.empty:
        with st.expander(f"Pendências para investigação ({len(pendencias)})"):
            if "motivo_investigacao" in pendencias:
                motivos = (
                    pendencias["motivo_investigacao"]
                    .dropna()
                    .astype(str)
                    .str.split("; ")
                    .explode()
                    .value_counts()
                    .rename_axis("Motivo")
                    .rename("Registros")
                    .reset_index()
                )
                st.caption("Ocorrências por motivo. Um registro pode ter mais de um motivo.")
                st.dataframe(motivos, hide_index=True, width="stretch")
            st.dataframe(pendencias, hide_index=True, width="stretch")
            csv_pendencias = proteger_dados_para_planilha(pendencias).to_csv(index=False).encode("utf-8-sig")
            st.download_button("Baixar pendências CSV", csv_pendencias, "pendencias.csv", "text/csv")
    csv_limpo = proteger_dados_para_planilha(dados).to_csv(index=False).encode("utf-8-sig")
    st.download_button("Baixar base tratada em CSV", csv_limpo, "base_tratada.csv", "text/csv")
    conteudo_original = st.session_state.get("dv_arquivo_original")
    if conteudo_original:
        st.download_button(
            "Baixar arquivo original",
            conteudo_original,
            file_name=nome_base,
            help="Cópia original armazenada sem alterações durante a importação.",
        )

st.divider()
st.subheader("Base atualmente usada")
_, _, _, _, _, nome = obter_contexto()
st.write(f"Base ativa: **{nome}**. O arquivo original permanece inalterado.")

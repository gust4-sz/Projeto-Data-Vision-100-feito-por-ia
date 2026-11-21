import pandas as pd
import pytest

from src.data_cleaner import padronizar_dados, separar_para_investigacao


def test_remove_somente_duplicatas_completas_e_padroniza(vendas_validas):
    entrada = pd.concat([vendas_validas, vendas_validas.iloc[[0]]], ignore_index=True)
    resultado = padronizar_dados(entrada)

    assert len(entrada) == 3
    assert len(resultado) == 2
    assert resultado.loc[0, "produto"] == "Notebook"
    assert resultado.loc[0, "data"] == pd.Timestamp("2026-01-10")


def test_padroniza_textos_com_espacos_nas_dimensoes(vendas_validas):
    vendas_validas.loc[0, "produto"] = "  notebook  "
    vendas_validas.loc[0, "categoria"] = "  eletronicos "
    vendas_validas.loc[0, "vendedor"] = " ana "

    resultado = padronizar_dados(vendas_validas)

    assert resultado.loc[0, "produto"] == "Notebook"
    assert resultado.loc[0, "categoria"] == "Eletronicos"
    assert resultado.loc[0, "vendedor"] == "Ana"


def test_vendedor_ausente_recebe_marcador_sem_descartar_venda(vendas_validas):
    vendas_validas.loc[0, "vendedor"] = None

    padronizados = padronizar_dados(vendas_validas)
    validos, pendencias = separar_para_investigacao(padronizados)

    assert validos.loc[0, "vendedor"] == "Não Informado"
    assert pendencias.empty


def test_isola_registro_invalido_com_motivos(vendas_validas):
    entrada = vendas_validas.copy()
    entrada.loc[1, "produto"] = None
    entrada.loc[1, "quantidade"] = -3
    padronizados = padronizar_dados(entrada)
    validos, pendencias = separar_para_investigacao(padronizados)

    assert len(validos) == 1
    assert len(pendencias) == 1
    motivo = pendencias.iloc[0]["motivo_investigacao"]
    assert "produto ausente" in motivo
    assert "quantidade deve ser positiva" in motivo


def test_ids_repetidos_diferentes_sao_preservados_para_investigacao(vendas_validas):
    entrada = vendas_validas.copy()
    entrada.loc[1, "id_venda"] = "V100"
    entrada.loc[1, "produto"] = "Mouse"
    padronizados = padronizar_dados(entrada)
    validos, pendencias = separar_para_investigacao(padronizados)

    assert validos.empty
    assert len(pendencias) == 2
    assert pendencias["motivo_investigacao"].str.contains(
        "identificador de venda repetido"
    ).all()


def test_nao_modifica_dataframe_de_entrada(vendas_validas):
    original = vendas_validas.copy(deep=True)
    padronizar_dados(vendas_validas)
    pd.testing.assert_frame_equal(vendas_validas, original)


def test_esquema_incompleto_gera_erro():
    with pytest.raises(ValueError, match="Colunas obrigatórias ausentes"):
        padronizar_dados(pd.DataFrame({"id_venda": ["V1"]}))

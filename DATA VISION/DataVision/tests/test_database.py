import sqlite3

import pandas as pd
import pytest

from src.database import (
    conectar,
    consultar_base,
    consultar_arquivo_original,
    consultar_bases,
    consultar_importacoes,
    consultar_pendencias_base,
    consultar_vendas,
    inicializar_banco,
    salvar_base,
    salvar_vendas,
)


def test_importacao_idempotente_e_filtros(vendas_validas, tmp_path):
    banco = tmp_path / "teste.db"
    assert salvar_vendas(vendas_validas, "lote.csv", banco) == 2
    assert salvar_vendas(vendas_validas, "lote.csv", banco) == 2

    todas = consultar_vendas(caminho=banco)
    ana = consultar_vendas(vendedor="Ana", caminho=banco)
    venda_filtrada = consultar_vendas(
        data_inicio="2026-02-01",
        data_fim="2026-02-28",
        produto="Mouse",
        categoria="Periféricos",
        vendedor="Bruno",
        caminho=banco,
    )
    lotes = consultar_importacoes(caminho=banco)

    assert len(todas) == 2
    assert todas["id_venda"].nunique() == 2
    assert len(ana) == 1
    assert venda_filtrada["id_venda"].tolist() == ["V101"]
    assert len(lotes) == 2


def test_rejeita_ids_duplicados_no_mesmo_lote(vendas_validas, tmp_path):
    entrada = pd.concat([vendas_validas, vendas_validas.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="IDs repetidos"):
        salvar_vendas(entrada, caminho=tmp_path / "duplicado.db")


def test_falha_no_lote_faz_rollback_de_vendas_e_historico(vendas_validas, tmp_path):
    banco = tmp_path / "rollback.db"
    inicializar_banco(banco)
    with conectar(banco) as conexao:
        conexao.execute(
            """
            CREATE TRIGGER rejeitar_v101
            BEFORE INSERT ON vendas
            WHEN NEW.id_venda = 'V101'
            BEGIN
                SELECT RAISE(ABORT, 'falha simulada');
            END;
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="falha simulada"):
        salvar_vendas(vendas_validas, origem="lote com falha", caminho=banco)

    assert consultar_vendas(caminho=banco).empty
    assert consultar_importacoes(caminho=banco).empty


def test_bases_isolam_ids_repetidos_e_preservam_pendencias(vendas_validas, tmp_path):
    banco = tmp_path / "bases.db"
    pendencias = pd.DataFrame(
        [{"id_venda": "V102", "motivo_investigacao": "quantidade negativa"}]
    )
    primeira = salvar_base(
        vendas_validas,
        "primeira.csv",
        registros_recebidos=3,
        pendencias=pendencias,
        arquivo_original=b"conteudo-original",
        caminho=banco,
    )
    vendas_segunda = vendas_validas.copy()
    vendas_segunda.loc[0, "produto"] = "Produto diferente"
    segunda = salvar_base(vendas_segunda, "segunda.csv", caminho=banco)

    assert primeira != segunda
    assert consultar_base(primeira, banco)["produto"].iloc[0] == "Notebook"
    assert consultar_base(segunda, banco)["produto"].iloc[0] == "Produto diferente"
    assert consultar_pendencias_base(primeira, banco).loc[0, "motivo_investigacao"] == "quantidade negativa"
    assert consultar_arquivo_original(primeira, banco) == b"conteudo-original"
    assert len(consultar_bases(banco)) == 2

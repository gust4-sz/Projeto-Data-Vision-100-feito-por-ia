import pandas as pd
import pytest

from src.data_mapping import mapear_para_vendas, sugerir_mapeamento


def test_mapeia_colunas_customizadas_com_faturamento_total():
    bruto = pd.DataFrame(
        {"Date": ["2026-01-01"], "Item": ["Notebook"], "Revenue": ["R$ 1.234,50"]}
    )
    mapeamento = sugerir_mapeamento(bruto.columns)

    vendas, custo_disponivel, quantidade_disponivel = mapear_para_vendas(bruto, mapeamento)

    assert vendas.loc[0, "id_venda"] == "IMP-0000001"
    assert vendas.loc[0, "preco_unitario"] == 1234.5
    assert vendas.loc[0, "quantidade"] == 1
    assert not custo_disponivel
    assert not quantidade_disponivel


def test_mapeia_total_e_quantidade_para_preco_unitario():
    bruto = pd.DataFrame(
        {"data": ["01/02/2026"], "quantity": [2], "total": ["1.234,50"]}
    )
    mapeamento = sugerir_mapeamento(bruto.columns)

    vendas, _, quantidade_disponivel = mapear_para_vendas(bruto, mapeamento)

    assert vendas.loc[0, "data"] == pd.Timestamp("2026-02-01")
    assert vendas.loc[0, "preco_unitario"] == 617.25
    assert quantidade_disponivel


def test_mapeamento_requer_data_e_faturamento_calculavel():
    bruto = pd.DataFrame({"Item": ["Notebook"], "Price": [10]})
    mapeamento = sugerir_mapeamento(bruto.columns)

    with pytest.raises(ValueError, match="data da venda"):
        mapear_para_vendas(bruto, mapeamento)


def test_preserva_datas_iso_e_brasileiras_na_mesma_coluna():
    bruto = pd.DataFrame({"Date": ["2026-01-05", "01/02/2026", "inválida"], "Total": [5, 10, 15]})
    vendas, _, _ = mapear_para_vendas(bruto, sugerir_mapeamento(bruto.columns))

    assert vendas.loc[0, "data"] == pd.Timestamp("2026-01-05")
    assert vendas.loc[1, "data"] == pd.Timestamp("2026-02-01")
    assert pd.isna(vendas.loc[2, "data"])

import pytest

from src.sales_analysis import (
    analisar_vendas,
    calcular_indicadores,
    desempenho_mensal,
    preparar_vendas,
)


def test_calcula_indicadores_financeiros_e_comerciais(vendas_validas):
    indicadores = calcular_indicadores(vendas_validas)

    assert indicadores["faturamento_total"] == pytest.approx(260.0)
    assert indicadores["custo_total"] == pytest.approx(150.0)
    assert indicadores["lucro_bruto"] == pytest.approx(110.0)
    assert indicadores["margem_lucro_pct"] == pytest.approx(110 / 260 * 100)
    assert indicadores["ticket_medio"] == pytest.approx(130.0)
    assert indicadores["quantidade_vendas"] == 2
    assert indicadores["unidades_vendidas"] == 5
    assert indicadores["produto_mais_vendido"] == "Mouse"
    assert indicadores["categoria_mais_rentavel"] == "Eletrônicos"
    assert indicadores["melhor_vendedor"] == "Ana"


def test_desempenho_mensal_agrega_mes(vendas_validas):
    mensal = desempenho_mensal(vendas_validas)

    assert mensal["mes"].tolist() == ["2026-01", "2026-02"]
    assert mensal["faturamento"].tolist() == [200.0, 60.0]


def test_analisar_vendas_nao_adiciona_coluna_no_dataframe_original(vendas_validas):
    original = vendas_validas.copy(deep=True)
    analisar_vendas(vendas_validas)
    assert list(vendas_validas.columns) == list(original.columns)
    assert vendas_validas.equals(original)


@pytest.mark.parametrize("quantidade", [-1, 1.5, float("inf")])
def test_rejeita_quantidade_invalida(vendas_validas, quantidade):
    vendas_validas["quantidade"] = vendas_validas["quantidade"].astype(float)
    vendas_validas.loc[0, "quantidade"] = quantidade
    with pytest.raises(ValueError, match=r"linha\(s\) inválida\(s\)"):
        preparar_vendas(vendas_validas)


def test_rejeita_dataframe_vazio(vendas_validas):
    with pytest.raises(ValueError, match="Não há vendas"):
        calcular_indicadores(vendas_validas.iloc[0:0])


def test_rejeita_overflow_no_calculo_financeiro(vendas_validas):
    vendas_validas.loc[0, "quantidade"] = 2
    vendas_validas.loc[0, "preco_unitario"] = 1e308

    with pytest.raises(ValueError, match="cálculo financeiro excede"):
        preparar_vendas(vendas_validas)


def test_margem_permanece_finita_para_valores_altos(vendas_validas):
    venda = vendas_validas.iloc[:1].copy()
    venda.loc[:, "quantidade"] = 1
    venda.loc[:, "preco_unitario"] = 1e308
    venda.loc[:, "custo_unitario"] = 0

    resultado = analisar_vendas(venda)

    assert resultado["categorias"].loc[0, "margem_lucro_pct"] == pytest.approx(100)


def test_rejeita_overflow_na_soma_total_dos_indicadores(vendas_validas):
    vendas_validas.loc[:, "quantidade"] = 1
    vendas_validas.loc[:, "preco_unitario"] = 1e308
    vendas_validas.loc[:, "custo_unitario"] = 0

    with pytest.raises(ValueError, match="soma dos indicadores financeiros"):
        calcular_indicadores(vendas_validas)


def test_margem_indefinida_quando_faturamento_e_zero(vendas_validas):
    venda = vendas_validas.iloc[:1].copy()
    venda.loc[:, "preco_unitario"] = 0
    venda.loc[:, "custo_unitario"] = 0

    indicadores = calcular_indicadores(venda)

    assert indicadores["faturamento_total"] == 0
    assert indicadores["margem_lucro_pct"] is None

from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from src.reports import gerar_excel_em_memoria, gerar_relatorio


def test_exporta_csv_e_excel_com_abas(vendas_validas, tmp_path):
    arquivos = gerar_relatorio(vendas_validas, tmp_path)

    assert arquivos["indicadores_csv"].is_file()
    assert arquivos["vendas_csv"].is_file()
    assert arquivos["relatorio_excel"].is_file()

    workbook = load_workbook(arquivos["relatorio_excel"], read_only=True)
    assert workbook.sheetnames == [
        "Indicadores",
        "Mensal",
        "Categorias",
        "Produtos",
        "Vendedores",
        "Vendas",
    ]


def test_excel_em_memoria_e_aberto_por_openpyxl(vendas_validas):
    conteudo = gerar_excel_em_memoria(vendas_validas)
    workbook = load_workbook(BytesIO(conteudo), read_only=True)
    assert "Indicadores" in workbook.sheetnames


def test_excel_oculta_metricas_de_campos_que_a_base_nao_informa(vendas_validas):
    conteudo = gerar_excel_em_memoria(
        vendas_validas, custo_disponivel=False, quantidade_disponivel=False
    )
    workbook = load_workbook(BytesIO(conteudo), read_only=True)
    colunas_vendas = [celula.value for celula in workbook["Vendas"][1]]

    indicadores = [linha[0].value for linha in workbook["Indicadores"].iter_rows(min_row=2)]
    assert "custo_total" not in indicadores
    assert "unidades_vendidas" not in indicadores
    assert "categoria_mais_rentavel" not in indicadores
    assert "produto_mais_vendido" not in indicadores
    assert "quantidade" not in colunas_vendas
    assert "custo_unitario" not in colunas_vendas


def test_exportacao_escapa_texto_que_poderia_ser_formula(vendas_validas, tmp_path):
    vendas_validas.loc[0, "produto"] = "=1+1"
    arquivos = gerar_relatorio(vendas_validas, tmp_path)

    workbook = load_workbook(arquivos["relatorio_excel"], read_only=True)
    celula_produto = workbook["Vendas"]["C2"]
    vendas_csv = pd.read_csv(arquivos["vendas_csv"], encoding="utf-8-sig")

    assert celula_produto.value == "'=1+1"
    assert celula_produto.data_type == "s"
    assert vendas_csv.loc[0, "produto"] == "'=1+1"

from io import BytesIO

import pandas as pd
import pytest

import src.data_loader as data_loader
from src.data_loader import carregar_dados, carregar_upload_bruto


def test_carrega_csv_e_xlsx(vendas_validas, tmp_path):
    csv = tmp_path / "vendas.csv"
    xlsx = tmp_path / "vendas.xlsx"
    vendas_validas.to_csv(csv, index=False, encoding="utf-8-sig")
    vendas_validas.to_excel(xlsx, index=False)

    assert carregar_dados(csv).shape == (2, 8)
    assert carregar_dados(xlsx).shape == (2, 8)


def test_carrega_csv_em_cp1252(vendas_validas, tmp_path):
    arquivo = tmp_path / "vendas_windows.csv"
    vendas_validas.loc[:, "categoria"] = "Informática"
    vendas_validas.to_csv(arquivo, index=False, encoding="cp1252")

    dados = carregar_dados(arquivo)

    assert dados.loc[0, "categoria"] == "Informática"


def test_carrega_csv_brasileiro_com_ponto_e_virgula_e_milhar(tmp_path):
    arquivo = tmp_path / "vendas_brasileiras.csv"
    arquivo.write_text(
        "id_venda;data;produto;categoria;quantidade;preco_unitario;"
        "custo_unitario;vendedor\n"
        "V001;2026-01-10;Monitor;Eletrônicos;2;1.234,50;899,00;Ana\n",
        encoding="utf-8-sig",
    )

    dados = carregar_dados(arquivo)

    assert dados.loc[0, "preco_unitario"] == 1234.5
    assert dados.loc[0, "custo_unitario"] == 899.0


def test_carrega_csv_com_ponto_e_virgula_e_decimal_em_ponto(tmp_path):
    arquivo = tmp_path / "vendas_ponto_decimal.csv"
    arquivo.write_text(
        "id_venda;data;produto;categoria;quantidade;preco_unitario;"
        "custo_unitario;vendedor\n"
        "V001;2026-01-10;Monitor;Eletrônicos;2;1234.50;899.00;Ana\n",
        encoding="utf-8-sig",
    )

    dados = carregar_dados(arquivo)

    assert dados.loc[0, "preco_unitario"] == 1234.5
    assert dados.loc[0, "custo_unitario"] == 899.0


def test_arquivo_inexistente_gera_erro(tmp_path):
    with pytest.raises(FileNotFoundError):
        carregar_dados(tmp_path / "ausente.csv")


def test_formato_nao_suportado_gera_erro(tmp_path):
    arquivo = tmp_path / "vendas.json"
    arquivo.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Formato não suportado"):
        carregar_dados(arquivo)


def test_csv_sem_colunas_obrigatorias_gera_erro(tmp_path):
    arquivo = tmp_path / "incompleto.csv"
    pd.DataFrame({"id_venda": ["V1"]}).to_csv(arquivo, index=False)
    with pytest.raises(ValueError, match="Colunas obrigatórias ausentes"):
        carregar_dados(arquivo)


def test_excel_sem_colunas_obrigatorias_gera_erro(tmp_path):
    arquivo = tmp_path / "incompleto.xlsx"
    pd.DataFrame({"id_venda": ["V1"]}).to_excel(arquivo, index=False)

    with pytest.raises(ValueError, match="Colunas obrigatórias ausentes"):
        carregar_dados(arquivo)


def test_carrega_upload_bruto_sem_esquema_fixo():
    conteudo = b"Date,Item,Revenue\n2026-01-01,Notebook,120.50\n"

    dados = carregar_upload_bruto("vendas_customizadas.csv", conteudo)

    assert dados.columns.tolist() == ["Date", "Item", "Revenue"]
    assert dados.loc[0, "Revenue"] == 120.5


def test_upload_bruto_rejeita_arquivo_vazio():
    with pytest.raises(ValueError, match="não contém registros"):
        carregar_upload_bruto("vazio.csv", b"Date,Item\n")


def test_upload_bruto_rejeita_cabecalhos_csv_duplicados():
    with pytest.raises(ValueError, match="colunas duplicados"):
        carregar_upload_bruto("duplicado.csv", b"Date,Date\n2026-01-01,2026-01-02\n")


def test_upload_bruto_rejeita_cabecalhos_xlsx_duplicados():
    arquivo = BytesIO()
    pd.DataFrame([["2026-01-01", "2026-01-02"]], columns=["Date", "Date"]).to_excel(
        arquivo, index=False
    )

    with pytest.raises(ValueError, match="colunas duplicados"):
        carregar_upload_bruto("duplicado.xlsx", arquivo.getvalue())


def test_upload_rejeita_arquivo_acima_do_limite(monkeypatch):
    monkeypatch.setattr(data_loader, "LIMITE_UPLOAD_BYTES", 4)

    with pytest.raises(ValueError, match="limite de 1 MB"):
        carregar_upload_bruto("grande.csv", b"Date,Item\n")

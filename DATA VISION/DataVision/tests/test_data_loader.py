from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
import pytest
from openpyxl import Workbook

import security.file_security as file_security
import src.data_loader as data_loader
from src.data_loader import (
    carregar_dados,
    carregar_upload_bruto,
    normalizar_nome_arquivo_upload,
)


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


def test_carrega_csv_cp1252_com_caractere_depois_da_amostra(vendas_validas, tmp_path):
    arquivo = tmp_path / "vendas_cp1252_tardia.csv"
    vendas_validas.loc[0, "produto"] = "M" * 9_000
    vendas_validas.loc[0, "categoria"] = "Informática"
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


def test_upload_csv_malformado_mostra_erro_controlado():
    with pytest.raises(ValueError, match="CSV está malformado"):
        carregar_upload_bruto("malformado.csv", b'data,produto\n2026-01-01,"sem fechar\n')


@pytest.mark.parametrize("name,content", [
    ("binario.csv", b"data,produto\n2026-01-01,Te\x00ste\n"),
    ("disfarcado.xlsx", b"data,produto\n2026-01-01,Teste\n"),
    ("campos_excedentes.csv", b"data,produto,valor\n2026-01-01,Teste,10\n2026-01-02,Mouse,15,extra\n"),
])
def test_arquivos_corrompidos_ou_incompletos(name, content):
    with pytest.raises(ValueError):
        carregar_upload_bruto(name, content)


def test_csv_com_campo_final_ausente_preserva_a_linha_para_triagem():
    result = carregar_upload_bruto("linha_curta.csv", b"data,produto,valor\n2026-01-01,Teste,10\n2026-01-02,Mouse\n")
    assert len(result) == 2
    assert pd.isna(result.loc[1, "valor"])


def test_exportacao_xlsx_truncada_e_rejeitada(vendas_validas):
    file = BytesIO()
    vendas_validas.to_excel(file, index=False)
    with pytest.raises(ValueError, match="corrompido"):
        carregar_upload_bruto("truncado.xlsx", file.getvalue()[:-22])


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
    monkeypatch.setattr(file_security, "LIMITE_UPLOAD_BYTES", 4)

    with pytest.raises(ValueError, match="limite de 1 MB"):
        carregar_upload_bruto("grande.csv", b"Date,Item\n")


def test_nome_de_upload_remove_caminhos():
    assert normalizar_nome_arquivo_upload(r"..\..\vendas.csv") == "vendas.csv"


@pytest.mark.parametrize("nome", ["", "../", "vendas\x00.csv", "x" * 256 + ".csv"])
def test_nome_de_upload_rejeita_valores_invalidos(nome):
    with pytest.raises(ValueError, match="nome do arquivo"):
        normalizar_nome_arquivo_upload(nome)


def test_upload_rejeita_xlsx_sem_assinatura_zip():
    with pytest.raises(ValueError, match="XLSX válida ou está corrompido"):
        carregar_upload_bruto("falso.xlsx", b"isto nao e uma planilha")


def test_upload_rejeita_binario_disfarcado_de_csv(vendas_validas):
    arquivo = BytesIO()
    vendas_validas.to_excel(arquivo, index=False)

    with pytest.raises(ValueError, match="bytes nulos"):
        carregar_upload_bruto("planilha.csv", arquivo.getvalue())


def test_upload_csv_rejeita_mais_registros_que_o_limite(monkeypatch):
    monkeypatch.setattr(file_security, "LIMITE_LINHAS_UPLOAD", 1)
    conteudo = b"data,produto\n2026-01-01,Mouse\n2026-01-02,Teclado\n"

    with pytest.raises(ValueError, match="limite de 1 registro"):
        carregar_upload_bruto("grande.csv", conteudo)


def test_upload_csv_rejeita_mais_colunas_que_o_limite(monkeypatch):
    monkeypatch.setattr(file_security, "LIMITE_COLUNAS_UPLOAD", 2)

    with pytest.raises(ValueError, match="limite de 2 colunas"):
        carregar_upload_bruto("largo.csv", b"data,produto,regiao\n2026-01-01,Mouse,Sul\n")


def test_upload_csv_rejeita_nome_de_coluna_extenso():
    cabecalho = "x" * (data_loader.LIMITE_CARACTERES_CABECALHO + 1)

    with pytest.raises(ValueError, match="nome de coluna muito extenso"):
        carregar_upload_bruto("cabecalho_longo.csv", f"{cabecalho}\nvalor\n".encode())


def test_upload_csv_rejeita_mais_celulas_que_o_limite(monkeypatch):
    monkeypatch.setattr(file_security, "LIMITE_CELULAS_UPLOAD", 3)

    with pytest.raises(ValueError, match="limite de 3 células"):
        carregar_upload_bruto(
            "muitas_celulas.csv",
            b"data,produto\n2026-01-01,Mouse\n2026-01-02,Teclado\n",
        )


def test_upload_xlsx_rejeita_mais_registros_que_o_limite(monkeypatch, vendas_validas):
    monkeypatch.setattr(file_security, "LIMITE_LINHAS_UPLOAD", 1)
    arquivo = BytesIO()
    vendas_validas.to_excel(arquivo, index=False)

    with pytest.raises(ValueError, match="limite de 1 registro"):
        carregar_upload_bruto("muitas_linhas.xlsx", arquivo.getvalue())


def test_upload_xlsx_valida_primeira_aba_mesmo_quando_outra_esta_ativa(monkeypatch):
    monkeypatch.setattr(file_security, "LIMITE_LINHAS_UPLOAD", 1)
    workbook = Workbook()
    primeira = workbook.active
    primeira.append(["data", "produto"])
    primeira.append(["2026-01-01", "Mouse"])
    primeira.append(["2026-01-02", "Teclado"])
    segunda = workbook.create_sheet("Pequena")
    segunda.append(["data", "produto"])
    segunda.append(["2026-01-01", "Mouse"])
    workbook.active = 1
    arquivo = BytesIO()
    workbook.save(arquivo)

    with pytest.raises(ValueError, match="limite de 1 registro"):
        carregar_upload_bruto("abas.xlsx", arquivo.getvalue())


def test_upload_xlsx_rejeita_mais_colunas_que_o_limite(monkeypatch):
    monkeypatch.setattr(file_security, "LIMITE_COLUNAS_UPLOAD", 2)
    arquivo = BytesIO()
    pd.DataFrame({"data": ["2026-01-01"], "produto": ["Mouse"], "regiao": ["Sul"]}).to_excel(
        arquivo, index=False
    )

    with pytest.raises(ValueError, match="limite de 2 colunas"):
        carregar_upload_bruto("muitas_colunas.xlsx", arquivo.getvalue())


def test_upload_xlsx_rejeita_expansao_descompactada_acima_do_limite(monkeypatch, vendas_validas):
    monkeypatch.setattr(file_security, "LIMITE_XLSX_DESCOMPACTADO_BYTES", 512)
    arquivo = BytesIO()
    vendas_validas.to_excel(arquivo, index=False)

    with pytest.raises(ValueError, match="após descompactação"):
        carregar_upload_bruto("expansao.xlsx", arquivo.getvalue())


def test_upload_xlsx_rejeita_expansao_zip_excessiva():
    arquivo = BytesIO()
    with ZipFile(arquivo, "w", compression=ZIP_DEFLATED) as pacote:
        pacote.writestr("[Content_Types].xml", "<Types/>")
        pacote.writestr("_rels/.rels", "<Relationships/>")
        pacote.writestr("xl/workbook.xml", "<workbook/>")
        pacote.writestr("xl/payload.xml", "A" * 100_000)

    with pytest.raises(ValueError, match="taxa de expansão"):
        carregar_upload_bruto("compactado.xlsx", arquivo.getvalue())


def test_upload_xlsx_rejeita_entidades_xml(vendas_validas):
    original = BytesIO()
    vendas_validas.to_excel(original, index=False)
    malicioso = BytesIO()
    with ZipFile(BytesIO(original.getvalue()), "r") as pacote_original:
        with ZipFile(malicioso, "w") as pacote_modificado:
            for componente in pacote_original.infolist():
                conteudo = pacote_original.read(componente.filename)
                if componente.filename == "xl/worksheets/sheet1.xml":
                    conteudo = (
                        b'<?xml version="1.0"?><!DOCTYPE x '
                        b'[<!ENTITY x "expansion">]><worksheet '
                        b'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        b'<sheetData><row r="1"><c r="A1" t="inlineStr">'
                        b'<is><t>&x;</t></is></c></row></sheetData></worksheet>'
                    )
                pacote_modificado.writestr(componente, conteudo)

    with pytest.raises(ValueError, match="planilha XLSX está malformada ou corrompida"):
        carregar_upload_bruto("entidade.xlsx", malicioso.getvalue())


def test_parser_xlsx_usa_defusedxml():
    from openpyxl.xml import DEFUSEDXML

    assert DEFUSEDXML is True


def test_carregar_dados_local_aplica_limite_de_tamanho(tmp_path, monkeypatch):
    arquivo = tmp_path / "grande.csv"
    arquivo.write_bytes(b"Date,Item\n")
    monkeypatch.setattr(file_security, "LIMITE_UPLOAD_BYTES", 4)

    with pytest.raises(ValueError, match="limite de 1 MB"):
        carregar_dados(arquivo)

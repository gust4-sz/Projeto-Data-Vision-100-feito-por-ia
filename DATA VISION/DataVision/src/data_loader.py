# -*- coding: utf-8 -*-
"""Importação validada de arquivos CSV e Excel."""
import csv
from io import BytesIO, StringIO
from pathlib import Path

import pandas as pd

from .data_cleaner import validar_colunas


BASE_DIR = Path(__file__).resolve().parent.parent
ARQUIVO = BASE_DIR / "data" / "raw" / "vendas.csv"
EXTENSOES_ACEITAS = {".csv", ".xlsx"}
COLUNAS_NUMERICAS = {"quantidade", "preco_unitario", "custo_unitario"}


def _detectar_separadores_numericos(amostra, separador):
    """Infere decimal e milhar pelas colunas numéricas de um CSV delimitado."""
    if separador != ";":
        return ".", None

    linhas = list(csv.reader(StringIO(amostra), delimiter=separador))
    if len(linhas) < 2:
        return ",", "."

    cabecalhos = [coluna.strip().lower() for coluna in linhas[0]]
    indices_numericos = [
        indice
        for indice, coluna in enumerate(cabecalhos)
        if coluna in COLUNAS_NUMERICAS
    ]
    votos = {",": 0, ".": 0}
    for linha in linhas[1:101]:
        for indice in indices_numericos:
            if indice >= len(linha):
                continue
            valor = linha[indice].strip().replace(" ", "")
            pos_virgula = valor.rfind(",")
            pos_ponto = valor.rfind(".")
            if pos_virgula >= 0 and pos_ponto >= 0:
                decimal = "," if pos_virgula > pos_ponto else "."
            elif pos_virgula >= 0:
                casas_decimais = len(valor) - pos_virgula - 1
                decimal = "," if casas_decimais in (1, 2) else "."
            elif pos_ponto >= 0:
                casas_decimais = len(valor) - pos_ponto - 1
                decimal = "." if casas_decimais in (1, 2) else ","
            else:
                continue
            votos[decimal] += 1

    # Empates e ausência de evidência usam a convenção brasileira para `;`.
    decimal = "." if votos["."] > votos[","] else ","
    milhares = "." if decimal == "," else ","
    return decimal, milhares


def _opcoes_csv(amostra_bytes):
    """Detecta codificação, separador e convenção decimal pela amostra."""
    try:
        amostra = amostra_bytes.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        amostra = amostra_bytes.decode("cp1252")
        encoding = "cp1252"
    try:
        separador = csv.Sniffer().sniff(amostra, delimiters=",;\t|").delimiter
    except csv.Error:
        separador = ","

    decimal, milhares = _detectar_separadores_numericos(amostra, separador)
    return {
        "encoding": encoding,
        "sep": separador,
        "decimal": decimal,
        "thousands": milhares,
    }


def _ler_csv(conteudo):
    """Lê bytes de upload CSV comum ou brasileiro."""
    opcoes = _opcoes_csv(conteudo[:8192])
    try:
        return pd.read_csv(BytesIO(conteudo), **opcoes)
    except UnicodeDecodeError:
        if opcoes["encoding"] != "utf-8-sig":
            raise
        opcoes["encoding"] = "cp1252"
        return pd.read_csv(BytesIO(conteudo), **opcoes)


def _ler_csv_arquivo(caminho):
    """Detecta o dialeto com uma amostra e deixa o Pandas ler o arquivo."""
    with Path(caminho).open("rb") as arquivo:
        amostra = arquivo.read(8192)
    opcoes = _opcoes_csv(amostra)
    try:
        return pd.read_csv(caminho, **opcoes)
    except UnicodeDecodeError:
        if opcoes["encoding"] != "utf-8-sig":
            raise
        opcoes["encoding"] = "cp1252"
        return pd.read_csv(caminho, **opcoes)


def _validar_e_normalizar_colunas(dados):
    dados.columns = [str(coluna).strip() for coluna in dados.columns]
    validar_colunas(dados)
    return dados


def _carregar_upload(nome_arquivo, conteudo):
    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ValueError(f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}.")

    if extensao == ".csv":
        dados = _ler_csv(conteudo)
    else:
        dados = pd.read_excel(BytesIO(conteudo), engine="openpyxl")
    return _validar_e_normalizar_colunas(dados)


def carregar_upload(nome_arquivo, conteudo):
    """Carrega e valida bytes recebidos por uma interface de upload."""
    return _carregar_upload(nome_arquivo, conteudo)


def carregar_upload_bruto(nome_arquivo, conteudo):
    """Lê CSV/XLSX sem exigir esquema fixo, para permitir mapeamento de colunas."""
    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ValueError(
            f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}."
        )

    dados = (
        _ler_csv(conteudo)
        if extensao == ".csv"
        else pd.read_excel(BytesIO(conteudo), engine="openpyxl")
    )
    dados.columns = [str(coluna).strip() for coluna in dados.columns]
    if dados.empty or len(dados.columns) == 0:
        raise ValueError("O arquivo não contém registros para importar.")
    if any(not coluna for coluna in dados.columns):
        raise ValueError("O arquivo contém coluna sem nome.")
    if dados.columns.duplicated().any():
        raise ValueError("O arquivo contém nomes de colunas repetidos.")
    return dados


def carregar_dados(caminho=ARQUIVO):
    """Carrega CSV UTF-8/Windows ou planilha XLSX e valida o esquema."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de dados não encontrado: {caminho}")

    extensao = caminho.suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ValueError(f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}.")
    dados = (
        _ler_csv_arquivo(caminho)
        if extensao == ".csv"
        else pd.read_excel(caminho, engine="openpyxl")
    )
    return _validar_e_normalizar_colunas(dados)


def exibir_resumo(dados, quantidade_linhas=5):
    """Mostra dimensões e uma amostra da base carregada."""
    if quantidade_linhas < 0:
        raise ValueError("quantidade_linhas não pode ser negativa.")
    print(f"Dimensões da base: {dados.shape[0]} linhas x {dados.shape[1]} colunas")
    print(f"\nPrimeiras {quantidade_linhas} linhas:")
    print(dados.head(quantidade_linhas).to_string(index=False))


if __name__ == "__main__":
    dados = carregar_dados()
    exibir_resumo(dados)

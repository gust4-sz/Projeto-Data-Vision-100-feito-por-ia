# -*- coding: utf-8 -*-
"""Importação validada de arquivos CSV e Excel."""
import csv
from io import BytesIO, StringIO
from pathlib import Path

import pandas as pd

from security.file_security import (
    ErroValidacaoArquivo,
    LIMITE_CARACTERES_CABECALHO,
    LIMITE_COLUNAS_UPLOAD,
    LIMITE_CELULAS_UPLOAD,
    LIMITE_ENTRADAS_XLSX,
    LIMITE_LINHAS_UPLOAD,
    LIMITE_TAXA_EXPANSAO_XLSX,
    LIMITE_UPLOAD_BYTES,
    LIMITE_XLSX_DESCOMPACTADO_BYTES,
    normalizar_nome_arquivo_upload,
    validar_csv_arquivo,
    validar_csv_bytes,
    validar_planilha_xlsx,
    validar_tamanho_bytes,
    validar_tamanho_upload,
)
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

    try:
        decimal, milhares = _detectar_separadores_numericos(amostra, separador)
    except csv.Error as erro:
        raise ErroValidacaoArquivo(
            "O CSV está malformado; confira aspas e separadores."
        ) from erro
    return {
        "encoding": encoding,
        "sep": separador,
        "decimal": decimal,
        "thousands": milhares,
    }


def _ler_csv(conteudo):
    """Valida e lê bytes de upload CSV comum ou brasileiro."""
    if b"\x00" in conteudo:
        raise ErroValidacaoArquivo(
            "O arquivo CSV contém bytes nulos e não parece ser texto válido."
        )
    try:
        opcoes = _opcoes_csv(conteudo[:8192])
    except UnicodeDecodeError as erro:
        raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
    validar_csv_bytes(conteudo, opcoes)
    try:
        return pd.read_csv(BytesIO(conteudo), **opcoes)
    except UnicodeDecodeError as erro:
        if opcoes["encoding"] != "utf-8-sig":
            raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
        opcoes["encoding"] = "cp1252"
        try:
            return pd.read_csv(BytesIO(conteudo), **opcoes)
        except Exception as erro_csv:
            raise ErroValidacaoArquivo(
                "O CSV não pôde ser lido; confira sua estrutura e codificação."
            ) from erro_csv
    except Exception as erro:
        raise ErroValidacaoArquivo(
            "O CSV não pôde ser lido; confira sua estrutura e codificação."
        ) from erro


def _ler_csv_arquivo(caminho):
    """Detecta o dialeto e valida arquivo local antes de entregá-lo ao Pandas."""
    caminho = Path(caminho)
    with caminho.open("rb") as arquivo:
        amostra = arquivo.read(8192)
    try:
        opcoes = _opcoes_csv(amostra)
    except UnicodeDecodeError as erro:
        raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
    validar_csv_arquivo(caminho, opcoes)
    try:
        return pd.read_csv(caminho, **opcoes)
    except UnicodeDecodeError as erro:
        if opcoes["encoding"] != "utf-8-sig":
            raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
        opcoes["encoding"] = "cp1252"
        try:
            return pd.read_csv(caminho, **opcoes)
        except Exception as erro_csv:
            raise ErroValidacaoArquivo(
                "O CSV não pôde ser lido; confira sua estrutura e codificação."
            ) from erro_csv
    except Exception as erro:
        raise ErroValidacaoArquivo(
            "O CSV não pôde ser lido; confira sua estrutura e codificação."
        ) from erro


def _ler_xlsx_bytes(conteudo):
    try:
        arquivo = BytesIO(conteudo)
        validar_planilha_xlsx(arquivo)
        arquivo.seek(0)
        return pd.read_excel(arquivo, engine="openpyxl")
    except ErroValidacaoArquivo:
        raise
    except Exception as erro:
        raise ErroValidacaoArquivo(
            "A planilha XLSX não pôde ser lida; confira se está íntegra e dentro dos limites."
        ) from erro


def _ler_xlsx_arquivo(caminho):
    try:
        validar_planilha_xlsx(caminho)
        return pd.read_excel(caminho, engine="openpyxl")
    except ErroValidacaoArquivo:
        raise
    except Exception as erro:
        raise ErroValidacaoArquivo(
            "A planilha XLSX não pôde ser lida; confira se está íntegra e dentro dos limites."
        ) from erro


def _validar_e_normalizar_colunas(dados):
    dados = _normalizar_colunas(dados)
    validar_colunas(dados)
    return dados


def _normalizar_colunas(dados):
    nomes = [str(coluna).strip() for coluna in dados.columns]
    if any(not nome for nome in nomes):
        raise ErroValidacaoArquivo("O arquivo contém coluna sem nome.")
    if len(nomes) != len(set(nomes)):
        raise ErroValidacaoArquivo("O arquivo contém nomes de colunas duplicados.")
    dados.columns = nomes
    return dados


def _carregar_upload(nome_arquivo, conteudo):
    validar_tamanho_upload(conteudo)
    nome_arquivo = normalizar_nome_arquivo_upload(nome_arquivo)
    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ErroValidacaoArquivo(
            f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}."
        )

    dados = _ler_csv(conteudo) if extensao == ".csv" else _ler_xlsx_bytes(conteudo)
    if dados.empty:
        raise ErroValidacaoArquivo("O arquivo não contém registros para importar.")
    return _validar_e_normalizar_colunas(dados)


def carregar_upload(nome_arquivo, conteudo):
    """Carrega e valida bytes recebidos por uma interface de upload."""
    return _carregar_upload(nome_arquivo, conteudo)


def carregar_upload_bruto(nome_arquivo, conteudo):
    """Lê CSV/XLSX sem exigir esquema fixo, para permitir mapeamento de colunas."""
    validar_tamanho_upload(conteudo)
    nome_arquivo = normalizar_nome_arquivo_upload(nome_arquivo)
    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ErroValidacaoArquivo(
            f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}."
        )

    dados = _ler_csv(conteudo) if extensao == ".csv" else _ler_xlsx_bytes(conteudo)
    dados = _normalizar_colunas(dados)
    if dados.empty or len(dados.columns) == 0:
        raise ErroValidacaoArquivo("O arquivo não contém registros para importar.")
    return dados


def carregar_dados(caminho=ARQUIVO):
    """Carrega CSV UTF-8/Windows ou planilha XLSX e valida o esquema."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de dados não encontrado: {caminho}")

    extensao = caminho.suffix.lower()
    if extensao not in EXTENSOES_ACEITAS:
        aceitas = ", ".join(sorted(EXTENSOES_ACEITAS))
        raise ErroValidacaoArquivo(
            f"Formato não suportado: {extensao or '(sem extensão)'}. Use {aceitas}."
        )
    validar_tamanho_bytes(caminho.stat().st_size)
    dados = _ler_csv_arquivo(caminho) if extensao == ".csv" else _ler_xlsx_arquivo(caminho)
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

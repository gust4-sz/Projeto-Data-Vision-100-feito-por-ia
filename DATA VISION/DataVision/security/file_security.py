"""Validação e limites para arquivos fornecidos ao DataVision."""
import csv
import unicodedata
from io import BytesIO, TextIOWrapper
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from openpyxl import load_workbook
from openpyxl.xml import DEFUSEDXML


LIMITE_UPLOAD_BYTES = 50 * 1024 * 1024
LIMITE_LINHAS_UPLOAD = 100_000
LIMITE_COLUNAS_UPLOAD = 100
LIMITE_CELULAS_UPLOAD = 2_000_000
LIMITE_CARACTERES_CABECALHO = 256
LIMITE_XLSX_DESCOMPACTADO_BYTES = 100 * 1024 * 1024
LIMITE_ENTRADAS_XLSX = 2_000
LIMITE_TAXA_EXPANSAO_XLSX = 100


class ErroValidacaoArquivo(ValueError):
    """Falha de validação de entrada cuja mensagem é segura para a interface."""


if not DEFUSEDXML:
    raise RuntimeError(
        "A leitura segura de XLSX requer defusedxml; instale as dependências do projeto."
    )


def validar_tamanho_bytes(tamanho):
    """Aplica o limite máximo comum a uploads e arquivos locais de entrada."""
    if tamanho > LIMITE_UPLOAD_BYTES:
        limite_mb = max(1, (LIMITE_UPLOAD_BYTES + 1024 * 1024 - 1) // (1024 * 1024))
        raise ErroValidacaoArquivo(f"O arquivo excede o limite de {limite_mb} MB.")


def validar_tamanho_upload(conteudo):
    if not isinstance(conteudo, (bytes, bytearray)):
        raise ErroValidacaoArquivo("O conteúdo do arquivo deve ser enviado em bytes.")
    validar_tamanho_bytes(len(conteudo))


def normalizar_nome_arquivo_upload(nome_arquivo):
    """Mantém apenas um nome curto, sem caminho nem caracteres de controle."""
    if not isinstance(nome_arquivo, str) or not nome_arquivo or len(nome_arquivo) > 4096:
        raise ErroValidacaoArquivo("O nome do arquivo é inválido ou muito extenso.")
    if any(unicodedata.category(caractere) == "Cc" for caractere in nome_arquivo):
        raise ErroValidacaoArquivo("O nome do arquivo contém caracteres não permitidos.")

    nome_seguro = nome_arquivo.replace("\\", "/").rsplit("/", 1)[-1]
    if nome_seguro in {"", ".", ".."} or len(nome_seguro) > 255:
        raise ErroValidacaoArquivo("O nome do arquivo é inválido ou muito extenso.")
    return nome_seguro


def _validar_csv_stream(stream, opcoes):
    """Valida limites e cabeçalho percorrendo o CSV sem carregá-lo em memória."""
    try:
        leitor = csv.reader(stream, delimiter=opcoes["sep"], strict=True)
        cabecalho = next((linha for linha in leitor if linha), [])
        if not cabecalho:
            raise ErroValidacaoArquivo("O arquivo CSV não contém cabeçalho ou registros.")
        if len(cabecalho) > LIMITE_COLUNAS_UPLOAD:
            raise ErroValidacaoArquivo(
                f"O arquivo excede o limite de {LIMITE_COLUNAS_UPLOAD} colunas."
            )

        nomes = [str(nome).strip() for nome in cabecalho]
        if any(not nome for nome in nomes):
            raise ErroValidacaoArquivo("O arquivo contém coluna sem nome.")
        if any(len(nome) > LIMITE_CARACTERES_CABECALHO for nome in nomes):
            raise ErroValidacaoArquivo("O arquivo contém um nome de coluna muito extenso.")
        if len(nomes) != len(set(nomes)):
            raise ErroValidacaoArquivo("O arquivo contém nomes de colunas duplicados.")

        registros = 0
        for linha in leitor:
            if not linha:
                continue
            if len(linha) > LIMITE_COLUNAS_UPLOAD:
                raise ErroValidacaoArquivo(
                    f"O arquivo excede o limite de {LIMITE_COLUNAS_UPLOAD} colunas."
                )
            if len(linha) > len(cabecalho):
                raise ErroValidacaoArquivo("O CSV contém um registro com mais campos do que o cabeçalho.")
            registros += 1
            if registros > LIMITE_LINHAS_UPLOAD:
                unidade = "registro" if LIMITE_LINHAS_UPLOAD == 1 else "registros"
                raise ErroValidacaoArquivo(
                    f"O arquivo excede o limite de {LIMITE_LINHAS_UPLOAD} {unidade}."
                )
            if registros * len(nomes) > LIMITE_CELULAS_UPLOAD:
                raise ErroValidacaoArquivo(
                    f"O arquivo excede o limite de {LIMITE_CELULAS_UPLOAD} células."
                )
        return registros
    except csv.Error as erro:
        raise ErroValidacaoArquivo(
            "O CSV está malformado; confira aspas e separadores."
        ) from erro


def validar_csv_bytes(conteudo, opcoes):
    if b"\x00" in conteudo:
        raise ErroValidacaoArquivo(
            "O arquivo CSV contém bytes nulos e não parece ser texto válido."
        )
    try:
        with TextIOWrapper(
            BytesIO(conteudo), encoding=opcoes["encoding"], newline=""
        ) as stream:
            return _validar_csv_stream(stream, opcoes)
    except UnicodeDecodeError as erro:
        if opcoes["encoding"] != "utf-8-sig":
            raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
        opcoes["encoding"] = "cp1252"
        try:
            with TextIOWrapper(BytesIO(conteudo), encoding="cp1252", newline="") as stream:
                return _validar_csv_stream(stream, opcoes)
        except UnicodeDecodeError as erro_cp1252:
            raise ErroValidacaoArquivo(
                "A codificação do CSV não é suportada."
            ) from erro_cp1252


def validar_csv_arquivo(caminho, opcoes):
    caminho = Path(caminho)
    validar_tamanho_bytes(caminho.stat().st_size)
    with caminho.open("rb") as arquivo:
        while bloco := arquivo.read(1024 * 1024):
            if b"\x00" in bloco:
                raise ErroValidacaoArquivo(
                    "O arquivo CSV contém bytes nulos e não parece ser texto válido."
                )
    try:
        with caminho.open("r", encoding=opcoes["encoding"], newline="") as stream:
            return _validar_csv_stream(stream, opcoes)
    except UnicodeDecodeError as erro:
        if opcoes["encoding"] != "utf-8-sig":
            raise ErroValidacaoArquivo("A codificação do CSV não é suportada.") from erro
        opcoes["encoding"] = "cp1252"
        try:
            with caminho.open("r", encoding="cp1252", newline="") as stream:
                return _validar_csv_stream(stream, opcoes)
        except UnicodeDecodeError as erro_cp1252:
            raise ErroValidacaoArquivo(
                "A codificação do CSV não é suportada."
            ) from erro_cp1252


def _validar_pacote_xlsx(arquivo):
    """Valida a estrutura ZIP e limita expansão antes de abrir XMLs da planilha."""
    try:
        with ZipFile(arquivo) as pacote:
            entradas = pacote.infolist()
            if len(entradas) > LIMITE_ENTRADAS_XLSX:
                raise ErroValidacaoArquivo(
                    f"A planilha excede o limite de {LIMITE_ENTRADAS_XLSX} componentes."
                )
            nomes = [item.filename for item in entradas]
            if len(nomes) != len(set(nomes)):
                raise ErroValidacaoArquivo("A planilha contém componentes ZIP duplicados.")
            obrigatorios = {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml"}
            if not obrigatorios.issubset(nomes):
                raise ErroValidacaoArquivo("O arquivo não possui a estrutura de uma planilha XLSX.")

            bytes_descompactados = 0
            for item in entradas:
                if item.is_dir():
                    continue
                if item.flag_bits & 0x1:
                    raise ErroValidacaoArquivo("Planilhas XLSX criptografadas não são aceitas.")
                if item.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                    raise ErroValidacaoArquivo(
                        "A planilha usa um método de compactação não permitido."
                    )
                bytes_descompactados += item.file_size
                if bytes_descompactados > LIMITE_XLSX_DESCOMPACTADO_BYTES:
                    raise ErroValidacaoArquivo(
                        "A planilha excede o limite de tamanho após descompactação."
                    )
                if item.file_size and not item.compress_size:
                    raise ErroValidacaoArquivo(
                        "A planilha contém um componente compactado inválido."
                    )
                if item.compress_size and (
                    item.file_size / item.compress_size > LIMITE_TAXA_EXPANSAO_XLSX
                ):
                    raise ErroValidacaoArquivo(
                        "A taxa de expansão da planilha excede o limite permitido."
                    )
    except ErroValidacaoArquivo:
        raise
    except BadZipFile as erro:
        raise ErroValidacaoArquivo(
            "O arquivo não é uma planilha XLSX válida ou está corrompido."
        ) from erro
    except Exception as erro:
        raise ErroValidacaoArquivo(
            "O arquivo não é uma planilha XLSX válida ou está corrompido."
        ) from erro


def validar_planilha_xlsx(arquivo):
    """Valida pacote, cabeçalho e dimensões da primeira aba da planilha."""
    if isinstance(arquivo, (str, Path)):
        validar_tamanho_bytes(Path(arquivo).stat().st_size)
    _validar_pacote_xlsx(arquivo)
    workbook = None
    try:
        if hasattr(arquivo, "seek"):
            arquivo.seek(0)
        workbook = load_workbook(arquivo, read_only=True, data_only=True)
        # Pandas lê a primeira aba por padrão; validar a mesma aba evita ignorar
        # limites caso outra aba esteja marcada como ativa no arquivo.
        planilha = workbook.worksheets[0]
        linhas = planilha.iter_rows(
            min_row=1,
            max_row=LIMITE_LINHAS_UPLOAD + 2,
            max_col=LIMITE_COLUNAS_UPLOAD + 1,
            values_only=True,
        )
        cabecalho = next(linhas, ())
        largura = max(
            (indice + 1 for indice, valor in enumerate(cabecalho) if valor is not None),
            default=0,
        )
        if not largura:
            raise ErroValidacaoArquivo("A planilha não contém cabeçalho ou registros.")
        if largura > LIMITE_COLUNAS_UPLOAD:
            raise ErroValidacaoArquivo(
                f"A planilha excede o limite de {LIMITE_COLUNAS_UPLOAD} colunas."
            )
        nomes = [str(nome).strip() if nome is not None else "" for nome in cabecalho[:largura]]
        if any(not nome for nome in nomes):
            raise ErroValidacaoArquivo("A primeira linha da planilha contém coluna sem nome.")
        if any(len(nome) > LIMITE_CARACTERES_CABECALHO for nome in nomes):
            raise ErroValidacaoArquivo("A planilha contém um nome de coluna muito extenso.")
        if len(nomes) != len(set(nomes)):
            raise ErroValidacaoArquivo("A planilha contém nomes de colunas duplicados.")

        registros = 0
        for linha in linhas:
            largura_linha = max(
                (indice + 1 for indice, valor in enumerate(linha) if valor is not None),
                default=0,
            )
            if largura_linha > LIMITE_COLUNAS_UPLOAD:
                raise ErroValidacaoArquivo(
                    f"A planilha excede o limite de {LIMITE_COLUNAS_UPLOAD} colunas."
                )
            if not largura_linha:
                continue
            registros += 1
            if registros > LIMITE_LINHAS_UPLOAD:
                unidade = "registro" if LIMITE_LINHAS_UPLOAD == 1 else "registros"
                raise ErroValidacaoArquivo(
                    f"A planilha excede o limite de {LIMITE_LINHAS_UPLOAD} {unidade}."
                )
            if registros * largura > LIMITE_CELULAS_UPLOAD:
                raise ErroValidacaoArquivo(
                    f"A planilha excede o limite de {LIMITE_CELULAS_UPLOAD} células."
                )
        return registros
    except ErroValidacaoArquivo:
        raise
    except Exception as erro:
        raise ErroValidacaoArquivo("A planilha XLSX está malformada ou corrompida.") from erro
    finally:
        if workbook is not None:
            workbook.close()

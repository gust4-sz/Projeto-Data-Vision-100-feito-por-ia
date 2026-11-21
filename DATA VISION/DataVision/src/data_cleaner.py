# -*- coding: utf-8 -*-
"""Limpeza conservadora e triagem da base de vendas de teste."""
from pathlib import Path

import pandas as pd

from .export_safety import proteger_dados_para_planilha


BASE_DIR = Path(__file__).resolve().parent.parent
ARQUIVO_TESTE = BASE_DIR / "data" / "raw" / "vendas_teste.csv"
DIRETORIO_PROCESSADO = BASE_DIR / "data" / "processed"
DIRETORIO_RELATORIOS = BASE_DIR / "data" / "reports"
COLUNAS_OBRIGATORIAS = (
    "id_venda",
    "data",
    "produto",
    "categoria",
    "quantidade",
    "preco_unitario",
    "custo_unitario",
    "vendedor",
)
COLUNAS_TEXTO = ("id_venda", "produto", "categoria", "vendedor")


def carregar_dados(caminho=ARQUIVO_TESTE):
    """Carrega um CSV UTF-8 e informa claramente quando o arquivo não existe."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de vendas não encontrado: {caminho}")
    return pd.read_csv(caminho, encoding="utf-8-sig")


def validar_colunas(df):
    """Impede a limpeza de uma base sem o esquema mínimo esperado."""
    faltantes = [coluna for coluna in COLUNAS_OBRIGATORIAS if coluna not in df.columns]
    if faltantes:
        raise ValueError("Colunas obrigatórias ausentes: " + ", ".join(faltantes))


def identificar_problemas(df):
    """Retorna um resumo de qualidade sem modificar o DataFrame recebido."""
    validar_colunas(df)
    ausentes = df.isna().sum()
    ids_repetidos = df["id_venda"].duplicated(keep=False)
    quantidades = pd.to_numeric(df["quantidade"], errors="coerce")
    return {
        "registros": len(df),
        "celulas_ausentes": int(ausentes.sum()),
        "ausentes_por_coluna": ausentes[ausentes > 0].to_dict(),
        "duplicatas_completas": int(df.duplicated().sum()),
        "registros_com_id_repetido": int(ids_repetidos.sum()),
        "quantidades_negativas": int((quantidades < 0).sum()),
    }


def padronizar_dados(df):
    """Remove cópias exatas e normaliza textos, datas e números em uma cópia."""
    validar_colunas(df)
    resultado = df.drop_duplicates().copy().reset_index(drop=True)

    for coluna in COLUNAS_TEXTO[1:]:
        textos = resultado[coluna].astype("string").str.strip()
        textos = textos.mask(textos.eq(""), pd.NA).str.title()
        if coluna == "produto":
            # Mantém siglas presentes na base legíveis após aplicar title case.
            textos = textos.str.replace(r"\bSsd\b", "SSD", regex=True)
            textos = textos.str.replace(r"\bRam\b", "RAM", regex=True)
            textos = textos.str.replace(r"\b(\d+)Tb\b", r"\1TB", regex=True)
        resultado[coluna] = textos

    resultado["id_venda"] = (
        resultado["id_venda"].astype("string").str.strip().str.upper()
    )
    resultado["data"] = pd.to_datetime(resultado["data"], errors="coerce")
    for coluna in ("quantidade", "preco_unitario", "custo_unitario"):
        resultado[coluna] = pd.to_numeric(resultado[coluna], errors="coerce")

    resultado["vendedor"] = resultado["vendedor"].fillna("Não Informado")
    return resultado


def separar_para_investigacao(df):
    """Separa linhas inválidas e explica os motivos sem apagar a base original.

    IDs de venda repetidos são mantidos juntos na investigação, pois podem
    representar um conflito real. Vendedor ausente recebe um rótulo explícito.
    """
    validar_colunas(df)
    base = df.copy().reset_index(drop=True)
    vendedor = base["vendedor"].astype("string").str.strip()
    base["vendedor"] = vendedor.mask(vendedor.eq(""), pd.NA).fillna("Não Informado")
    motivos = pd.Series("", index=base.index, dtype="string")

    def registrar(condicao, motivo):
        condicao = condicao.fillna(False).astype(bool)
        nao_marcadas = condicao & motivos.eq("")
        ja_marcadas = condicao & motivos.ne("")
        motivos.loc[nao_marcadas] = motivo
        motivos.loc[ja_marcadas] = motivos.loc[ja_marcadas] + "; " + motivo

    registrar(
        base["id_venda"].isna()
        | base["id_venda"].astype("string").str.strip().eq(""),
        "identificador ausente",
    )
    registrar(base["data"].isna(), "data ausente ou inválida")
    registrar(base["produto"].isna(), "produto ausente")
    registrar(base["categoria"].isna(), "categoria ausente")

    quantidade = pd.to_numeric(base["quantidade"], errors="coerce")
    registrar(quantidade.isna(), "quantidade ausente ou inválida")
    registrar(quantidade.le(0), "quantidade deve ser positiva")
    registrar(quantidade.isin([float("inf"), float("-inf")]), "quantidade não finita")
    registrar(quantidade.mod(1).ne(0), "quantidade deve ser inteira")

    for coluna, nome in (("preco_unitario", "preço unitário"),
                         ("custo_unitario", "custo unitário")):
        valor = pd.to_numeric(base[coluna], errors="coerce")
        registrar(valor.isna(), f"{nome} ausente ou inválido")
        registrar(valor.lt(0), f"{nome} negativo")
        registrar(valor.isin([float("inf"), float("-inf")]), f"{nome} não finito")

    id_normalizado = base["id_venda"].astype("string").str.strip().str.upper()
    repetidos = id_normalizado.notna() & id_normalizado.duplicated(keep=False)
    registrar(repetidos, "identificador de venda repetido")

    invalida = motivos.ne("")
    validos = base.loc[~invalida].copy()
    para_investigacao = base.loc[invalida].copy()
    para_investigacao["motivo_investigacao"] = motivos.loc[invalida]
    return validos, para_investigacao


def processar_dados(df):
    """Executa a padronização e retorna dados utilizáveis e pendências."""
    padronizados = padronizar_dados(df)
    validos, pendencias = separar_para_investigacao(padronizados)
    return validos, pendencias


def salvar_resultados(
    dados_validos,
    para_investigacao,
    diretorio_processado=DIRETORIO_PROCESSADO,
    diretorio_relatorios=DIRETORIO_RELATORIOS,
):
    """Salva os dados processados e as pendências sem alterar o CSV bruto."""
    diretorio_processado = Path(diretorio_processado)
    diretorio_relatorios = Path(diretorio_relatorios)
    diretorio_processado.mkdir(parents=True, exist_ok=True)
    diretorio_relatorios.mkdir(parents=True, exist_ok=True)

    arquivo_processado = diretorio_processado / "vendas_processadas.csv"
    arquivo_pendencias = diretorio_relatorios / "inconsistencias_vendas.csv"
    dados_validos.to_csv(arquivo_processado, index=False, encoding="utf-8-sig")
    proteger_dados_para_planilha(para_investigacao).to_csv(
        arquivo_pendencias, index=False, encoding="utf-8-sig"
    )
    return arquivo_processado, arquivo_pendencias


def exibir_resumo(titulo, resumo):
    print(f"\n===== {titulo} =====")
    print(f"Registros: {resumo['registros']}")
    print(f"Duplicatas completas: {resumo['duplicatas_completas']}")
    print(f"Registros com ID repetido: {resumo['registros_com_id_repetido']}")
    print(f"Quantidades negativas: {resumo['quantidades_negativas']}")
    print(f"Células ausentes: {resumo['celulas_ausentes']}")
    if resumo["ausentes_por_coluna"]:
        print("Ausências por coluna:")
        print(pd.Series(resumo["ausentes_por_coluna"]).to_string())


if __name__ == "__main__":
    dados = carregar_dados()
    exibir_resumo("ANTES DA LIMPEZA", identificar_problemas(dados))

    padronizados = padronizar_dados(dados)
    exibir_resumo("APÓS A PADRONIZAÇÃO",
                  identificar_problemas(padronizados))
    dados_validos, para_investigacao = separar_para_investigacao(padronizados)
    print(f"\nRegistros prontos para análise: {len(dados_validos)}")
    print(f"Registros separados para investigação: {len(para_investigacao)}")
    arquivo_processado, arquivo_pendencias = salvar_resultados(
        dados_validos, para_investigacao
    )
    print(f"Base processada salva em: {arquivo_processado}")
    print(f"Relatório de inconsistências salvo em: {arquivo_pendencias}")
    if not para_investigacao.empty:
        print(para_investigacao[["id_venda", "motivo_investigacao"]].to_string(index=False))

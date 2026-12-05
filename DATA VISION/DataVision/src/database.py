# -*- coding: utf-8 -*-
"""Persistência e consultas de vendas em SQLite."""
from pathlib import Path
from contextlib import contextmanager
import json
import sqlite3
from uuid import uuid4

import pandas as pd

from .sales_analysis import BASE_DIR, preparar_vendas


CAMINHO_BANCO = BASE_DIR / "database" / "datavision.db"
COLUNAS_BANCO = (
    "id_venda",
    "data",
    "produto",
    "categoria",
    "quantidade",
    "preco_unitario",
    "custo_unitario",
    "vendedor",
    "faturamento",
    "custo_total",
    "lucro_bruto",
)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS vendas (
    id_venda TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    produto TEXT NOT NULL,
    categoria TEXT NOT NULL,
    quantidade REAL NOT NULL CHECK (quantidade > 0),
    preco_unitario REAL NOT NULL CHECK (preco_unitario >= 0),
    custo_unitario REAL NOT NULL CHECK (custo_unitario >= 0),
    vendedor TEXT NOT NULL,
    faturamento REAL NOT NULL,
    custo_total REAL NOT NULL,
    lucro_bruto REAL NOT NULL,
    atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS importacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origem TEXT NOT NULL,
    registros_recebidos INTEGER NOT NULL,
    importado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bases_dados (
    dataset_id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    custo_disponivel INTEGER NOT NULL CHECK (custo_disponivel IN (0, 1)),
    quantidade_disponivel INTEGER NOT NULL DEFAULT 1 CHECK (quantidade_disponivel IN (0, 1)),
    duplicatas_removidas INTEGER NOT NULL DEFAULT 0 CHECK (duplicatas_removidas >= 0),
    registros_recebidos INTEGER NOT NULL CHECK (registros_recebidos >= 0),
    criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS vendas_por_base (
    dataset_id TEXT NOT NULL REFERENCES bases_dados(dataset_id) ON DELETE CASCADE,
    id_venda TEXT NOT NULL,
    data TEXT NOT NULL,
    produto TEXT NOT NULL,
    categoria TEXT NOT NULL,
    quantidade REAL NOT NULL CHECK (quantidade > 0),
    preco_unitario REAL NOT NULL CHECK (preco_unitario >= 0),
    custo_unitario REAL NOT NULL CHECK (custo_unitario >= 0),
    vendedor TEXT NOT NULL,
    faturamento REAL NOT NULL,
    custo_total REAL NOT NULL,
    lucro_bruto REAL NOT NULL,
    PRIMARY KEY (dataset_id, id_venda)
);

CREATE TABLE IF NOT EXISTS pendencias_por_base (
    dataset_id TEXT NOT NULL REFERENCES bases_dados(dataset_id) ON DELETE CASCADE,
    linha INTEGER NOT NULL,
    dados_json TEXT NOT NULL,
    PRIMARY KEY (dataset_id, linha)
);

CREATE TABLE IF NOT EXISTS arquivos_originais (
    dataset_id TEXT PRIMARY KEY REFERENCES bases_dados(dataset_id) ON DELETE CASCADE,
    conteudo BLOB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_vendas_data ON vendas(data);
CREATE INDEX IF NOT EXISTS idx_vendas_categoria ON vendas(categoria);
CREATE INDEX IF NOT EXISTS idx_vendas_vendedor ON vendas(vendedor);
CREATE INDEX IF NOT EXISTS idx_vendas_base_data ON vendas_por_base(dataset_id, data);
"""


@contextmanager
def conectar(caminho=CAMINHO_BANCO):
    """Abre o banco, gerencia transação e sempre fecha a conexão."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho, timeout=30)
    conexao.execute("PRAGMA foreign_keys = ON")
    try:
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def inicializar_banco(caminho=CAMINHO_BANCO):
    """Cria as tabelas e índices sem apagar dados existentes."""
    with conectar(caminho) as conexao:
        conexao.executescript(ESQUEMA)
        colunas_bases = {
            linha[1] for linha in conexao.execute("PRAGMA table_info(bases_dados)")
        }
        if "quantidade_disponivel" not in colunas_bases:
            conexao.execute(
                "ALTER TABLE bases_dados ADD COLUMN quantidade_disponivel "
                "INTEGER NOT NULL DEFAULT 1 CHECK (quantidade_disponivel IN (0, 1))"
            )
        if "duplicatas_removidas" not in colunas_bases:
            conexao.execute(
                "ALTER TABLE bases_dados ADD COLUMN duplicatas_removidas "
                "INTEGER NOT NULL DEFAULT 0 CHECK (duplicatas_removidas >= 0)"
            )


def salvar_vendas(df, origem="DataFrame", caminho=CAMINHO_BANCO):
    """Grava vendas válidas de forma atômica e idempotente por ``id_venda``.

    Importar novamente o mesmo arquivo atualiza os registros existentes em vez
    de criar cópias. IDs repetidos no mesmo lote são rejeitados para evitar
    sobrescrever registros conflitantes sem investigação.
    """
    vendas = preparar_vendas(df)
    vendas["id_venda"] = vendas["id_venda"].astype("string").str.strip().str.upper()
    if vendas["id_venda"].isna().any() or vendas["id_venda"].astype(str).str.strip().eq("").any():
        raise ValueError("Não é possível persistir venda sem identificador.")
    for coluna in ("produto", "categoria", "vendedor"):
        ausentes = vendas[coluna].isna() | vendas[coluna].astype("string").str.strip().eq("")
        if ausentes.fillna(False).any():
            raise ValueError(f"Não é possível persistir venda com {coluna} ausente.")
    if vendas["id_venda"].duplicated().any():
        raise ValueError("O lote contém IDs repetidos; investigue antes de salvar no banco.")

    vendas = vendas.copy()
    if not vendas.empty:
        vendas["data"] = vendas["data"].dt.strftime("%Y-%m-%d")
    registros = list(vendas.loc[:, COLUNAS_BANCO].itertuples(index=False, name=None))
    inicializar_banco(caminho)

    comandos = ", ".join("?" for _ in COLUNAS_BANCO)
    colunas = ", ".join(COLUNAS_BANCO)
    atualizacoes = ", ".join(
        f"{coluna} = excluded.{coluna}"
        for coluna in COLUNAS_BANCO
        if coluna != "id_venda"
    )
    sql = (
        f"INSERT INTO vendas ({colunas}) VALUES ({comandos}) "
        f"ON CONFLICT(id_venda) DO UPDATE SET {atualizacoes}, "
        "atualizado_em = CURRENT_TIMESTAMP"
    )
    with conectar(caminho) as conexao:
        conexao.executemany(sql, registros)
        conexao.execute(
            "INSERT INTO importacoes (origem, registros_recebidos) VALUES (?, ?)",
            (str(origem), len(registros)),
        )
    return len(registros)


def consultar_vendas(
    data_inicio=None,
    data_fim=None,
    produto=None,
    categoria=None,
    vendedor=None,
    caminho=CAMINHO_BANCO,
):
    """Consulta vendas com filtros parametrizados e retorna um DataFrame."""
    condicoes = []
    parametros = []
    for coluna, operador, valor in (
        ("data", ">=", data_inicio),
        ("data", "<=", data_fim),
        ("produto", "=", produto),
        ("categoria", "=", categoria),
        ("vendedor", "=", vendedor),
    ):
        if valor is not None:
            condicoes.append(f"{coluna} {operador} ?")
            parametros.append(str(valor))

    sql = "SELECT * FROM vendas"
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY data, id_venda"

    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(f"Banco de dados não encontrado: {caminho}")
    with conectar(caminho) as conexao:
        return pd.read_sql_query(sql, conexao, params=parametros)


def consultar_importacoes(caminho=CAMINHO_BANCO):
    """Retorna o histórico de lotes gravados no banco."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise FileNotFoundError(f"Banco de dados não encontrado: {caminho}")
    with conectar(caminho) as conexao:
        return pd.read_sql_query(
            "SELECT id, origem, registros_recebidos, importado_em "
            "FROM importacoes ORDER BY id DESC",
            conexao,
        )


def salvar_base(
    df,
    nome,
    registros_recebidos=None,
    custo_disponivel=True,
    quantidade_disponivel=True,
    duplicatas_removidas=0,
    pendencias=None,
    arquivo_original=None,
    caminho=CAMINHO_BANCO,
):
    """Armazena uma base isolada, suas vendas válidas e pendências de origem."""
    vendas = pd.DataFrame(columns=COLUNAS_BANCO) if df.empty else preparar_vendas(df)
    vendas["id_venda"] = vendas["id_venda"].astype("string").str.strip().str.upper()
    if vendas["id_venda"].duplicated().any():
        raise ValueError("A base contém identificadores repetidos após a validação.")
    vendas = vendas.copy()
    if not vendas.empty:
        vendas["data"] = vendas["data"].dt.strftime("%Y-%m-%d")
    dataset_id = str(uuid4())
    recebidos = len(vendas) if registros_recebidos is None else int(registros_recebidos)
    inicializar_banco(caminho)

    with conectar(caminho) as conexao:
        conexao.execute(
            "INSERT INTO bases_dados "
            "(dataset_id, nome, custo_disponivel, quantidade_disponivel, "
            "duplicatas_removidas, registros_recebidos) VALUES (?, ?, ?, ?, ?, ?)",
            (
                dataset_id,
                str(nome),
                int(bool(custo_disponivel)),
                int(bool(quantidade_disponivel)),
                int(duplicatas_removidas),
                recebidos,
            ),
        )
        colunas = ("dataset_id", *COLUNAS_BANCO)
        comandos = ", ".join("?" for _ in colunas)
        valores = [(dataset_id, *linha) for linha in vendas.loc[:, COLUNAS_BANCO].itertuples(index=False, name=None)]
        conexao.executemany(
            f"INSERT INTO vendas_por_base ({', '.join(colunas)}) VALUES ({comandos})",
            valores,
        )
        if pendencias is not None and not pendencias.empty:
            pendencias_json = pendencias.to_json(orient="records", date_format="iso", force_ascii=False)
            for indice, registro in enumerate(json.loads(pendencias_json)):
                conexao.execute(
                    "INSERT INTO pendencias_por_base (dataset_id, linha, dados_json) VALUES (?, ?, ?)",
                    (dataset_id, indice, json.dumps(registro, ensure_ascii=False)),
                )
        if arquivo_original is not None:
            conexao.execute(
                "INSERT INTO arquivos_originais (dataset_id, conteudo) VALUES (?, ?)",
                (dataset_id, sqlite3.Binary(arquivo_original)),
            )
    return dataset_id


def consultar_bases(caminho=CAMINHO_BANCO):
    """Lista as bases disponíveis, da mais recente para a mais antiga."""
    inicializar_banco(caminho)
    with conectar(caminho) as conexao:
        return pd.read_sql_query(
            """
            SELECT b.dataset_id, b.nome, b.custo_disponivel, b.quantidade_disponivel,
                   b.duplicatas_removidas, b.registros_recebidos,
                   b.criado_em, COUNT(v.id_venda) AS registros_validos
            FROM bases_dados AS b
            LEFT JOIN vendas_por_base AS v USING (dataset_id)
            GROUP BY b.dataset_id
            ORDER BY b.criado_em DESC, b.rowid DESC
            """,
            conexao,
        )


def consultar_base(dataset_id, caminho=CAMINHO_BANCO):
    """Carrega as vendas de uma base sem misturar IDs de outros arquivos."""
    inicializar_banco(caminho)
    with conectar(caminho) as conexao:
        return pd.read_sql_query(
            """
            SELECT id_venda, data, produto, categoria, quantidade, preco_unitario,
                   custo_unitario, vendedor, faturamento, custo_total, lucro_bruto
            FROM vendas_por_base WHERE dataset_id = ? ORDER BY data, id_venda
            """,
            conexao,
            params=(str(dataset_id),),
        )


def consultar_metadados_base(dataset_id, caminho=CAMINHO_BANCO):
    """Consulta as informações de uma base sem carregar suas vendas."""
    inicializar_banco(caminho)
    with conectar(caminho) as conexao:
        return conexao.execute(
            "SELECT registros_recebidos, custo_disponivel, quantidade_disponivel "
            "FROM bases_dados WHERE dataset_id = ?",
            (str(dataset_id),),
        ).fetchone()


def consultar_pendencias_base(dataset_id, caminho=CAMINHO_BANCO):
    """Recupera registros de investigação preservados com uma base importada."""
    inicializar_banco(caminho)
    with conectar(caminho) as conexao:
        linhas = conexao.execute(
            "SELECT dados_json FROM pendencias_por_base WHERE dataset_id = ? ORDER BY linha",
            (str(dataset_id),),
        ).fetchall()
    if not linhas:
        return pd.DataFrame()
    return pd.DataFrame([json.loads(linha[0]) for linha in linhas])


def consultar_arquivo_original(dataset_id, caminho=CAMINHO_BANCO):
    """Retorna os bytes originais associados à base, quando foram armazenados."""
    inicializar_banco(caminho)
    with conectar(caminho) as conexao:
        resultado = conexao.execute(
            "SELECT conteudo FROM arquivos_originais WHERE dataset_id = ?",
            (str(dataset_id),),
        ).fetchone()
    return bytes(resultado[0]) if resultado else None


if __name__ == "__main__":
    from .sales_analysis import carregar_dados_processados

    dados = carregar_dados_processados()
    dataset_id = salvar_base(dados, nome="vendas_processadas.csv")
    quantidade = len(consultar_base(dataset_id))
    print(f"Registros gravados na base isolada: {quantidade}")
    print(f"Identificador da base: {dataset_id}")
    print(f"Banco SQLite: {CAMINHO_BANCO}")

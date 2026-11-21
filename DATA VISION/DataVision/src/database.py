# -*- coding: utf-8 -*-
"""Persistência e consultas de vendas em SQLite."""
from pathlib import Path
from contextlib import contextmanager
import sqlite3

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

CREATE INDEX IF NOT EXISTS idx_vendas_data ON vendas(data);
CREATE INDEX IF NOT EXISTS idx_vendas_categoria ON vendas(categoria);
CREATE INDEX IF NOT EXISTS idx_vendas_vendedor ON vendas(vendedor);
"""


@contextmanager
def conectar(caminho=CAMINHO_BANCO):
    """Abre o banco, gerencia transação e sempre fecha a conexão."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho, timeout=30)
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


if __name__ == "__main__":
    from .sales_analysis import carregar_dados_processados

    dados = carregar_dados_processados()
    quantidade = salvar_vendas(dados, origem="vendas_processadas.csv")
    print(f"Registros importados/atualizados: {quantidade}")
    print(f"Banco SQLite: {CAMINHO_BANCO}")
    print(f"Total armazenado: {len(consultar_vendas())}")

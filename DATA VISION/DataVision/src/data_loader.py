# -*- coding: cp1252 -*-
import pandas as pd
from pathlib import Path

# ==========================================
# DATAVISION - DATA LOADER
# Responsável pela importação dos dados CSV
# ==========================================

# Identifica o diretório principal do projeto
BASE_DIR = Path(__file__).resolve().parent.parent

# Define o caminho do arquivo CSV
ARQUIVO = BASE_DIR / "data" / "raw" / "vendas.csv"


def carregar_dados():
    """Importa os dados de vendas do arquivo CSV."""
    df = pd.read_csv(ARQUIVO)
    return df

if __name__ == "__main__":
    df = carregar_dados()

    total_vendas = df.shape[0]
    total_unidades = df["quantidade"].sum()
    preco_medio = df["preco_unitario"].mean()
    vendedores_diferentes = df["vendedor"].nunique()
    produto_mais_frequente = df["produto"].value_counts().index[0]

    print(f"Quantidade de vendas: {total_vendas}")
    print(f"Total de unidades vendidas: {total_unidades}")
    print(f"Preco medio dos produtos: R$ {preco_medio:.2f}")
    print(f"Quantidade de vendedores diferentes: {vendedores_diferentes}")
    print(f"Produto que aparece mais vezes: {produto_mais_frequente}")



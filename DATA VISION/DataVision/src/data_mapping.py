"""Mapeamento de colunas de arquivos comerciais para o esquema DataVision."""
import re
import unicodedata

import pandas as pd


ALIAS_COLUNAS = {
    "id_venda": ("id_venda", "venda", "sale_id", "id"),
    "data": ("data", "date", "data_venda", "sale_date"),
    "produto": ("produto", "product", "item"),
    "categoria": ("categoria", "category", "departamento"),
    "quantidade": ("quantidade", "quantity", "qtd", "units"),
    "preco_unitario": ("preco_unitario", "unit_price", "preco", "price"),
    "custo_unitario": ("custo_unitario", "unit_cost", "custo", "cost"),
    "vendedor": ("vendedor", "seller", "salesperson", "responsavel"),
    "faturamento": ("faturamento", "revenue", "valor_total", "total"),
}
CAMPOS_EXIBICAO = {
    "id_venda": "Identificador da venda (opcional)",
    "data": "Data da venda (obrigatória)",
    "produto": "Produto (opcional)",
    "categoria": "Categoria (opcional)",
    "quantidade": "Quantidade",
    "preco_unitario": "Preço unitário",
    "custo_unitario": "Custo unitário (opcional)",
    "vendedor": "Vendedor (opcional)",
    "faturamento": "Faturamento total (alternativa a quantidade e preço)",
}
IGNORAR_COLUNA = "— Não usar —"


def normalizar_nome(texto):
    """Normaliza nomes de colunas para sugerir correspondências sem acentos."""
    sem_acento = unicodedata.normalize("NFKD", str(texto))
    ascii_texto = sem_acento.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_texto).strip("_")


def sugerir_mapeamento(colunas):
    """Sugere campos reconhecidos por nome e deixa os demais sem associação."""
    resultado = {}
    for campo, aliases in ALIAS_COLUNAS.items():
        nomes = {normalizar_nome(alias) for alias in aliases}
        resultado[campo] = next(
            (coluna for coluna in colunas if normalizar_nome(coluna) in nomes),
            IGNORAR_COLUNA,
        )
    return resultado


def converter_numero(coluna):
    """Converte números em formato brasileiro ou internacional, incluindo moeda."""
    if pd.api.types.is_numeric_dtype(coluna):
        return pd.to_numeric(coluna, errors="coerce")

    def converter(valor):
        if pd.isna(valor):
            return float("nan")
        texto = str(valor).strip().replace("R$", "").replace("$", "")
        texto = re.sub(r"\s+", "", texto)
        if "," in texto and "." in texto:
            decimal = "," if texto.rfind(",") > texto.rfind(".") else "."
            milhares = "." if decimal == "," else ","
            texto = texto.replace(milhares, "").replace(decimal, ".")
        elif "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        elif texto.count(".") > 1 or ("." in texto and len(texto.rsplit(".", 1)[1]) == 3):
            texto = texto.replace(".", "")
        try:
            return float(texto)
        except ValueError:
            return float("nan")

    return coluna.map(converter)


def mapear_para_vendas(dados, mapeamento):
    """Converte a tabela mapeada para o contrato de vendas e informa limites.

    Faturamento pode vir diretamente ou ser calculado por quantidade × preço.
    Quando existe apenas faturamento, a quantidade técnica de uma unidade serve
    somente ao motor financeiro; ``quantidade_disponivel`` permanece falso para
    ocultar unidades e preços unitários sintéticos na interface e nos relatórios.
    """
    def coluna_ignorada(campo):
        return mapeamento.get(campo, IGNORAR_COLUNA) == IGNORAR_COLUNA
    if coluna_ignorada("data"):
        raise ValueError("Associe uma coluna à data da venda.")

    receita_disponivel = not coluna_ignorada("faturamento")
    quantidade_disponivel = not coluna_ignorada("quantidade")
    quantidade_e_preco = quantidade_disponivel and not coluna_ignorada("preco_unitario")
    if not receita_disponivel and not quantidade_e_preco:
        raise ValueError(
            "Associe o faturamento total ou associe quantidade e preço unitário."
        )

    linhas = pd.DataFrame(index=dados.index)
    if coluna_ignorada("id_venda"):
        linhas["id_venda"] = [f"IMP-{indice + 1:07d}" for indice in range(len(dados))]
    else:
        linhas["id_venda"] = dados[mapeamento["id_venda"]]
    datas = dados[mapeamento["data"]].astype("string").str.strip()
    iso = datas.str.match(r"^\d{4}-\d{2}-\d{2}(?:$|[ T])", na=False)
    linhas["data"] = pd.to_datetime(datas.where(iso), format="ISO8601", errors="coerce", utc=True)
    linhas.loc[~iso, "data"] = pd.to_datetime(
        datas.loc[~iso], format="mixed", dayfirst=True, errors="coerce", utc=True
    )
    linhas["data"] = linhas["data"].dt.tz_localize(None)

    for campo in ("produto", "categoria", "vendedor"):
        linhas[campo] = (
            dados[mapeamento[campo]] if not coluna_ignorada(campo) else "Não informado"
        )

    custo_disponivel = not coluna_ignorada("custo_unitario")
    linhas["custo_unitario"] = (
        converter_numero(dados[mapeamento["custo_unitario"]])
        if custo_disponivel else 0.0
    )

    if quantidade_e_preco:
        linhas["quantidade"] = converter_numero(dados[mapeamento["quantidade"]])
        linhas["preco_unitario"] = converter_numero(dados[mapeamento["preco_unitario"]])
    elif quantidade_disponivel:
        linhas["quantidade"] = converter_numero(dados[mapeamento["quantidade"]])
        receita = converter_numero(dados[mapeamento["faturamento"]])
        linhas["preco_unitario"] = receita / linhas["quantidade"].replace(0, float("nan"))
    else:
        linhas["quantidade"] = 1
        linhas["preco_unitario"] = converter_numero(dados[mapeamento["faturamento"]])

    return linhas, custo_disponivel, quantidade_disponivel

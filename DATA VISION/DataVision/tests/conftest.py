import pandas as pd
import pytest


@pytest.fixture
def vendas_validas():
    return pd.DataFrame(
        [
            {
                "id_venda": "V100",
                "data": "2026-01-10",
                "produto": "Notebook",
                "categoria": "Eletrônicos",
                "quantidade": 2,
                "preco_unitario": 100.0,
                "custo_unitario": 60.0,
                "vendedor": "Ana",
            },
            {
                "id_venda": "V101",
                "data": "2026-02-10",
                "produto": "Mouse",
                "categoria": "Periféricos",
                "quantidade": 3,
                "preco_unitario": 20.0,
                "custo_unitario": 10.0,
                "vendedor": "Bruno",
            },
        ]
    )

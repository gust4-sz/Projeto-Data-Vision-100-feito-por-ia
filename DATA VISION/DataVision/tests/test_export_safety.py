import pandas as pd

from src.export_safety import proteger_dados_para_planilha


def test_escapa_texto_de_formula_sem_alterar_dados_originais():
    original = pd.DataFrame(
        {
            "produto": ["=1+1", "  @SUM(A1:A2)"],
            "preco": [-12.5, 20.0],
        }
    )

    exportado = proteger_dados_para_planilha(original)

    assert exportado["produto"].tolist() == ["'=1+1", "'  @SUM(A1:A2)"]
    assert exportado["preco"].tolist() == [-12.5, 20.0]
    pd.testing.assert_frame_equal(
        original,
        pd.DataFrame(
            {
                "produto": ["=1+1", "  @SUM(A1:A2)"],
                "preco": [-12.5, 20.0],
            }
        ),
    )

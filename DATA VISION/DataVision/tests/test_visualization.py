from src.visualization import gerar_graficos


def test_gera_seis_graficos(vendas_validas, tmp_path):
    arquivos = gerar_graficos(vendas_validas, tmp_path)

    assert len(arquivos) == 6
    assert all(caminho.is_file() and caminho.stat().st_size > 0 for caminho in arquivos.values())

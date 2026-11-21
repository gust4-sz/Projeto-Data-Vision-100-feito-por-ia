import pytest

from src.database import consultar_base, consultar_vendas, salvar_vendas
from src.main import executar_pipeline


@pytest.mark.parametrize("extensao", ["csv", "xlsx"])
def test_pipeline_completo_em_destinos_isolados(vendas_validas, tmp_path, extensao):
    arquivo_entrada = tmp_path / f"entrada.{extensao}"
    diretorio_processado = tmp_path / "processado"
    diretorio_relatorios = tmp_path / "relatorios"
    caminho_banco = tmp_path / "database" / "teste.sqlite"
    if extensao == "csv":
        vendas_validas.to_csv(arquivo_entrada, index=False, encoding="utf-8-sig")
    else:
        vendas_validas.to_excel(arquivo_entrada, index=False)
    conteudo_original = arquivo_entrada.read_bytes()
    vendas_legadas = vendas_validas.copy()
    vendas_legadas["produto"] = "Cadastro legado"
    salvar_vendas(vendas_legadas, caminho=caminho_banco)

    resultado = executar_pipeline(
        arquivo_entrada,
        diretorio_processado=diretorio_processado,
        diretorio_relatorios=diretorio_relatorios,
        caminho_banco=caminho_banco,
    )

    assert resultado["registros_validos"] == 2
    assert resultado["registros_pendentes"] == 0
    assert resultado["registros_banco"] == 2
    assert resultado["arquivos_limpeza"][0].is_file()
    assert resultado["arquivos_relatorio"]["relatorio_excel"].is_file()
    assert len(resultado["arquivos_graficos"]) == 6
    assert len(consultar_base(resultado["dataset_id"], caminho=caminho_banco)) == 2
    assert consultar_vendas(caminho=caminho_banco)["produto"].tolist() == [
        "Cadastro legado",
        "Cadastro legado",
    ]
    assert arquivo_entrada.read_bytes() == conteudo_original

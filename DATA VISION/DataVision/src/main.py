# -*- coding: utf-8 -*-
"""Orquestra importação, limpeza, análise, relatórios e persistência."""
import argparse
from pathlib import Path

from .data_cleaner import (
    BASE_DIR,
    DIRETORIO_PROCESSADO,
    DIRETORIO_RELATORIOS,
    identificar_problemas,
    padronizar_dados,
    separar_para_investigacao,
    salvar_resultados,
)
from .database import CAMINHO_BANCO, salvar_base
from .data_loader import carregar_dados
from .formatting import formatar_moeda_br
from .reports import gerar_relatorio_da_analise
from .sales_analysis import analisar_vendas
from .visualization import gerar_graficos_da_analise


ARQUIVO_PADRAO = BASE_DIR / "data" / "raw" / "vendas.csv"


def executar_pipeline(
    caminho_arquivo=ARQUIVO_PADRAO,
    diretorio_processado=DIRETORIO_PROCESSADO,
    diretorio_relatorios=DIRETORIO_RELATORIOS,
    caminho_banco=CAMINHO_BANCO,
):
    """Executa o fluxo completo sem modificar o arquivo bruto de entrada."""
    caminho_arquivo = Path(caminho_arquivo)
    dados_originais = carregar_dados(caminho_arquivo)
    resumo_entrada = identificar_problemas(dados_originais)

    padronizados = padronizar_dados(dados_originais)
    dados_validos, pendencias = separar_para_investigacao(padronizados)
    arquivos_limpeza = salvar_resultados(
        dados_validos,
        pendencias,
        diretorio_processado=diretorio_processado,
        diretorio_relatorios=diretorio_relatorios,
    )

    if dados_validos.empty:
        raise ValueError(
            "Nenhuma venda válida para analisar; consulte o relatório de inconsistências."
        )

    analise = analisar_vendas(dados_validos)
    arquivos_relatorio = gerar_relatorio_da_analise(analise, diretorio_relatorios)
    arquivos_graficos = gerar_graficos_da_analise(
        analise, Path(diretorio_relatorios) / "graficos"
    )
    dataset_id = salvar_base(
        dados_validos,
        nome=caminho_arquivo.name,
        registros_recebidos=len(dados_originais),
        duplicatas_removidas=resumo_entrada["duplicatas_completas"],
        pendencias=pendencias,
        caminho=caminho_banco,
    )

    return {
        "resumo_entrada": resumo_entrada,
        "registros_validos": len(dados_validos),
        "registros_pendentes": len(pendencias),
        "indicadores": analise["indicadores"],
        "arquivos_limpeza": arquivos_limpeza,
        "arquivos_relatorio": arquivos_relatorio,
        "arquivos_graficos": arquivos_graficos,
        "registros_banco": len(dados_validos),
        "dataset_id": dataset_id,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Processa vendas da Nexus Commerce e gera análises e relatórios."
    )
    parser.add_argument(
        "arquivo",
        nargs="?",
        type=Path,
        default=ARQUIVO_PADRAO,
        help="Caminho de um CSV ou XLSX (padrão: data/raw/vendas.csv).",
    )
    argumentos = parser.parse_args()

    try:
        resultado = executar_pipeline(argumentos.arquivo)
    except (FileNotFoundError, ValueError) as erro:
        parser.error(str(erro))

    print("===== DataVision | Nexus Commerce =====")
    print(f"Registros na entrada: {resultado['resumo_entrada']['registros']}")
    print(f"Vendas válidas: {resultado['registros_validos']}")
    print(f"Pendências para investigação: {resultado['registros_pendentes']}")
    print(f"Faturamento: {formatar_moeda_br(resultado['indicadores']['faturamento_total'])}")
    print(f"Lucro bruto: {formatar_moeda_br(resultado['indicadores']['lucro_bruto'])}")
    print(f"Linhas gravadas no SQLite: {resultado['registros_banco']}")
    print(f"Base no SQLite: {resultado['dataset_id']}")
    print("Relatório Excel:", resultado["arquivos_relatorio"]["relatorio_excel"])
    print("Gráficos:", len(resultado["arquivos_graficos"]))


if __name__ == "__main__":
    main()

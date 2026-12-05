# DataVision

**DataVision** é uma plataforma local de Business Intelligence para a empresa demonstrativa **Nexus Commerce**. Ela permite importar bases CSV e Excel, mapear colunas sem programar, investigar problemas de qualidade, explorar indicadores e exportar relatórios interativos.

## Site interativo

Na pasta `DataVision`, com o ambiente Python ativo e o Node.js instalado, execute:

```bash
python -m pip install -r requirements.txt
npm ci
npm run build
python -m uvicorn src.web:app --host 127.0.0.1 --port 8000
```

Abra [DataVision no navegador](http://127.0.0.1:8000). Escolha uma base de exemplo ou importe um CSV/XLSX, confira as colunas sugeridas e confirme a importação. O painel cruza filtros de período, categoria, produto e vendedor. Os itens dos rankings também aplicam filtros. CSV e Excel contêm o recorte selecionado, e o download de inconsistências cobre a base inteira.

O site usa HTML, CSS e TypeScript na interface, Python (Starlette) para a API e o SQLite do DataVision para recuperar bases salvas, inclusive as importadas pelo Streamlit. As bases e os arquivos originais ficam no banco local ignorado pelo Git. O servidor destina-se ao uso local e não possui autenticação multiusuário. Para usar os dados e os filtros, acesse a porta `8000` servida pelo Uvicorn. O Live Server do VS Code, normalmente na porta `5500`, serve apenas os arquivos estáticos.

## Base operacional e geração contínua

A opção **Base operacional** usa um banco independente para catálogo, estoque, vendas e simulação. PostgreSQL é recomendado para operação contínua. Sem `DATAVISION_DATABASE_URL`, o DataVision usa `database/growth.sqlite3` para execução local.

```powershell
python -m pip install -r requirements.txt
python -m alembic upgrade head
npm ci
npm run build
python -m uvicorn src.web:app --host 127.0.0.1 --port 8000
```

Para usar PostgreSQL, defina `POSTGRES_PASSWORD` e execute `docker compose up -d postgres`. Configure `DATAVISION_DATABASE_URL` no ambiente da aplicação, do worker e dos comandos de manutenção antes de executar o Alembic. Veja o formato em [.env.example](.env.example). Em PowerShell, defina as variáveis com `$env:NOME = "valor"`. Se preferir usar um arquivo `.env` para o Docker Compose, carregue as variáveis Python no ambiente ou use o mecanismo de segredos da sua infraestrutura.

Configure `DATAVISION_ADMIN_TOKEN` antes de iniciar o servidor para habilitar **Gestão**. Gere um segredo local com `python -c "import secrets; print(secrets.token_urlsafe(32))"` e informe o mesmo token ao acessar a área administrativa. O agendamento começa pausado. Inicie `python -m src.growth.simulation` em outro processo e ative a automação no painel para permitir lotes recorrentes.

Use `python -m scripts.migrate_csv data/raw/vendas.csv --namespace demonstracao` para migrar a amostra explicitamente, ou importe o CSV canônico em **Gestão**. Os arquivos originais e as bases legadas continuam disponíveis. A [documentação do Growth Engine](docs/growth-engine.md) contém diagnóstico, diagrama, rotas, estratégia de migração, backup e limites. Para rodar os testes da API, instale também `requirements-dev.txt`.

## Gráficos do pipeline legado

Os gráficos abaixo foram gerados pelo pipeline com os dados de exemplo incluídos no projeto.

### Faturamento mensal

![Gráfico de faturamento mensal](docs/images/faturamento_mensal.png)

### Lucro bruto por categoria

![Gráfico de lucro por categoria](docs/images/lucro_por_categoria.png)

### Produtos mais vendidos

![Gráfico de produtos mais vendidos](docs/images/produtos_mais_vendidos.png)

### Faturamento e custos

![Comparação de faturamento e custos](docs/images/faturamento_vs_custos.png)

## Funcionalidades

- Importação de arquivos CSV e XLSX com validação das colunas obrigatórias; CSVs detectam o separador, aceitam UTF-8/CP1252 e inferem decimal/milhar nas colunas numéricas.
- Diagnóstico de ausências, duplicatas completas, IDs repetidos e quantidades negativas.
- Padronização de textos, conversão de datas e valores numéricos e preservação dos arquivos brutos.
- Sugestão e confirmação de mapeamento de colunas com suporte a números monetários brasileiros e internacionais.
- Separação de registros inválidos com o motivo para investigação.
- Cálculo de faturamento, custos, lucro bruto, margem, ticket médio, vendas e unidades.
- Identificação de produto mais vendido, categoria mais rentável e melhor vendedor.
- Gráficos de faturamento mensal, lucro por categoria, produtos, vendedores, evolução diária e comparação entre faturamento e custos.
- Exportação de dados e indicadores para CSV e geração de relatório Excel com abas temáticas.
- Dashboard multipágina com visão geral, análise de vendas, produtos, categorias, vendedores, evolução temporal, Central de Dados, relatórios e ajuda.
- Filtros, pesquisas e exportações CSV/Excel alinhados à base e ao período selecionados.
- Importação CSV/Excel com prévia e mapeamento; arquivos limitados a 50 MB, 100 mil registros, 100 colunas, 256 caracteres por cabeçalho e 2 milhões de células. XLSX tem até 100 MB descompactados, taxa de expansão máxima 100:1 e leitura XML protegida por `defusedxml`.
- Gráficos interativos Plotly; os gráficos do Streamlit servem como alternativa se a biblioteca não estiver disponível.
- Armazenamento e consulta de vendas no SQLite com chave única por base e venda, histórico de importações e pendências associadas.
- Insights descrevem resultados calculados e explicitam quando custos, quantidades ou histórico são insuficientes para uma métrica.

Os arquivos enviados são limitados a 50 MB e uma cópia original é mantida no SQLite junto à base processada. Os limites de linhas, colunas e células reduzem o consumo excessivo durante a leitura. Esta versão não gera PDF.

## Segurança

O DataVision permanece uma aplicação local de demonstração e não deve ser disponibilizado em rede ou usado com dados empresariais sensíveis antes da implementação de autenticação, autorização, auditoria e políticas de retenção. O diagnóstico e o plano incremental estão em [`docs/architecture.md`](docs/architecture.md) e o modelo de ameaças STRIDE em [`docs/threat_model.md`](docs/threat_model.md).

## Tecnologias

Python 3, Pandas, NumPy, Matplotlib, Seaborn, OpenPyXL, defusedxml, Streamlit, SQLite e Pytest.

O ambiente validado usa Python 3.14.8; as dependências diretas estão fixadas em `requirements.txt` para reproduzir essa configuração.

## Estrutura

```text
DataVision/
├── benchmarks/
│   ├── __init__.py
│   └── benchmark_analysis.py # comparação reproduzível de desempenho
├── dashboard/
│   ├── app.py               # navegação e visão geral
│   ├── shared.py            # filtros, gráficos e contexto compartilhados
│   └── pages/
│       ├── ajuda.py         # orientações de uso e indicadores
│       ├── dados.py         # importação, mapeamento e qualidade
│       ├── vendas.py        # exploração das transações
│       ├── produtos.py      # análise de produtos e categorias
│       ├── comercial.py     # comparação de vendedores
│       ├── temporal.py      # tendências e comparação de períodos
│       └── relatorios.py    # exportações CSV e Excel
├── data/
│   ├── raw/                 # vendas.csv e vendas_teste.csv
│   ├── processed/           # CSV processado, criado na execução
│   └── reports/             # CSVs, Excel e gráficos gerados
├── database/                # arquivo SQLite criado na execução
├── docs/
│   └── images/              # prévias dos gráficos para esta documentação
├── src/
│   ├── __init__.py
│   ├── main.py              # execução integrada do pipeline
│   ├── data_loader.py       # importação e validação do esquema
│   ├── data_mapping.py      # mapeamento flexível das colunas importadas
│   ├── data_cleaner.py      # diagnóstico, limpeza e triagem
│   ├── sales_analysis.py    # indicadores e agregações comerciais
│   ├── visualization.py     # gráficos Matplotlib e Seaborn
│   ├── reports.py           # exportação CSV e Excel
│   ├── formatting.py        # apresentação de valores em pt-BR
│   ├── export_safety.py     # proteção dos dados exportados
│   └── database.py          # persistência e consultas SQLite
├── tests/                   # testes Pytest
├── requirements.txt
├── .gitattributes
└── .gitignore
```

Os arquivos em `data/raw/` são entradas. O pipeline não os sobrescreve. As saídas em `data/processed/`, `data/reports/` e `database/` são recriadas localmente e ignoradas pelo Git.

## Instalação

Abra um terminal na pasta `DataVision` e crie um ambiente virtual:

```powershell
python -m venv venv
```

Ative-o no Windows e instale as dependências:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

No macOS ou Linux, use `source venv/bin/activate` para ativar o ambiente.

## Como executar

Execute o pipeline completo, usando por padrão `data/raw/vendas.csv`:

```powershell
python -m src.main
```

Para processar outro arquivo CSV ou XLSX, informe o caminho:

```powershell
python -m src.main data/raw/vendas_teste.csv
```

O pipeline grava os registros válidos em `data/processed/vendas_processadas.csv`, as pendências em `data/reports/inconsistencias_vendas.csv`, o relatório Excel e os gráficos em `data/reports/`, e as vendas no banco `database/datavision.db`.

Inicie o dashboard interativo com:

```powershell
streamlit run dashboard/app.py
```

O dashboard inicia com `vendas.csv`. Na **Visão geral**, o carregador aceita arquivos no esquema DataVision; na **Central de Dados**, importe CSV/XLSX com outras colunas, faça o mapeamento e salve bases separadas no SQLite. Registros inválidos ficam disponíveis para investigação e download.

Também é possível executar módulos individualmente:

```powershell
python -m src.data_loader
python -m src.data_cleaner
python -m src.sales_analysis
python -m src.visualization
python -m src.reports
python -m src.database
```

`data_cleaner` usa `vendas_teste.csv` por padrão para demonstrar a limpeza. O pipeline principal usa `vendas.csv`.

## Regras dos indicadores

- **Faturamento:** quantidade multiplicada pelo preço unitário.
- **Custo total:** quantidade multiplicada pelo custo unitário.
- **Lucro bruto:** faturamento menos custo total.
- **Margem:** lucro bruto dividido pelo faturamento, em percentual.
- **Ticket médio:** faturamento dividido pelo número de IDs de venda únicos.
- **Produto mais vendido:** produto com maior soma de unidades.
- **Categoria mais rentável:** categoria com maior lucro bruto.
- **Melhor vendedor:** vendedor com maior faturamento.

Registros com preço ou custo ausente/inválido, quantidade não positiva, produto ou categoria ausente, data inválida ou ID repetido são enviados para investigação. Vendedor ausente recebe o rótulo `Não Informado`. Duplicatas completas são removidas; IDs repetidos com dados diferentes não são descartados automaticamente.

## Relatórios e banco de dados

O Excel contém as abas `Indicadores`, `Mensal`, `Categorias`, `Produtos`, `Vendedores` e `Vendas`. Os CSVs são exportados em UTF-8 com BOM para facilitar a abertura em planilhas. Textos que poderiam ser interpretados como fórmulas são escapados na cópia exportada; os dados usados pelo pipeline permanecem inalterados.

O banco mantém a tabela `vendas` para importações legadas, usando `id_venda` como chave primária e atualização idempotente por lote. O pipeline e as bases importadas pela Central de Dados usam `bases_dados` e `vendas_por_base`, com chave composta por `dataset_id` e `id_venda`; as pendências ficam vinculadas ao conjunto correspondente. A Central de Dados também preserva os bytes do arquivo original no SQLite, enquanto o pipeline local mantém o arquivo de entrada em seu caminho original.

## Testes

Execute a suíte a partir da pasta do projeto:

```powershell
python -m pytest -q
```

Os testes cobrem importação CSV com vírgula ou ponto e vírgula, decimal brasileiro e decimal em ponto, UTF-8/CP1252 e XLSX, mapeamento flexível e limites de upload, validação de esquema, limpeza, cálculos comerciais, exportação CSV/Excel, gráficos, renderização de todas as páginas, upload CSV/XLSX, combinação dos filtros, estado sem resultados e erros de esquema no dashboard, persistência/consulta SQLite e execução ponta a ponta em diretórios isolados.

O workflow GitHub Actions está na raiz deste repositório e filtra alterações em `DATA VISION/DataVision/`. Ele executa a suíte e o benchmark em Linux e Windows nos eventos de push, pull request e também a cada hora, além de permitir execução manual pela aba Actions.

## Benchmark de análise

Compare o fluxo com cálculos separados ao caminho consolidado usando uma base sintética determinística:

```powershell
python -m benchmarks.benchmark_analysis --rows 50000 --repeat 5
```

O script confere se KPIs e agregações são equivalentes antes de medir e apresenta a mediana dos tempos. Na execução local de referência, 50 mil linhas levaram 0,162 s no fluxo repetido e 0,072 s na análise consolidada (redução medida de 55,7%). O resultado varia conforme máquina e ambiente.

## Dashboard em execução

Capturas feitas no Chrome com os dados fictícios de demonstração.

![Dashboard operacional com comparação de crescimento](docs/images/dashboard-operacional.png)

[Visualização em tela móvel](docs/images/dashboard-mobile.png)

Para configurar caminhos, defina `DATAVISION_DATA_DIR` para o SQLite operacional e `DATAVISION_BACKUP_DIR` para os backups. A URL explícita do banco tem precedência sobre o caminho padrão. Aplique as regras de simulação com `python -m scripts.configure_simulation simulation.example.toml`. Os eventos operacionais saem em JSON e o nível pode ser ajustado com `DATAVISION_LOG_LEVEL`.

Veja as [consultas SQL e os filtros operacionais](docs/consultas-sql.md) e as [instruções de publicação](docs/publicacao.md). O benchmark operacional pode ser executado com `python -m benchmarks.benchmark_growth 2000000` e usa uma base descartável, acima do limite operacional para fins de medição.

## Melhorias futuras

- Adotar autenticação individual para ambientes compartilhados.
- Avaliar proteção de dados em repouso, retenção e exclusão de bases importadas.
- Adicionar política de atualização de dependências e análise automatizada de segurança.

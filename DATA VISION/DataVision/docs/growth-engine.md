# Banco operacional e Growth Engine

## Diagnóstico e decisão de migração

O site Starlette serve HTML, CSS e TypeScript. A interface usa o Canvas para séries de vendas e consome o contrato de `/api/bases/{token}/analise`. CSV e XLSX passam pelos limites e pela validação do Data Loader. O processamento normaliza colunas, remove cópias exatas e sinaliza IDs em conflito ou linhas inválidas. O SQLite legado salva bases isoladas, pendências e arquivos originais. O Pandas recalcula indicadores a partir de cada recorte carregado em memória.

Esse fluxo permanece disponível no site e no Streamlit. A base **Operacional** tem armazenamento independente, agregação em SQL e paginação de itens. PostgreSQL é o banco recomendado. SQLite separado atende instalação local e testes. O contrato analítico existente foi estendido com contagem de itens, origem, cenário, indicadores operacionais e horário de atualização.

## Modelagem

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : classifica
    PRODUCTS ||--|| INVENTORY : possui
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : movimenta
    PRODUCTS ||--o{ PRICE_HISTORY : registra
    PRODUCTS ||--o{ SALE_ITEMS : vendido_em
    SELLERS ||--o{ SALES : registra
    CUSTOMERS o|--o{ SALES : compra
    SALES ||--|{ SALE_ITEMS : contem
    SALES o|--o{ INVENTORY_MOVEMENTS : origina
    SIMULATION_SETTINGS ||..o{ GENERATION_LOGS : agenda
```

- **Catálogo** registra categorias, produtos, vendedores e clientes fictícios do gerador. SKU e códigos de pessoas são únicos. Produtos são desativados, e chaves estrangeiras protegem o histórico.
- **Comercial** registra venda e itens. Cada item guarda preço, desconto, custo e nomes de exibição no momento da venda. O banco persiste valores como `BIGINT` em centavos, com validação decimal na entrada. Médias e percentuais usam Decimal antes da serialização numérica para os gráficos.
- **Estoque** tem um saldo por produto, estoque mínimo e movimentos assinados. Uma atualização condicional impede saldo negativo. Venda, itens e baixas são confirmados na mesma transação. Reenvio com a mesma referência e conteúdo retorna o ID original. Conteúdo diferente com a mesma referência retorna conflito.
- **Histórico** registra preço anterior e novo, revisões de importação por origem e SHA-256, backups do CSV e relatório de conciliação. Clientes, forma de pagamento, estoque original e preço atual desconhecidos seguem ausentes. O catálogo histórico é criado inativo, com saldo zero e preços atuais nulos. A data comercial vem do CSV, e o carimbo de criação registra a entrada no banco operacional.
- **Simulação** guarda parâmetros, sinal do agendador, próxima execução e logs por chave exclusiva. A alteração da linha de configuração serializa escritas operacionais entre processos. Um savepoint reverte o lote parcial e permite persistir sua falha. Se o processo cair antes do commit, o próximo worker pode recuperar a execução vencida. Ao voltar de uma indisponibilidade, há no máximo um lote de recuperação por horário pendente.

## Migração e reconciliação

Faça um backup antes de importar ou atualizar o banco. Migre apenas conjuntos independentes. Os arquivos `vendas.csv` e `vendas_teste.csv` têm IDs em comum e finalidades diferentes. Migre a base de qualidade em outro banco se quiser avaliá-la separadamente.

```powershell
python -m alembic upgrade head
python -m scripts.migrate_csv data/raw/vendas.csv --namespace demonstracao
```

O comando preserva o original em `backups/csv/`, valida com o carregador do projeto e compara quantidade de vendas, receita em centavos, custo em centavos e unidades entre o conjunto válido e a consulta SQL. Um desvio impede o commit. O relatório discrimina duplicatas completas e linhas rejeitadas. A combinação de origem, hash e referências históricas protege a reexecução. Um arquivo modificado com a mesma origem exige revisão. Origens distintas são consideradas independentes e não devem ser usadas para reapresentar recortes sobrepostos.

As bases que já estavam salvas no SQLite legado continuam acessíveis pelo seletor. A importação operacional usa o CSV canônico. Arquivos com mapeamento flexível e XLSX continuam na importação de bases históricas do site.

## Agendamento e cenários

O agendamento inicia desativado. A ativação, a pausa e os parâmetros são persistidos pelo painel **Gestão**. Rode o worker abaixo como processo persistente separado do servidor HTTP. Use um supervisor da infraestrutura para reiniciar o processo e observar o heartbeat.

```powershell
python -m src.growth.simulation
```

O worker verifica a agenda a cada 15 segundos e usa o mesmo banco da aplicação. Dois workers que observam a mesma janela são coordenados pela transação e pela referência estável. Um lote manual pode rodar com a automação pausada. O comando de seed é opcional e usa uma referência idempotente.

```powershell
python -m scripts.seed_database
```

Os cenários são crescimento normal, alta demanda, Black Friday, Natal, queda, lançamento, escassez, promoções e expansão. O motor usa sazonalidade, dia da semana, preço, afinidade regional e pesos de produto e vendedor. Vendas geradas só usam estoque simulado disponível. Os limites são aplicados ao catálogo, ao total de vendas, às vendas do lote e ao orçamento de operações do lote. Um mínimo configurado pode deixar de ser atingido se faltar estoque ou capacidade, e o log registra o volume efetivo. Cada venda carrega origem e cenário, exibidos na tabela e nas exportações.

## API e operação

A gestão usa o token configurado no servidor e mantido somente em memória no navegador. Cadastre categorias e vendedores, depois produtos com estoque inicial. Use os IDs exibidos na consulta de registros para registrar vendas ou repor estoque. A API de vendas aceita de um a cinquenta produtos diferentes no mesmo pedido. A interface administrativa registra um item por venda. Receita, custo e desconto usam valores em reais representados como strings decimais nas requisições de escrita.

| Recursos | Operações |
| --- | --- |
| `/api/products`, `/api/categories`, `/api/sellers` | Listar e cadastrar. Produtos e categorias têm PATCH por ID. |
| `/api/sales`, `/api/sales/{id}` | Listar, registrar e consultar itens de uma venda. |
| `/api/inventory`, `/api/inventory/movements`, `/api/price-history` | Consultar saldo, movimentos e preços. Reposição via POST em movements. |
| `/api/simulation/status`, `/api/simulation/logs` | Configuração, heartbeat, falhas, próxima execução, tempos de consulta e alertas. |
| `/api/simulation/settings`, `/api/simulation/{start,stop,run}` | PATCH de parâmetros e POST de controle. Use uma referência estável para reenviar um lote manual. |
| `/api/historical/imports` | GET de histórico, GET por ID do relatório e POST dos bytes de CSV com `name` e `namespace`. |
| `/api/analytics/{overview,products,sellers}` | Análise e rankings SQL. Filtros por `start`, `end`, `produto`, `categoria`, `vendedor` e `source`. |

As rotas de gestão exigem `Authorization: Bearer <token>`. POST e PATCH usam JSON, exceto a importação histórica, que recebe `application/octet-stream`. As listagens aceitam `page`, `limit`, `sort` e `order`. Busca por nome e filtros por produto, categoria, vendedor e atividade dependem dos campos do recurso. A integração com APIs externas pode chamar esses endpoints com referência de idempotência. O painel operacional atualiza a cada 30 segundos em aba visível, sem recarregar a página, e mantém filtros que o usuário escolheu.

## Segurança e backups

O servidor continua local e a imagem Docker publica PostgreSQL apenas no loopback. Para um ambiente compartilhado, use TLS, autenticação individual em um proxy e controle de rede antes de expor a aplicação, inclusive o dashboard e as rotas legadas. O token do protótipo corresponde a um único papel administrativo. O limite HTTP administrativo é por processo. Evite usar o proprietário do banco para executar o site e o worker. Em PostgreSQL, use papéis separados para migrações e operação. Para o papel operacional conceda conexão, uso do esquema e sequências, leitura nas tabelas e INSERT/UPDATE somente nas tabelas manipuladas pela aplicação. As revisões Alembic usam o papel de migração.

```powershell
python -m scripts.backup_growth
python -m scripts.backup_growth --every-hours 24
```

Para PostgreSQL, disponibilize `pg_dump` e `pg_restore` compatíveis no PATH. O backup PostgreSQL é publicado após a verificação do catálogo do dump. Para testar uma restauração de ponta a ponta, provisione um **banco novo de teste**, execute `pg_restore --exit-on-error --no-owner --dbname <banco_de_teste> <arquivo.dump>` e confira as contagens e os totais usando o dashboard apontado para esse banco. No SQLite, o backup usa a API de cópia consistente e executa `integrity_check`; o teste automatizado reabre a cópia e reconcilia as vendas. A retenção e a cópia para armazenamento protegido precisam ser definidas pelo operador.

## Performance e limites

Os indicadores operacionais usam agregações SQL e retornam 25 itens por página. Índices cobrem datas, origem e dimensões históricas, e a API reaproveita conexões pelo pool SQLAlchemy. O polling verifica uma revisão persistida e evita recalcular o painel quando a base permanece igual. Exportações aceitam até 50.000 linhas por recorte. O gerador limita a base a 1.000.000 vendas, com até 50 itens por venda, e controla o teto de produtos e a quantidade de operações por execução. As opções de filtros carregam os nomes distintos de uma vez. As escritas são serializadas para proteger limites e idempotência. O benchmark mede leitura SQL local com dados sintéticos. Throughput e latência de produção dependem da carga real.

```powershell
python -m benchmarks.benchmark_growth 1000 10000 100000 1000000
```

Nesta execução local em SQLite, a consulta de 1.000.000 de vendas sintéticas levou aproximadamente 15,8 s na base inteira e 4,8 s no recorte mensal. Esses tempos incluem todas as agregações do painel e o retorno de uma página. O cenário de produção em PostgreSQL requer medição com dados e índices representativos.

O teste de carga com 2.000.000 de vendas sintéticas levou 46,5 s na base inteira, 16,2 s no recorte mensal e 18,3 s com a comparação do mês ao intervalo anterior. Esse teste usa um banco descartável e excede intencionalmente o limite operacional de gravação.

## Evidências da validação

- 102 testes passaram com SQLite e PostgreSQL 17, incluindo concorrência, rollback, idempotência, autorização e integração analítica.
- A cópia SQLite e o dump PostgreSQL foram restaurados em ambientes de teste. A amostra restaurada preservou 50 vendas, 188 unidades, R$ 147.625,00 de receita e R$ 110.934,00 de custo.
- No Chrome foram verificados o token administrativo, cadastro, venda, simulação, filtro de origem, atualização do painel, ativação e pausa.

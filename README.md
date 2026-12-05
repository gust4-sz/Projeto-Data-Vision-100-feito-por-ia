
<div align="center">

# 📊 DataVision

### Business Intelligence & Data Analytics Platform

**Transformando dados em informações. Informações em decisões.**

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)

![Status](https://img.shields.io/badge/Status-Em%20Evolução-success?style=flat-square)
![AI](https://img.shields.io/badge/Development-AI%20Powered-8B5CF6?style=flat-square)
![Tests](https://img.shields.io/badge/Testing-Pytest-blue?style=flat-square)

</div>

---

## 🧠 Sobre o projeto

O **DataVision** é uma plataforma de Business Intelligence e Data Analytics desenvolvida para transformar dados comerciais em informações estratégicas, acessíveis e visualmente intuitivas.

O projeto utiliza a empresa fictícia **Nexus Commerce** como ambiente de simulação empresarial, permitindo analisar vendas, produtos, vendedores, categorias, faturamento, custos e rentabilidade.

Sua proposta é demonstrar como tecnologias de processamento, armazenamento e visualização de dados podem trabalhar de maneira integrada para apoiar a tomada de decisões.

---

## 🤖 Desenvolvimento com Inteligência Artificial

O DataVision nasceu como um experimento de desenvolvimento de software utilizando inteligência artificial como ferramenta central na construção do código.

O projeto explora a aplicação de:

- Engenharia de prompts.
- Desenvolvimento assistido por IA.
- Planejamento de sistemas.
- Engenharia de software.
- Refatoração de código.
- Engenharia de dados.
- Segurança da informação.
- Testes automatizados.
- Documentação técnica.
- Otimização de performance.

A proposta é investigar como a colaboração entre inteligência humana e inteligência artificial pode contribuir para a construção e evolução de sistemas complexos.

O direcionamento, os objetivos e as decisões do projeto são conduzidos pelo responsável pelo projeto, com suporte de ferramentas de IA.

---

## 🎯 Objetivos

- Automatizar o processamento de dados comerciais.
- Identificar inconsistências em bases de dados.
- Transformar registros brutos em indicadores estratégicos.
- Facilitar a interpretação de informações empresariais.
- Desenvolver uma arquitetura modular e evolutiva.
- Explorar conceitos de Business Intelligence.
- Aplicar boas práticas de desenvolvimento de software.

---

## 🚀 Funcionalidades

### 📥 Ingestão de dados

- Importação de arquivos CSV e XLSX.
- Validação de estrutura e colunas.
- Detecção de separadores.
- Suporte a diferentes codificações.
- Tratamento de formatos numéricos.
- Preservação dos dados originais.

### 🧹 Data Cleaning

- Identificação de dados ausentes.
- Detecção de registros duplicados.
- Validação de identificadores.
- Tratamento de valores inválidos.
- Normalização de informações.
- Separação de registros inconsistentes.

### 📈 Business Intelligence

- Faturamento total.
- Custo total.
- Lucro bruto.
- Margem de lucro.
- Ticket médio.
- Quantidade de vendas.
- Unidades comercializadas.
- Produtos mais vendidos.
- Categorias mais rentáveis.
- Ranking de vendedores.
- Evolução temporal das vendas.

### 📊 Dashboard interativo

- Interface desenvolvida com Streamlit.
- Visualização gráfica de indicadores.
- Filtros por período.
- Filtros por produto.
- Filtros por categoria.
- Filtros por vendedor.
- Upload de novas bases.
- Exportação de informações.

### 🗄️ Banco de dados

- Persistência de vendas utilizando SQLite.
- Controle de identificadores únicos.
- Atualização de registros existentes.
- Histórico de importações.
- Consultas estruturadas.
- Prevenção de duplicidades na persistência.

### 📑 Relatórios

- Exportação CSV.
- Relatórios Excel.
- Indicadores comerciais.
- Relatórios mensais.
- Análise por categoria.
- Análise por produto.
- Análise por vendedor.

---

## 🏗️ Arquitetura do sistema

```mermaid
flowchart TD
    A[CSV / XLSX] --> B[Data Loader]
    B --> C[Validação de Dados]
    C --> D[Data Cleaner]
    D --> E[Dados Processados]
    D --> F[Relatório de Inconsistências]
    E --> G[Sales Analysis]
    E --> H[(SQLite)]
    G --> I[Indicadores Comerciais]
    G --> J[Data Visualization]
    G --> K[Reports Engine]
    I --> L[Dashboard Streamlit]
    J --> L
    K --> M[CSV / Excel]
    H --> N[Persistência e Consultas]
```

O DataVision utiliza uma arquitetura modular que separa as responsabilidades de ingestão, tratamento, análise, visualização, exportação e persistência de dados.

---

## 💻 Stack tecnológica

| Tecnologia | Aplicação |
|---|---|
| Python | Linguagem principal |
| Pandas | Manipulação e análise de dados |
| NumPy | Operações numéricas |
| Streamlit | Dashboard interativo |
| Matplotlib | Visualização gráfica |
| Seaborn | Visualização estatística |
| SQLite | Persistência de dados |
| OpenPyXL | Relatórios Excel |
| Pytest | Testes automatizados |
| Git | Controle de versão |
| GitHub Actions | Integração contínua |

---

## 📂 Estrutura do projeto

```text
DataVision/
│
├── benchmarks/
│   └── benchmark_analysis.py
│
├── dashboard/
│   └── app.py
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── reports/
│
├── database/
│
├── docs/
│   └── images/
│
├── src/
│   ├── main.py
│   ├── data_loader.py
│   ├── data_cleaner.py
│   ├── sales_analysis.py
│   ├── visualization.py
│   ├── reports.py
│   ├── formatting.py
│   ├── export_safety.py
│   └── database.py
│
├── tests/
├── requirements.txt
├── .gitignore
└── .gitattributes
```

---

## ⚙️ Instalação

### 1. Clone o repositório

```bash
git clone https://github.com/gust4-sz/Projeto-Data-Vision-100-feito-por-ia.git
```

### 2. Acesse o projeto

```bash
cd "Projeto-Data-Vision-100-feito-por-ia/DATA VISION/DataVision"
```

### 3. Crie um ambiente virtual

```bash
python -m venv venv
```

### 4. Ative o ambiente virtual

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Linux ou macOS:

```bash
source venv/bin/activate
```

### 5. Instale as dependências

```bash
python -m pip install -r requirements.txt
```

---

## ▶️ Executando o DataVision

### Pipeline de processamento

```bash
python -m src.main
```

### Processamento de uma base personalizada

```bash
python -m src.main data/raw/vendas_teste.csv
```

### Dashboard interativo

```bash
streamlit run dashboard/app.py
```

Após a inicialização, acesse o endereço apresentado no terminal.

Normalmente:

```text
http://localhost:8501
```

---

## 📐 Indicadores comerciais

| Indicador | Regra de cálculo |
|---|---|
| Faturamento | Quantidade × Preço unitário |
| Custo total | Quantidade × Custo unitário |
| Lucro bruto | Faturamento − Custo total |
| Margem de lucro | Lucro bruto ÷ Faturamento × 100 |
| Ticket médio | Faturamento ÷ Vendas únicas |
| Produto mais vendido | Maior quantidade de unidades |
| Categoria mais rentável | Maior lucro bruto |
| Melhor vendedor | Maior faturamento |

---

## 🧪 Testes automatizados

O projeto utiliza Pytest para verificar o comportamento dos principais componentes do sistema.

```bash
python -m pytest -q
```

Os cenários documentados incluem:

- Importação de arquivos.
- Validação de esquemas.
- Tratamento de inconsistências.
- Cálculos comerciais.
- Persistência em banco de dados.
- Geração de gráficos.
- Exportação de relatórios.
- Filtros do dashboard.
- Execução integrada do pipeline.

---

## ⚡ Performance

O DataVision possui um módulo de benchmark destinado à avaliação de desempenho do processamento analítico.

```bash
python -m benchmarks.benchmark_analysis --rows 50000 --repeat 5
```

### Resultado de referência documentado

| Processamento | Tempo |
|---|---:|
| Fluxo com cálculos repetidos | 0,162 s |
| Análise consolidada | 0,072 s |
| Redução de tempo | 55,7% |

> Os resultados são provenientes de uma execução local de referência e podem variar conforme o hardware, o ambiente e o volume de dados.

---

## 🔐 Segurança e integridade

O projeto contempla mecanismos voltados à qualidade e integridade dos dados:

- Validação de arquivos importados.
- Preservação das bases originais.
- Identificação de inconsistências.
- Controle de duplicidades.
- Separação de registros inválidos.
- Proteção contra interpretação de fórmulas em arquivos exportados.
- Testes automatizados.

O DataVision permanece em desenvolvimento e não deve ser considerado um sistema certificado para ambientes empresariais críticos.

---

## 🔄 Integração contínua

O projeto utiliza GitHub Actions para automatizar verificações de qualidade.

O workflow documentado contempla:

- Execução de testes.
- Benchmark de desempenho.
- Verificações em Linux e Windows.
- Execuções agendadas.
- Validação de alterações no repositório.

---

## 🗺️ Roadmap

### Fase 01 — Data Engineering

- [x] Importação CSV.
- [x] Importação Excel.
- [x] Validação de dados.
- [x] Tratamento de inconsistências.
- [x] Pipeline de processamento.

### Fase 02 — Business Intelligence

- [x] Indicadores comerciais.
- [x] Análise de vendas.
- [x] Análise de produtos.
- [x] Ranking de vendedores.
- [x] Relatórios automatizados.

### Fase 03 — Data Visualization

- [x] Dashboard interativo.
- [x] Gráficos analíticos.
- [x] Filtros dinâmicos.
- [ ] Redesign profissional de UI/UX.
- [ ] Design System personalizado.
- [ ] Experiência mobile aprimorada.

### Fase 04 — Database Evolution

- [x] Persistência SQLite.
- [x] Histórico de importações.
- [ ] Cadastro contínuo de produtos.
- [ ] Modelagem relacional avançada.
- [ ] Avaliação de migração para PostgreSQL.
- [ ] Controle de estoque.

### Fase 05 — Autonomous Growth Engine

- [ ] Geração automática de produtos.
- [ ] Simulação contínua de vendas.
- [ ] Atualização automática de estoques.
- [ ] Simulação de comportamento comercial.
- [ ] Agendamento de tarefas.
- [ ] Monitoramento do crescimento da base.

### Fase 06 — Advanced Analytics

- [ ] Análise preditiva.
- [ ] Previsão de demanda.
- [ ] Detecção de anomalias.
- [ ] Machine Learning.
- [ ] API REST.
- [ ] Publicação em ambiente cloud.

---

## 🌐 Visão de futuro

O objetivo de longo prazo é transformar o DataVision em um ecossistema dinâmico de inteligência empresarial.

A plataforma deverá evoluir de uma ferramenta de análise de arquivos para um ambiente capaz de simular operações comerciais, gerar novos registros continuamente e acompanhar o comportamento de uma empresa fictícia ao longo do tempo.

```mermaid
flowchart LR
    A[Data Engineering] --> B[Business Intelligence]
    B --> C[Data Visualization]
    C --> D[Dynamic Database]
    D --> E[Autonomous Growth Engine]
    E --> F[Predictive Analytics]
```

---

## ⚠️ Aviso

O DataVision é um projeto educacional e experimental.

A Nexus Commerce é uma empresa fictícia utilizada para demonstração de conceitos de análise de dados, desenvolvimento de sistemas e Business Intelligence.

Os resultados apresentados não representam necessariamente operações comerciais reais.

---

## 👨‍💻 Desenvolvedor

**Gustavo Henrique Santana de Souza**

Estudante de Análise e Desenvolvimento de Sistemas.

Áreas de interesse:

- Engenharia de Software
- Desenvolvimento de Sistemas
- Python
- Engenharia de Dados
- Business Intelligence
- Inteligência Artificial
- Cibersegurança

[![GitHub](https://img.shields.io/badge/GitHub-gust4--sz-181717?style=for-the-badge&logo=github)](https://github.com/gust4-sz)

---

<div align="center">

### DATA VISION

**Data. Intelligence. Evolution.**

Desenvolvido com inteligência artificial, experimentação e aprendizado contínuo.

⭐ Se este projeto chamou sua atenção, considere deixar uma estrela no repositório.

</div>

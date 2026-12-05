# Arquitetura de segurança do DataVision

**Status:** diagnóstico e arquitetura inicial — Fase 1  
**Data:** 2026-11-21  
**Escopo atual:** aplicação local de demonstração, sem contas de usuário ou implantação multiempresa.

## 1. Estado observado

O projeto é uma aplicação Python/Streamlit organizada em módulos. A interface está em `dashboard/`; importação, limpeza, análise, exportação e persistência estão em `src/`; SQLite guarda bases processadas e, na Central de Dados, cópias dos arquivos importados. O fluxo integrado também grava arquivos processados, relatórios e gráficos no disco.

Controles já presentes:

- Extensões permitidas CSV/XLSX, nomes de upload normalizados, limite de 50 MB na interface e verificação do tamanho no carregador.
- Verificação de cabeçalhos vazios ou repetidos e validação do esquema.
- Limites de linhas, colunas, células, comprimento de cabeçalho, componentes ZIP e expansão de XLSX; `defusedxml` habilitado para a leitura XML do OpenPyXL.
- Queries SQLite com parâmetros e bases isoladas por `dataset_id`.
- Escape de textos que poderiam virar fórmulas nos arquivos exportados.
- Ações do GitHub Actions fixadas por SHA e permissão mínima `contents: read`.
- `.env`, segredos do Streamlit, bancos e saídas locais ignorados pelo Git.
- Dados de exemplo fictícios.

Lacunas que impedem considerar a aplicação pronta para uso multiusuário ou em rede:

- Não há autenticação, autorização, isolamento por usuário nem propriedade de bases.
- O SQLite e os arquivos locais não têm criptografia ou política de retenção/exclusão implementada.
- Uploads agora têm limites de tamanho, linhas, colunas, cabeçalhos e células; XLSX tem limite de expansão ZIP e leitura XML com `defusedxml`. Ainda é necessário avaliar esses limites para o perfil de produção e limitar retenção/acúmulo de bases.
- Erros esperados de leitura são mostrados com mensagens de validação; falhas inesperadas de upload/salvamento mostram texto genérico. Rever as demais mensagens ao adicionar autenticação e auditoria.
- Não há trilha de auditoria de ações de usuários nem alertas de segurança.
- Não há scanner de vulnerabilidades integrado ao CI; `pip check` verifica dependências incompatíveis, não CVEs.

## 2. Arquitetura atual e fluxo de dados

```mermaid
flowchart LR
    U[Usuário / navegador] -->|CSV ou XLSX| UI[Streamlit: dashboard/]
    UI --> L[Importação e mapeamento: src/data_loader.py / data_mapping.py]
    L --> C[Limpeza e validação: src/data_cleaner.py]
    C --> A[Análise: src/sales_analysis.py]
    A --> V[Visualização e relatórios]
    C --> DB[(SQLite: bases, vendas, pendências e originais)]
    V --> F[(Arquivos locais: processados e relatórios)]
    V -->|download CSV/XLSX| U
    CI[GitHub Actions] -->|instala dependências e executa testes| SRC[Código e dependências]
```

### Limites de confiança

1. **Navegador → aplicação:** filtros e uploads são entradas não confiáveis. A validação no navegador não substitui validação no servidor.
2. **Arquivo recebido → parsers:** conteúdo CSV/XLSX pode estar malformado, ser grande ou explorar consumo excessivo de CPU/memória.
3. **Aplicação → persistência local:** SQLite e diretórios são acessíveis à conta do sistema operacional que executa o DataVision. Atualmente não há autorização por usuário dentro da aplicação.
4. **Aplicação → planilha baixada:** o conteúdo exportado pode ser aberto em programas que interpretam fórmulas; a cópia exportada precisa continuar protegida.
5. **Repositório/CI → dependências:** instalação de pacotes e ações de CI são parte da cadeia de fornecimento do software.

## 3. Arquitetura-alvo incremental

Preservar os módulos atuais e separar responsabilidades por serviços, sem uma reescrita ampla:

| Camada | Responsabilidade | Local sugerido |
| --- | --- | --- |
| Interface | Navegação, apresentação e estado visual; não decide permissões por conta própria | `dashboard/` |
| Aplicação | Casos de uso: importar base, analisar, exportar, administrar usuários | `src/` ou `src/services/` conforme a evolução |
| Segurança | Autenticação, autorização, política de senhas, validação de arquivo e auditoria | `security/`, introduzido junto com cada funcionalidade |
| Persistência | Consultas parametrizadas, transações, integridade e migrações | `src/database.py` inicialmente; separar repositórios quando necessário |
| Armazenamento | Base de dados, originais, quarentena e relatórios com política de acesso/retensão | diretórios e SQLite, protegidos pelo sistema operacional |
| Verificação | Testes, análise estática e dependências | `tests/` e `.github/workflows/` |

### Decisões e limites

- Manter a aplicação em **modo local de demonstração** até autenticação, autorização, gestão de sessão, auditoria e configuração de implantação estarem implementadas e testadas.
- Toda regra de autorização deverá ser aplicada nos serviços de aplicação; esconder controles na interface não será considerado controle de acesso.
- Planejar `dataset_id` e usuário proprietário para o isolamento futuro. Hoje, bases no mesmo SQLite não têm escopo de usuário.
- Aplicar Argon2id apenas na etapa de autenticação, com biblioteca mantida e parâmetros documentados; nunca criar algoritmo próprio nem armazenar senha em texto puro.
- Introduzir migrações versionadas antes de alterar o esquema para usuários, papéis e eventos de auditoria.
- Tratar backup, retenção e exclusão como casos de uso auditáveis; não presumir que apagar o registro lógico apague cópias e backups.
- Avaliar implantação atrás de TLS e autenticação apropriada antes de abrir acesso pela rede. Esta arquitetura ainda não define um provedor de identidade ou implantação de produção.

## 4. Sequência de evolução

1. **Fase 1 — Diagnóstico e arquitetura:** inventário, limites de confiança e STRIDE; documentado aqui e em `threat_model.md`.
2. **Fase 2 — Fundamentos:** configuração/segredos, mensagens de erro, validação robusta e limites de recursos para arquivos.
3. **Fase 3 — Autenticação:** cadastro administrativo controlado, Argon2id, login/logout, limitação de tentativas e expiração de sessão.
4. **Fase 4 — Autorização:** papéis e permissões aplicados no backend, incluindo acesso por base.
5. **Fase 5 — Persistência:** migrações, restrições, backup e recuperação, retenção e acesso aos dados.
6. **Fase 6 — Auditoria:** eventos estruturados, proteção de dados sensíveis e consulta restrita.
7. **Fase 7 — BI protegido:** aplicar permissões nas páginas, bases, filtros e exportações.
8. **Fase 8 — Verificação:** testes negativos, scanners de código/dependências e DAST apenas contra instância local autorizada.
9. **Fase 9 — Documentação/publicação:** guia de operação, política de segurança, threat model revisto e evidências reproduzíveis.

## 5. Referências

- [OWASP Top 10:2025](https://top10.owasp.org/2025/): referência de conscientização para riscos web, incluindo controle de acesso, configuração, cadeia de fornecimento, autenticação e tratamento de exceções.
- [OWASP ASVS 5.0](https://asvs.owasp.org/): base verificável para requisitos e testes de segurança de aplicações.
- [OpenPyXL — Security](https://openpyxl.readthedocs.io/en/stable/#security): recomenda instalar `defusedxml` para mitigar ataques de expansão XML.
- [STRIDE](threat_model.md): classificação de ameaças adotada no modelo do DataVision.

Esta arquitetura é um plano de evolução e não uma declaração de conformidade, certificação ou invulnerabilidade.

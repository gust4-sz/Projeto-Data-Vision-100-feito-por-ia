# Threat Model — DataVision

**Status:** primeira versão — Fase 1 (diagnóstico)  
**Data:** 2026-11-21  
**Método:** STRIDE, com priorização qualitativa para a aplicação atual.

## 1. Escopo e premissas

O modelo cobre o DataVision existente: Streamlit local, processamento em Python/Pandas, importação CSV/XLSX, SQLite, arquivos de saída e workflow GitHub Actions. O cenário atual é um operador local confiável usando dados fictícios. A aplicação **não implementa identidade, papéis ou separação entre usuários**; portanto, uso multiusuário, rede pública e dados empresariais reais estão fora do limite de segurança atual.

As classificações abaixo são hipóteses para orientar implementação. Probabilidade e impacto precisam ser revistas quando o modelo de implantação e os dados tratados forem definidos.

## 2. Ativos

| Ativo | Valor a proteger | Observação atual |
| --- | --- | --- |
| Arquivos recebidos | Confidencialidade, integridade e disponibilidade | Cópia original é armazenada no SQLite pela Central de Dados |
| Vendas tratadas e pendências | Confidencialidade e integridade | Bases separadas por `dataset_id`, mas sem proprietário/permissão de usuário |
| SQLite e arquivos de saída | Integridade, disponibilidade e controle de acesso | Proteção depende principalmente da conta e permissões do sistema operacional |
| Relatórios exportados | Confidencialidade e integridade | Escape de fórmulas implementado; autorização de exportação inexistente |
| Código, workflow e dependências | Integridade e disponibilidade | Ações CI fixadas por SHA; auditoria automatizada de dependências ainda não configurada |
| Credenciais futuras | Confidencialidade | Não há autenticação ou segredo de aplicação implementado atualmente |
| Histórico de atividades futuro | Integridade, confidencialidade e não repúdio operacional | Não há trilha de auditoria de usuário hoje |

## 3. Atores e capacidades

- **Operador local:** seleciona arquivos, filtros e exportações; possui acesso à conta do sistema operacional em que a aplicação roda.
- **Usuário não autenticado:** ator futuro se o serviço for aberto pela rede. Hoje não existe barreira de autenticação da aplicação.
- **Autor de arquivo malicioso:** pode fornecer CSV/XLSX malformado ou construído para elevar consumo de memória/CPU ou explorar parsers.
- **Ator com acesso à máquina:** pode ler ou alterar arquivos e o banco com os privilégios do processo/conta do sistema operacional.
- **Ator da cadeia de fornecimento:** poderia tentar comprometer dependências, ações de CI ou o repositório.

## 4. Entradas e superfícies de ataque

1. Upload na Visão Geral e na Central de Dados.
2. Campos de mapeamento, datas e filtros do dashboard.
3. Dados importados gravados em SQLite e diretórios de saída.
4. CSV/XLSX baixados, posteriormente abertos por software de terceiros.
5. Dependências Python e ações utilizadas no workflow de CI.
6. Eventual autenticação, administração de usuários e consulta de auditoria, ainda não implementadas.

## 5. Limites de confiança

- Navegador e conteúdo de upload são não confiáveis.
- Parsers e transformações são fronteira entre conteúdo externo e memória/processo da aplicação.
- SQLite e sistema de arquivos formam fronteira de persistência local; não há fronteira de tenant/usuário na aplicação.
- Downloads atravessam a fronteira para planilhas externas.
- CI recebe código e resolve dependências; alterações no workflow podem mudar o que é executado.

## 6. Registro STRIDE e prioridade

Escala: probabilidade e impacto de 1 (baixo) a 5 (alto). Prioridade qualitativa: **Alta** requer ação antes de rede/multiusuário; **Média** requer controle ou monitoramento na evolução; **Baixa** permanece acompanhada. Não é um cálculo de risco certificado.

| STRIDE / cenário | Ativo e impacto possível | Prob. | Impacto | Prioridade | Controles atuais | Ação planejada |
| --- | --- | ---: | ---: | --- | --- | --- |
| **Spoofing:** alguém se passar por usuário após login ser introduzido | Credenciais, relatórios e dados | 3 | 5 | Alta antes de rede | Nenhum login ainda | Argon2id, política de login, limitação de tentativas, sessão e testes de autenticação |
| **Tampering:** arquivo ou registro alterado antes/depois do processamento | Integridade de análises e histórico | 3 | 4 | Média | Validação de esquema; transações SQLite; bases isoladas por ID | Controle de proprietário, integridade do original, backup e eventos auditáveis |
| **Repudiation:** não conseguir atribuir importação, exportação ou mudança a um usuário | Investigação e responsabilização | 4 | 3 | Média | Histórico de importações limitado; sem autoria uniforme | Trilha estruturada com usuário, ação, recurso, horário e resultado, sem segredos |
| **Information Disclosure:** visitante de rede ou usuário indevido acessar base, pendência ou relatório | Confidencialidade comercial/pessoal | 4 | 5 | Alta antes de rede | App é local; OS controla arquivos; sem ACL dentro da aplicação | Manter fora da rede até authn/authz; autorização no serviço e isolamento por base |
| **Information Disclosure:** exceção ou log revelar caminho/dados internos | Metadados e informações de operação | 3 | 3 | Média | Falhas inesperadas de importação/salvamento mostram mensagem genérica; erros esperados têm mensagens de validação | Revisar os demais módulos e definir logging estruturado que não armazene dados sensíveis |
| **Denial of Service:** XLSX compactado ou CSV grande consumir memória/CPU | Disponibilidade da aplicação | 4 | 4 | Média, reavaliar antes de rede | Limite de 50 MB, 100 mil registros, 100 colunas, 256 caracteres por cabeçalho e 2 milhões de células; expansão XLSX limitada a 100 MB e taxa 100:1; XML protegido com `defusedxml` | Testar carga nos limites, acompanhar memória/tempo e definir cotas para armazenamento acumulado |
| **Elevation of Privilege:** interface esconder ação, mas serviço permitir chamada indevida | Dados e administração | 4 | 5 | Alta antes de multiusuário | Sem papéis nem usuários; não há controle de acesso | RBAC no backend; testes negativos em cada caso de uso e por recurso/base |
| **Tampering / Injection:** valor importado ou filtro manipular query ou exportação | Banco e software de planilha | 2 | 4 | Média | Queries parametrizadas; escape de fórmula na exportação | Testes adversariais de SQL/fórmula e revisão para caracteres de controle/Unicode |
| **Software supply chain:** pacote ou action comprometido introduzir código | Código e ambiente de CI | 2 | 5 | Média | Dependências diretas fixadas; actions por SHA; token somente leitura | `pip-audit`, scanner estático e monitoramento de dependências no CI |
| **Mishandling of exceptional conditions:** erro parcial deixar estado inconsistente ou expor detalhes | Integridade, disponibilidade e confidencialidade | 3 | 4 | Média | Transações com rollback em `database.py`; validações e testes funcionais | Testar falhas durante importação/exportação; padronizar erros e logging sem dados sensíveis |

## 7. Controles prioritários

### Antes de disponibilizar na rede

- Implementar autenticação, expiração/encerramento de sessão e limitação de tentativas.
- Criar autorização no backend para cada operação e recurso, com escopo por base.
- Definir TLS, configuração de implantação e gerenciamento de segredo fora do código.
- Rever mensagens de erro, logging e permissões dos arquivos/banco.
- Definir retenção, exclusão e backup dos originais e derivados.

### Para uploads

- Manter allowlist de extensões e validar conteúdo/esquema.
- Manter limites de linhas, colunas, células e descompressão; validar os valores contra o ambiente de implantação e testar arquivos malformados nos limites.
- Garantir que nenhum arquivo recebido seja executado.
- Testar formatos inválidos, cabeçalhos repetidos, conteúdo vazio e arquivos que excedam cada limite.
- Evitar persistir originais além da finalidade e prazo definidos.

### Para exportação e banco

- Manter parâmetros em todas as queries construídas com filtros.
- Escapar conteúdos exportados sem alterar os dados usados na análise.
- Restringir exportação pela autorização do usuário e pelo escopo da base.
- Testar concorrência, rollback, integridade e restauração de backup antes de depender do banco em produção.

## 8. Critérios para revisar o modelo

Revisar este documento quando ocorrer qualquer um destes eventos:

- Adição de login, usuário, papel ou permissão.
- Acesso remoto ou implantação em servidor.
- Uso de dados reais ou pessoais.
- Mudança de armazenamento, parser, exportação ou provedor de identidade.
- Novo alerta de scanner ou incidente encontrado.

Uma revisão futura deve registrar o risco residual e a evidência de teste. Este threat model não constitui pentest, avaliação jurídica da LGPD, certificação OWASP ou garantia de ausência de vulnerabilidades.

## 9. Referências

- [OWASP Top 10:2025](https://top10.owasp.org/2025/)
- [OWASP ASVS 5.0](https://asvs.owasp.org/)
- [OWASP Threat Dragon e modelagem por diagramas de fluxo](https://devguide.owasp.org/en/04-design/01-threat-modeling/03-threat-dragon/)
- [Arquitetura de segurança do DataVision](architecture.md)

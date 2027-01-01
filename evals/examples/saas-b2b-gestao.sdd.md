## 1. Visão Geral
Gestão multiempresa para escritórios, versão 1.0 do documento, autor FormalizeAI. Sistema que resolve
o problema de cada empresa cliente usa planilha própria, sem isolamento de dados.

## 2. Objetivos de Negócio
Reduzir o tempo de implantação em 50%. KPI principal: empresas ativas por mês, meta de 100 no primeiro semestre.

## 3. Stakeholders
Administrador da plataforma, gestor da empresa e usuário final. Perfis de acesso (RBAC): admin, gestor e usuário, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Isolamento | Empresa vê só os próprios dados | Alta | Dado de outra empresa inacessível | "cada empresa precisa enxergar só os dados dela" |
| RF02 | Convite | Gestor convida usuários | Alta | Convite aceito cria acesso | "o gestor convida os usuários da equipe dele" |
| RF03 | Desativação | Desativar usuário desligado | Alta | Usuário desativado não entra | "preciso desativar usuário que saiu da empresa" |
| RF04 | Painel de uso | Uso por empresa no painel | Média | Uso visível por empresa | "quero um painel com o uso de cada empresa" |
| RF05 | Exportação | Exportar dados da empresa | Baixa | Arquivo gerado sob demanda | *(Sugestão do Arquiteto)* |

## 5. Requisitos Não Funcionais
| Categoria | Descrição | Métrica Alvo |
|---|---|---|
| Performance | Resposta da API | p95 abaixo de 300 ms |
| Segurança | Criptografia e OWASP | 100% das senhas com hash |
| Disponibilidade | Uptime comercial | 99,5% ao mês |
| Escalabilidade | Uso simultâneo | 1000 usuários |
| Usabilidade | Uso pelo celular | menos de 2 minutos |

## 6. Arquitetura
Monolito modular em Python/Flask com PostgreSQL, padrão MVC com justificativa
de simplicidade operacional para time pequeno.
```mermaid
flowchart TD
  Cliente --> API[API Flask]
  API --> DB[(PostgreSQL)]
```

## 7. Modelo de Dados
```mermaid
erDiagram
  EMPRESA ||--o{ USUARIO : possui
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| empresas | id | INTEGER | Identificador | PK |
| empresas | nome | VARCHAR(120) | Nome | Unique |
| usuarios | empresa_id | INTEGER | Registro relacionado | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/empresas e
POST /v1/usuarios, com header Authorization: Bearer <token>.
Request:
```json
{"empresa_id": 1, "email": "pessoa@exemplo.com"}
```
Response de sucesso (201):
```json
{"id": 10, "status": "convidado"}
```
Response de erro (409, usuário já existe na empresa):
```json
{"erro": "usuario_existente"}
```
```mermaid
sequenceDiagram
  Cliente->>API: POST /v1/usuarios
  API-->>Cliente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/usuarios exige papel
gestor/admin; GET /v1/empresas exige usuário autenticado.

## 10. Observabilidade
Logs estruturados em JSON com níveis, métricas de negócio e infraestrutura
via Prometheus e tracing distribuído entre serviços.

## 11. Deploy
Pipeline CI/CD com GitHub Actions; ambientes dev, staging e produção.
A aplicação Python/Flask roda em container atrás do load balancer, com
PostgreSQL gerenciado e Redis para cache.
```mermaid
flowchart TD
  LB[Load Balancer] --> App[Instância da app]
  App --> DB[(PostgreSQL)]
  App --> Redis[(Redis)]
```

## 12. ADRs
ADR-001 Monolito modular. Contexto: time pequeno. Decisão: monolito modular.
Consequências: deploy simples, escala vertical limitada.
ADR-002 PostgreSQL único. Contexto: consistência dos dados. Decisão:
PostgreSQL como fonte da verdade. Consequências: menos peças, gargalo futuro.

## 13. Testes
Pirâmide: unitários nas regras, integração API+banco e E2E do fluxo principal,
com pytest e Cypress; cobertura das regras críticas acima de 80%.
Cobertura por requisito: RF01, RF02, RF03, RF04, RF05. Endpoints testados:
GET /v1/empresas e POST /v1/usuarios (sucesso, erro e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Vazamento entre empresas | Baixa | Alto | Filtro por empresa em toda consulta |
| Usuário desligado com acesso | Média | Alto | Desativação imediata e revogação |
| Crescimento sem limite de uso | Média | Médio | Cotas por empresa monitoradas |

## 15. Roadmap
MVP v1.0: RF01, RF02, RF03, RF04, RF05. Versões futuras: v1.1 papéis personalizados, 2.0 relatórios consolidados.

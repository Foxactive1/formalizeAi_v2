## 1. Visão Geral
Controle de entregas urbanas, versão 1.0 do documento, autor FormalizeAI. Sistema que resolve
o problema de entregas controladas por planilha, sem saber onde cada encomenda está.

## 2. Objetivos de Negócio
Reduzir entregas atrasadas em 25%. KPI principal: entregas no prazo por semana, meta de 95% no primeiro trimestre.

## 3. Stakeholders
Gestor de frota, motorista e cliente. Perfis de acesso (RBAC): admin, motorista e cliente, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Cadastro de entrega | Cadastrar entrega com prazo | Alta | Entrega aparece na rota | "preciso cadastrar cada entrega com endereço e prazo" |
| RF02 | Confirmação | Motorista confirma a entrega | Alta | Confirmação com horário registrado | "o motorista tem que confirmar a entrega na hora" |
| RF03 | Atrasos | Listar entregas atrasadas | Alta | Atrasada destacada no painel | "quero saber quais entregas estão atrasadas" |
| RF04 | Acesso do motorista | Motorista vê só as suas entregas | Média | Entrega de outro motorista oculta | "cada motorista só pode ver as entregas dele" |
| RF05 | Rota sugerida | Ordenar entregas por proximidade | Baixa | Rota ordenada por distância | *(Sugestão do Arquiteto)* |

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
  MOTORISTA ||--o{ ENTREGA : realiza
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| motoristas | id | INTEGER | Identificador | PK |
| motoristas | nome | VARCHAR(120) | Nome | Unique |
| entregas | motorista_id | INTEGER | Registro relacionado | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/entregas e
POST /v1/entregas, com header Authorization: Bearer <token>.
Request:
```json
{"motorista_id": 1, "endereco": "Rua Exemplo, 100"}
```
Response de sucesso (201):
```json
{"id": 10, "status": "em_rota"}
```
Response de erro (422, endereço incompleto):
```json
{"erro": "endereco_incompleto"}
```
```mermaid
sequenceDiagram
  Cliente->>API: POST /v1/entregas
  API-->>Cliente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/entregas exige papel
gestor/admin; GET /v1/entregas exige usuário autenticado.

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
GET /v1/entregas e POST /v1/entregas (sucesso, erro e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Entrega confirmada sem prova | Média | Alto | Foto e assinatura na confirmação |
| Endereço errado | Alta | Médio | Validação de endereço no cadastro |
| Motorista sem sinal | Média | Médio | Fila offline com sincronização |

## 15. Roadmap
MVP v1.0: RF01, RF02, RF03, RF04, RF05. Versões futuras: v1.1 janela de entrega escolhida, 2.0 otimização de rotas.

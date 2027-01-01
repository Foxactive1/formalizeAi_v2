## 1. Visão Geral
Loja online de bairro, versão 1.0 do documento, autor FormalizeAI. Sistema que resolve
o problema de vendas só pelo balcão, sem catálogo online nem controle de pedidos.

## 2. Objetivos de Negócio
Aumentar pedidos online em 40%. KPI principal: pedidos confirmados por semana, meta de 300 no primeiro trimestre.

## 3. Stakeholders
Dono da loja, atendente e cliente. Perfis de acesso (RBAC): admin, atendente e cliente, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Catálogo | Listar produtos com preço | Alta | Preço igual ao da loja | "o cliente precisa ver o catálogo com preço atualizado" |
| RF02 | Estoque | Bloquear venda sem estoque | Alta | Item esgotado não entra no pedido | "não posso vender produto sem estoque" |
| RF03 | Pedido | Criar pedido de compra | Alta | Pedido confirmado com número | "quero vender pelo site sem depender só do balcão" |
| RF04 | Acompanhamento | Acompanhar status do pedido | Média | Status visível ao cliente | "preciso acompanhar cada pedido até a entrega" |
| RF05 | Cupom | Cupom de desconto | Baixa | Desconto aplicado no total | *(Sugestão do Arquiteto)* |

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
  PRODUTO ||--o{ PEDIDO : contem
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| produtos | id | INTEGER | Identificador | PK |
| produtos | nome | VARCHAR(120) | Nome | Unique |
| pedidos | produto_id | INTEGER | Registro relacionado | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/produtos e
POST /v1/pedidos, com header Authorization: Bearer <token>.
Request:
```json
{"produto_id": 1, "quantidade": 2}
```
Response de sucesso (201):
```json
{"id": 10, "status": "confirmado"}
```
Response de erro (409, produto sem estoque):
```json
{"erro": "sem_estoque"}
```
```mermaid
sequenceDiagram
  Cliente->>API: POST /v1/pedidos
  API-->>Cliente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/pedidos exige papel
gestor/admin; GET /v1/produtos exige usuário autenticado.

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
GET /v1/produtos e POST /v1/pedidos (sucesso, erro e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Venda sem estoque | Média | Alto | Reserva transacional do item |
| Preço divergente do balcão | Baixa | Médio | Fonte única de preço |
| Fraude em pedido | Baixa | Alto | Confirmação manual acima do limite |

## 15. Roadmap
MVP v1.0: RF01, RF02, RF03, RF04, RF05. Versões futuras: v1.1 retirada na loja, 2.0 relatórios de venda.

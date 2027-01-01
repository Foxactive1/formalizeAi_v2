## 1. Visão Geral
Agendamento de clínica pequena, versão 1.0 do documento, autor FormalizeAI. Sistema que resolve
o problema de agenda em papel, com faltas frequentes e conflito de horários.

## 2. Objetivos de Negócio
Reduzir faltas em 30%. KPI principal: consultas confirmadas por semana, meta de 500 no primeiro trimestre.

## 3. Stakeholders
Dono da clínica, recepção e paciente. Perfis de acesso (RBAC): admin, recepção e paciente, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Login | Autenticar a recepção | Alta | Token válido em até 1s | "a recepção precisa entrar com login próprio" |
| RF02 | Agenda | Publicar horários livres | Alta | Horário visível ao paciente | "preciso publicar os horários livres dos médicos" |
| RF03 | Reserva | Agendar consulta | Alta | Conflito é recusado | "não pode agendar dois pacientes no mesmo horário" |
| RF04 | Lembrete | Lembrar o paciente | Média | Lembrete 24h antes | "quero lembrar o paciente um dia antes" |
| RF05 | Fila de espera | Lista de espera por vaga | Baixa | Paciente chamado ao liberar vaga | *(Sugestão do Arquiteto)* |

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
  PACIENTE ||--o{ CONSULTA : agenda
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| pacientes | id | INTEGER | Identificador | PK |
| pacientes | nome | VARCHAR(120) | Nome | Unique |
| consultas | paciente_id | INTEGER | Registro relacionado | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/consultas e
POST /v1/consultas, com header Authorization: Bearer <token>.
Request:
```json
{"paciente_id": 1, "horario": "2027-01-05T09:00"}
```
Response de sucesso (201):
```json
{"id": 10, "status": "confirmada"}
```
Response de erro (409, horário ocupado):
```json
{"erro": "horario_ocupado"}
```
```mermaid
sequenceDiagram
  Cliente->>API: POST /v1/consultas
  API-->>Cliente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/consultas exige papel
gestor/admin; GET /v1/consultas exige usuário autenticado.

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
GET /v1/consultas e POST /v1/consultas (sucesso, erro e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Conflito de horário | Média | Alto | Trava transacional na reserva |
| Falta do paciente | Alta | Médio | Lembrete e confirmação prévia |
| Vazamento de dados de saúde | Baixa | Alto | Minimização e auditoria de acesso |

## 15. Roadmap
MVP v1.0: RF01, RF02, RF03, RF04, RF05. Versões futuras: v1.1 pagamento antecipado, 2.0 relatórios de ocupação.

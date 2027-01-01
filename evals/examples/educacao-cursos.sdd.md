## 1. Visão Geral
Plataforma de cursos livres, versão 1.0 do documento, autor FormalizeAI. Sistema que resolve
o problema de inscrições por formulário solto, sem controle de turma nem de presença.

## 2. Objetivos de Negócio
Aumentar matrículas confirmadas em 35%. KPI principal: matrículas por turma, meta de 80% de ocupação.

## 3. Stakeholders
Coordenador, professor e aluno. Perfis de acesso (RBAC): admin, professor e aluno, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Matrícula | Aluno se matricula num curso | Alta | Matrícula confirmada com vaga | "o aluno precisa se matricular num curso pelo site" |
| RF02 | Vagas | Limitar vagas por turma | Alta | Turma cheia recusa matrícula | "cada turma tem limite de vagas" |
| RF03 | Presença | Registrar presença na aula | Média | Presença salva por aluno | "quero registrar a presença em cada aula" |
| RF04 | Turmas do professor | Professor vê só as suas turmas | Média | Turma de outro professor oculta | "o professor só pode ver as turmas dele" |
| RF05 | Certificado | Emitir certificado de conclusão | Baixa | Certificado gerado ao concluir | *(Sugestão do Arquiteto)* |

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
  ALUNO ||--o{ CURSO : matricula-se
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| alunos | id | INTEGER | Identificador | PK |
| alunos | nome | VARCHAR(120) | Nome | Unique |
| cursos | aluno_id | INTEGER | Registro relacionado | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/cursos e
POST /v1/matriculas, com header Authorization: Bearer <token>.
Request:
```json
{"aluno_id": 1, "curso_id": 2}
```
Response de sucesso (201):
```json
{"id": 10, "status": "matriculado"}
```
Response de erro (409, turma sem vagas):
```json
{"erro": "sem_vagas"}
```
```mermaid
sequenceDiagram
  Cliente->>API: POST /v1/matriculas
  API-->>Cliente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/matriculas exige papel
gestor/admin; GET /v1/cursos exige usuário autenticado.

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
GET /v1/cursos e POST /v1/matriculas (sucesso, erro e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Matrícula além das vagas | Média | Alto | Contagem transacional de vagas |
| Presença lançada errada | Baixa | Médio | Correção com registro de auditoria |
| Evasão de alunos | Alta | Médio | Alerta de faltas seguidas |

## 15. Roadmap
MVP v1.0: RF01, RF02, RF03, RF04, RF05. Versões futuras: v1.1 material de apoio por aula, 2.0 trilhas de aprendizagem.

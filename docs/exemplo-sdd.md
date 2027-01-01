# Exemplo de saída — SDD fictício

> **Exemplo totalmente fictício**, escrito para demonstrar o formato real de saída do
> FormalizeAI: as 15 seções obrigatórias validadas pelo `Validator` e o score heurístico
> do `Scorer` (0–18, threshold de aprovação 12). Pelas regras heurísticas atuais
> (seções críticas + profundidade técnica + bônus de diagrama/JSON/tabela), este documento
> atinge **18/18**. Nenhum dado real de cliente ou projeto foi usado.

Projeto fictício: **AgendaFácil** — agendamento online para clínicas pequenas.
Na tabela de RFs, a coluna **Origem** mostra a rastreabilidade: citação (fictícia,
neste exemplo) da fala do usuário ou o marcador *(Sugestão do Arquiteto)* — aqui,
4 RFs vieram do usuário e 1 é sugestão declarada.

## 1. Visão Geral
AgendaFácil permite que clínicas com 1–10 profissionais publiquem horários, recebam
agendamentos de pacientes e enviem lembretes automáticos, reduzindo faltas e ligações
para a recepção. Versão inicial v1.0, monolito modular em Python/Flask.

## 2. Objetivos de Negócio
- Reduzir faltas (no-show) em 30% com lembretes.
- Diminuir o tempo de recepção gasto ao telefone.
- Métrica norte: agendamentos confirmados por semana por clínica ativa.

## 3. Stakeholders
| Papel | Interesse |
|---|---|
| Dono da clínica | ocupação da agenda e receita |
| Recepção | menos ligações, agenda confiável |
| Paciente | agendar em menos de 2 minutos |
| Equipe de desenvolvimento | escopo pequeno e operável |

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Cadastro da clínica | Clínica cadastra profissionais, serviços e janelas de horário | Alta | Horários publicados aparecem para o paciente | "preciso cadastrar meus profissionais e os horários de cada um" |
| RF02 | Agendamento público | Paciente consulta horários livres e agenda sem criar conta, com confirmação por código | Alta | Agendamento confirmado em menos de 2 minutos | "o paciente não quer criar conta para agendar" |
| RF03 | Lembretes | Lembrete automático 24h e 2h antes, com link para remarcar/cancelar | Alta | Lembrete enviado nos dois prazos | "muita gente falta porque esquece do horário" |
| RF04 | Gestão pela recepção | Recepção visualiza, remarca e cancela agendamentos | Alta | Agenda do dia visível em uma tela | "a recepção precisa ver e mexer na agenda" |
| RF05 | Lista de espera | Paciente entra em lista de espera de horário lotado | Média | Aviso quando abrir vaga | *(Sugestão do Arquiteto)* |

## 5. Requisitos Não Funcionais
- Disponibilidade alvo de 99,5% em horário comercial.
- Resposta da API abaixo de 300 ms no percentil 95 para leitura de horários.
- LGPD: dados de paciente mínimos, retenção definida e exclusão sob solicitação.

## 6. Arquitetura
Monolito modular (Flask) com PostgreSQL, fila de tarefas para lembretes e cache Redis
para horários livres. A Arquitetura prioriza simplicidade operacional: um único deploy,
módulos internos separados por domínio (agenda, pacientes, notificações).

```mermaid
graph TD;
  Paciente-->API[API Flask];
  Recepcao-->API;
  API-->DB[(PostgreSQL)];
  API-->Fila[Fila de lembretes];
  Fila-->SMS[Provedor de mensagens];
```

## 7. Modelo de Dados
O Modelo de Dados usa chaves primárias INTEGER e textos VARCHAR limitados:

```sql
CREATE TABLE clinicas (
  id INTEGER PRIMARY KEY,
  nome VARCHAR(120) NOT NULL
);
CREATE TABLE agendamentos (
  id INTEGER PRIMARY KEY,
  clinica_id INTEGER NOT NULL REFERENCES clinicas(id),
  paciente_nome VARCHAR(120) NOT NULL,
  inicio TIMESTAMP NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'confirmado'
);
```

## 8. APIs
API REST versionada (v1.0), JSON em todas as respostas:

- `GET /api/v1/horarios?clinica_id=1&data=2027-01-10` — horários livres.
- `POST /api/v1/agendamentos` — cria agendamento.

Exemplo de requisição `POST`:

```json
{"clinica_id": 1, "paciente_nome": "Paciente Exemplo", "inicio": "2027-01-10T09:00:00-03:00"}
```

## 9. Segurança
Segurança: autenticação da recepção com JWT de curta duração, senhas com hash bcrypt,
validação de entrada em todas as rotas, rate limiting por IP e segredos apenas em
variáveis de ambiente. Código de confirmação do paciente expira em 15 minutos.

## 10. Observabilidade
Logs estruturados em JSON com correlação por requisição, métricas de agendamentos
criados/cancelados e alerta quando a fila de lembretes atrasar mais de 10 minutos.

## 11. Deploy
Deploy contínuo a partir da branch principal, migrações aplicadas antes da troca de
versão e rollback para a imagem anterior em caso de falha no health check.

## 12. ADRs
- ADR-001: monolito modular em vez de microsserviços na v1.0 — time pequeno, domínio
  único; revisitar se notificações virarem gargalo.
- ADR-002: PostgreSQL como fonte única da verdade; Redis apenas como cache descartável.

## 13. Testes
Testes automatizados com pytest: unidade (regras de conflito de horário), integração
(API + banco) e um fluxo de ponta a ponta de agendamento. Meta inicial de cobertura
das regras críticas, não de linhas.

## 14. Riscos
- Conflito de horários sob concorrência: mitigado com trava transacional por profissional.
- Provedor de mensagens fora do ar: fila com retry e registro de falhas.
- Dados pessoais: minimização e retenção curta conforme a seção 5.

## 15. Roadmap
- v1.0: agenda, agendamento público e lembretes.
- v1.1: pagamento antecipado opcional e lista de espera.
- v1.2: relatórios de ocupação para o dono da clínica.

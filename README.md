# FormalizeAI v4.1

> Assistente inteligente de arquitetura que entrevista desenvolvedores e gera **Software Design Documents (SDD)** completos, validados e prontos para uso por equipes de desenvolvimento.

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)
![Flask](https://img.shields.io/badge/Flask-2.3-black?logo=flask)
![Groq](https://img.shields.io/badge/Groq-LLaMA%203.3-orange)
![Railway](https://img.shields.io/badge/Deploy-Railway-blueviolet?logo=railway)
![License](https://img.shields.io/badge/License-MIT-green)
![CI](https://github.com/Foxactive1/formalizeAi_v2/actions/workflows/ci.yml/badge.svg)

---

## 🧠 Como Funciona

```
Usuário → Entrevista conversacional → Orchestrator (até 3 ciclos)
              ↓                               ↓
         PromptEngine              Groq LLM (llama-3.3-70b)
                                            ↓
                                    Validator + Scorer
                                            ↓
                                  SDD Markdown + PDF Export
                                            ↓
                                  Supabase (ou /tmp local)
```

O **Orchestrator** gera o SDD, valida as 15 seções obrigatórias e avalia a qualidade com o **Scorer** (score 0–18). Se o threshold não for atingido, regenera automaticamente até 3 ciclos.

---

## 📄 Exemplo de saída

SDD fictício completo, nas 15 seções obrigatórias e com **score 18/18** pelas regras
heurísticas do Scorer: [docs/exemplo-sdd.md](docs/exemplo-sdd.md). Trecho:

> ## 6. Arquitetura
> Monolito modular (Flask) com PostgreSQL, fila de tarefas para lembretes e cache Redis
> para horários livres. A Arquitetura prioriza simplicidade operacional: um único deploy,
> módulos internos separados por domínio (agenda, pacientes, notificações).

A interface web mínima fica em `templates/index.html` e conversa com as rotas reais
`/api/projects`, `/api/projects/<nome>/chat` e `/api/projects/<nome>/regenerate-sdd`,
mostrando o SDD gerado e o score.

---

## 🚀 Quickstart

### Pré-requisitos

- Python 3.11+
- Conta Groq (gratuita): [console.groq.com](https://console.groq.com)
- (Opcional) Conta Supabase + Redis para persistência em produção

### Instalação local

```bash
git clone https://github.com/Foxactive1/formalizeAi_v2.git
cd formalizeAi_v2

python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edite .env e adicione sua GROQ_API_KEY

python app.py
# Acesse: http://127.0.0.1:5000
```

### Produção (Railway)

```bash
railway login
railway init
railway add redis          # Opcional — habilita cache persistente
railway up
```

> ⚠️ **Não use Vercel** para este projeto. A dependência `weasyprint` (geração de PDF) requer Cairo/Pango, que não está disponível no ambiente serverless da Vercel. Use Railway.

---

## 📁 Estrutura do Projeto

```
formalizeAi_v2/
├── app.py               # Entry point Flask — cria a aplicação
├── routes.py            # Endpoints da API (Blueprint /api)
├── orchestrator.py      # Loop de geração + validação (até 3 ciclos)
├── groq_client.py       # Cliente Groq com fallback e retry exponencial
├── scorer.py            # Avaliação de qualidade do SDD (0–18 pts)
├── validator.py         # Valida presença das 15 seções obrigatórias
├── prompt_engine.py     # Prompts de entrevista, geração e correção
├── auth.py              # JWT definido (ainda não aplicado às rotas)
├── cache.py             # Cache híbrido Redis / memória
├── rate_limit.py        # Rate limiting por IP ou API Key
├── config.py            # Configurações via variáveis de ambiente
├── supabase_client.py   # Persistência Supabase com fallback /tmp
├── templates/
│   └── index.html       # Página mínima (entrevista + SDD + score)
├── docs/
│   └── exemplo-sdd.md   # SDD fictício de exemplo (score 18/18)
├── test_formalizeai.py  # Suite de testes (pytest)
├── requirements.txt
├── .env.example         # Template de variáveis de ambiente
└── vercel.json          # Config de headers (uso apenas como referência)
```

---

## 🔌 API Endpoints

Rotas reais registradas em `routes.py` (blueprint com prefixo `/api`).
Com `X_API_KEY` definida, as rotas de projeto/chat/geração/PDF/analytics
exigem o header `X-Api-Key`; `/api/health` e `/api/models` são abertas.

| Método | Rota | Descrição |
|--------|------|-----------|
| `GET` | `/api/health` | Status da aplicação e versão |
| `GET` | `/api/models` | Lista de modelos Groq disponíveis |
| `GET` | `/api/projects` | Lista projetos salvos |
| `POST` | `/api/projects` | Cria um projeto (`{"name": ..., "model": ...}`) |
| `GET` | `/api/projects/<nome>` | Carrega um projeto salvo |
| `PATCH` | `/api/projects/<nome>` | Atualiza modelo/status do projeto |
| `DELETE` | `/api/projects/<nome>` | Remove o projeto |
| `POST` | `/api/projects/<nome>/chat` | Envia mensagem para a entrevista |
| `POST` | `/api/generate` | Gera SDD direto a partir de um `prompt` |
| `POST` | `/api/projects/<nome>/regenerate-sdd` | Regenera o SDD do projeto |
| `GET` | `/api/projects/<nome>/sdd/pdf` | Exporta o SDD como PDF |
| `GET` | `/api/analytics` | Resumo de projetos (requer Supabase) |

> A página mínima em `templates/index.html` conversa com essas rotas reais;
> a raiz `/` serve essa interface.

### Exemplo de uso

```bash
# Criar projeto e iniciar a conversa
curl -X POST http://localhost:5000/api/projects \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: $X_API_KEY" \
  -d '{"name": "meu-projeto"}'

curl -X POST http://localhost:5000/api/projects/meu-projeto/chat \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: $X_API_KEY" \
  -d '{"message": "Quero criar um app de delivery"}'

# Geração direta de SDD
curl -X POST http://localhost:5000/api/generate \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: $X_API_KEY" \
  -d '{"prompt": "App de delivery com pagamentos Pix"}'
```

---

## 🧩 Variáveis de Ambiente

Copie `.env.example` para `.env` e configure:

| Variável | Obrigatório | Descrição |
|----------|-------------|-----------|
| `GROQ_API_KEY` | ✅ Sim | Chave da API Groq |
| `SECRET_KEY` | Reservada | Assinatura do JWT de `auth.py` (ainda não aplicado às rotas) |
| `SUPABASE_URL` | ⚠️ Recomendado | URL do projeto Supabase |
| `SUPABASE_KEY` | ⚠️ Recomendado | Chave anon do Supabase |
| `REDIS_URL` | ⚠️ Recomendado | URL do Redis para cache persistente |
| `X_API_KEY` | Recomendado | Header `X-Api-Key` exigido nas rotas de projeto/chat/geração; vazio desliga essa trava |
| `DEFAULT_MODEL` | Opcional | Modelo Groq padrão |
| `QUALITY_THRESHOLD` | Opcional | Score mínimo do SDD (padrão: 12/18) |

---

## 🧪 Testes

```bash
# Rodar toda a suite
pytest test_formalizeai.py -v

# Com relatório de cobertura
pip install pytest-cov
pytest test_formalizeai.py --cov=. --cov-report=term-missing
```

A suite cobre: Validator, Scorer (com bônus), Orchestrator (mock de ciclos), e endpoints Flask.

---

## 📏 Avaliação com gabarito (evals/)

Cinco entrevistas fictícias (varejo, clínica, logística, educação e SaaS B2B)
com gabarito do que o SDD deve conter — RFs com origem, entidades, endpoints,
riscos e o que **não** pode inventar — em `evals/cases.json`, com SDDs de
exemplo versionados em `evals/examples/`. O runner é determinístico e usa o
validador/scorer/grounding existentes + cobertura do gabarito:

```bash
# Offline, sem rede e sem chave (é o modo da CI):
python evals/eval_runner.py --offline --check-baseline

# Relatório em JSON, ou um caso só:
python evals/eval_runner.py --offline --json
python evals/eval_runner.py --offline --case clinica-agendamento

# Ao vivo: gera o SDD de cada entrevista com o Orchestrator real.
# Exige GROQ_API_KEY no ambiente e fica fora da CI:
python evals/eval_runner.py --live
```

Como ler o relatório: por caso, válido/inválido, score, cobertura do
gabarito (RF/entidade/endpoint/risco presentes), grounding (RFs do usuário vs
sugeridos), pior seção e, quando houver, o que faltou e o que foi inventado
contra o gabarito. A linha de base registrada em `evals/baseline.json` é o
piso dos exemplos versionados: regressão abaixo dela faz o comando sair com
erro e o teste `test_evals.py` falhar. Atualize a base só com mudança
intencional e justificada.

---

## 🏗️ Arquitetura de Qualidade do SDD

O **Scorer** avalia o documento gerado em dois eixos:

| Critério | Pontos |
|----------|--------|
| Presença de seção Arquitetura | 2 |
| Presença de seção API | 2 |
| Presença de seção Modelo de Dados | 2 |
| Presença de seção Segurança | 2 |
| Presença de seção Testes | 2 |
| Detalhamento (POST, JWT, bcrypt, ADR…) | até 8 |
| Bônus: diagrama Mermaid | +2 |
| Bônus: exemplo JSON de API | +1 |
| Bônus: tabela Markdown | +1 |
| **Total máximo** | **18** |

O threshold padrão é **12/18**. Se não atingido, o Orchestrator regenera automaticamente.

---

## 🔐 Segurança

- Autenticação de serviço via API Key (`X-Api-Key`), aplicada às rotas de projeto/chat/geração/PDF/analytics quando `X_API_KEY` está definida
- JWT (`auth.py`) está implementado, mas **ainda não é aplicado a nenhuma rota** — não conte com ele como trava de acesso
- Rate limiting: 60 req/min por IP (configurável)
- Headers de segurança: `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Referrer-Policy`, `Permissions-Policy`
- Secrets via variáveis de ambiente — nunca hardcoded

---

## 🗺️ Roadmap

### v4.1 (atual)
- [x] Orchestrator com até 3 ciclos de refinamento
- [x] Fallback automático entre 4 modelos Groq
- [x] Export PDF com WeasyPrint
- [x] Cache híbrido Redis/memória
- [x] Persistência Supabase com fallback local

### v4.2 (planejado)
- [ ] Deploy recomendado migrado para Railway
- [ ] Rate limit com backend Redis
- [ ] Upsert atômico no Supabase (evitar perda de histórico)
- [ ] Integração do `evaluate_with_llm` no ciclo de scoring
- [ ] Dashboard de projetos com histórico de SDDs

---

## 👤 Autor

**Dione Castro Alves** — [InNovaIdeia Assessoria em Tecnologia](https://linkedin.com/in/dione-castro-alves)  
GitHub: [@Foxactive1](https://github.com/Foxactive1) · Email: innovaideia2023@gmail.com  
Franca, SP, Brasil — Fundada em 2009

---

## 📄 Licença

MIT License — veja [LICENSE](LICENSE) para detalhes.

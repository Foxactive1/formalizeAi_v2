# FormalizeAI

> Assistente de arquitetura que entrevista o desenvolvedor em conversa e gera um
> **Software Design Document (SDD)** em Markdown com 15 seções obrigatórias —
> validado por estrutura, consistência e origem dos requisitos antes de ser
> dado como aprovado.

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)
![Flask](https://img.shields.io/badge/Flask-2.3-black?logo=flask)
![Groq](https://img.shields.io/badge/Groq-LLaMA%203.3-orange)
![License](https://img.shields.io/badge/License-MIT-green)
![CI](https://github.com/Foxactive1/formalizeAi_v2/actions/workflows/ci.yml/badge.svg)

> **Estado atual (janeiro de 2027):** projeto em evolução, sem demo viva
> publicada. Rode localmente ou via Docker (abaixo). O workflow de CI ainda
> não está no repositório — o badge acima só fica verde depois da colagem
> manual de `.github/workflows/ci.yml` pelo dono do repositório. Veja
> [Estado e limites honestos](#estado-e-limites-honestos).

---

## Como funciona

```
Entrevista conversacional (interface web ou API)
        │
        ▼
Orchestrator ── até 3 ciclos de geração/correção (configurável)
        │
        ├─ PromptEngine: prompt gerado do mesmo contrato que o validador cobra
        ├─ Groq (llama-3.3-70b-versatile por padrão), com fallback declarado
        ├─ Validator: estrutura por seção + consistência cruzada + grounding
        ├─ Scorer: nota heurística 0–18, nota 0–10 por seção, total até 28 com LLM
        └─ Revisão crítica LLM como gate antes da aprovação final
        │
        ▼
SDD aprovado ── ou ── needs_review, com a lista legível do que falta
        │
        ▼
Markdown na tela + exportação em PDF (WeasyPrint)
Persistência: Supabase quando configurado; senão, arquivos locais
```

Finalizar a entrevista pelo chat e clicar em gerar passam pelo **mesmo
pipeline**: mesmos ciclos, mesma revisão, mesmo teto de nota. Projeto só vira
`finalizado` quando o documento é aprovado; documento em `needs_review` é
salvo, mas o projeto volta para `em_andamento`.

## O que o pipeline cobra

A aprovação não é só "as 15 seções existem". Hoje o documento precisa passar
por, nesta ordem:

1. **Contrato único de formato** — a estrutura pedida ao modelo é gerada da
   mesma lista (`REQUIRED_SECTIONS` / `SECTION_REQUIREMENTS` em `config.py`)
   que o validador cobra, cabeçalho a cabeçalho. Se um dia divergirem, a
   importação quebra em vez de falhar em silêncio.
2. **Validador estrutural por seção** — mínimo de conteúdo por seção: tabela
   de requisitos funcionais com pelo menos 5 linhas, prioridade e critério de
   aceitação; requisitos não funcionais em tabela com métrica alvo; diagrama
   Mermaid do tipo certo na seção certa (arquitetura, `erDiagram`,
   `sequenceDiagram`, deploy); dicionário de dados; request/response de
   sucesso e de erro nas APIs; pelo menos 2 ADRs com contexto, decisão e
   consequências; riscos em tabela com probabilidade, impacto e contingência.
3. **Consistência cruzada** — o documento precisa conversar consigo mesmo:
   cada requisito citado nos testes e no roadmap, cada entidade do modelo de
   dados presente nas APIs, endpoints protegidos na segurança e citados nos
   testes, tecnologias da arquitetura presentes no deploy, ADR sem tecnologia
   fora da stack. Divergência vira observação legível e derruba a nota.
4. **Nota por seção** — além do total heurístico (0–18, corte padrão 12), cada
   uma das 15 seções recebe nota 0–10; bônus de diagrama/JSON/tabela só conta
   na seção certa. Com a avaliação por modelo, o total combinado vai até 28 —
   essa parcela é informativa, quem decide a aprovação é o conjunto acima.
5. **Revisão crítica como gate** — um modelo revisor avalia profundidade,
   coerência, lacunas e invenções sem base na entrevista, e devolve veredito
   estruturado com observações por seção. Reprovado volta para o ciclo de
   correção com as observações; esgotados os ciclos, o resultado é
   `needs_review` expondo o que falta. Se o revisor falhar (sem chave, erro,
   veredito inválido), a aprovação carrega aviso declarando que a revisão não
   rodou — nada de aprovação silenciosa.
6. **Rastreabilidade requisito → origem** — cada requisito funcional carrega
   a coluna **Origem**: citação curta e literal da fala do usuário na
   entrevista ou o marcador *(Sugestão do Arquiteto)*. Requisito sem origem
   reprova nomeando qual é; sugestão marcada é aceita e contada à parte. O
   resultado mostra quantos requisitos vieram do usuário e quantos foram
   sugeridos.
7. **Truncamento detectado** — resposta cortada pelo limite de tokens (ou que
   não chegou à última seção) não aprova como completa: volta para correção
   garantindo as seções finais e, se esgotar os ciclos, o corte é declarado
   no resultado.
8. **Fallback declarado** — se a geração cair para outro modelo, o resultado
   e o log dizem qual modelo gerou. Modelo fraco demais para documento só
   entra com permissão explícita (`SDD_ALLOW_WEAK_FALLBACK`); sem ela, erro
   declarado em vez de documento ruim aprovado.

## Interface web

A raiz `/` serve uma página única, sem framework, em português e responsiva
(`templates/index.html`): criar/abrir projeto, entrevista em bolhas, gerar o
SDD e baixar o PDF. Depois da geração, o **painel de veredito** mostra:

- status aprovado / precisa de revisão, com o corte explicado e o próximo passo;
- a lista do que falta (estrutura, consistência, origem, revisão) —
  `needs_review` nunca aparece sem dizer o quê;
- nota das 15 seções, piores primeiro, com as faltas de cada uma;
- origem dos requisitos (quantos seus, quantos sugeridos, quais sem origem);
- veredito da revisão crítica, modelo usado, troca de modelo, truncamento e
  demais avisos.

A chave de serviço, quando exigida, fica só na sessão do navegador e é
enviada no header `X-Api-Key`. Todo o conteúdo do modelo é renderizado sem
injeção de HTML.

## Exemplo de saída

SDD totalmente fictício nas 15 seções, com a coluna Origem na tabela de
requisitos: [docs/exemplo-sdd.md](docs/exemplo-sdd.md). É um exemplo de
**formato** para leitura rápida — o gabarito de profundidade e cobertura é o
conjunto de avaliação em [`evals/`](evals/), descrito abaixo.

## Como rodar

Pré-requisitos: Python 3.11+ e uma chave da API Groq
([console.groq.com](https://console.groq.com)). Supabase e Redis são
opcionais: sem eles, persistência local e cache em memória.

### Local

```bash
git clone https://github.com/Foxactive1/formalizeAi_v2.git
cd formalizeAi_v2

python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edite .env e preencha GROQ_API_KEY (e X_API_KEY, se quiser a trava)

python app.py
# Acesse: http://127.0.0.1:5000
```

### Docker

O `Dockerfile` já inclui as bibliotecas de sistema do WeasyPrint (PDF). O
`docker-compose.yml` sobe a aplicação na porta 5000 junto de um Redis, lendo
os valores do ambiente/`.env` ao lado — nenhum valor fica no repositório:

```bash
cp .env.example .env   # preencha GROQ_API_KEY no .env
docker compose up --build
# Acesse: http://127.0.0.1:5000
```

## Variáveis de ambiente

Copie `.env.example` para `.env` e preencha localmente. Nunca commite valores
reais. Só os nomes:

| Variável | Papel |
|----------|-------|
| `GROQ_API_KEY` | **Obrigatória.** Chave da API Groq |
| `X_API_KEY` | Trava de serviço: com ela definida, as rotas de projeto/chat/geração/PDF/analytics exigem o header `X-Api-Key`; vazia desliga a trava |
| `SECRET_KEY` | Reservada à assinatura do JWT de `auth.py` (ainda não aplicado às rotas) |
| `SUPABASE_URL`, `SUPABASE_KEY` | Persistência no Supabase (opcional; sem elas, arquivos locais) |
| `REDIS_URL` | Cache/rate limit no Redis (opcional; sem ela, memória) |
| `PROJECTS_DIR` | Diretório dos projetos locais (opcional) |
| `DEFAULT_MODEL` | Modelo Groq padrão (padrão: `llama-3.3-70b-versatile`) |
| `QUALITY_THRESHOLD` | Corte da nota heurística (padrão: 12 de 18) |
| `MAX_ORCHESTRATION_CYCLES` | Ciclos de geração/correção (padrão: 3) |
| `SDD_REVIEW_ENABLED` | Liga/desliga a revisão crítica (padrão: ligada quando há chave) |
| `SDD_REVIEW_MODEL` | Modelo revisor (padrão: `llama-3.3-70b-versatile`) |
| `SDD_REVIEW_MAX_CHARS`, `SDD_REVIEW_INTERVIEW_MAX_CHARS` | Limites declarados de texto enviado ao revisor |
| `SDD_GENERATION_TEMPERATURE` | Temperatura da geração do SDD (padrão: 0.3) |
| `SDD_GENERATION_MAX_TOKENS` | Fôlego de saída da geração (padrão: 8192) |
| `SDD_ALLOW_WEAK_FALLBACK` | Permite modelo fraco como fallback (padrão: desligado) |
| `MAX_MESSAGE_LENGTH`, `MAX_HISTORY_LENGTH` | Limites da entrevista |
| `CACHE_TTL`, `CACHE_MAX_ITEMS` | Cache de respostas |
| `RATE_LIMIT_REQUESTS`, `RATE_LIMIT_PERIOD` | Rate limiting (padrão: 60 por 60s) |
| `FLASK_ENV`, `PORT` | Ambiente e porta (padrão: 5000) |

## API

Rotas reais registradas em `routes.py` (blueprint com prefixo `/api`).
`/api/health` e `/api/models` são abertas; as demais exigem `X-Api-Key`
quando `X_API_KEY` está definida.

| Método | Rota | Descrição |
|--------|------|-----------|
| `GET` | `/api/health` | Status da aplicação |
| `GET` | `/api/models` | Modelos Groq disponíveis |
| `GET` | `/api/projects` | Lista projetos salvos |
| `POST` | `/api/projects` | Cria um projeto (`{"name": ..., "model": ...}`) |
| `GET` | `/api/projects/<nome>` | Carrega um projeto salvo |
| `PATCH` | `/api/projects/<nome>` | Atualiza modelo/status do projeto |
| `DELETE` | `/api/projects/<nome>` | Remove o projeto |
| `POST` | `/api/projects/<nome>/chat` | Envia mensagem para a entrevista |
| `POST` | `/api/generate` | Gera SDD direto a partir de um `prompt` |
| `POST` | `/api/projects/<nome>/regenerate-sdd` | Gera/regenera o SDD pelo pipeline completo |
| `GET` | `/api/projects/<nome>/sdd/pdf` | Exporta o SDD como PDF |
| `GET` | `/api/analytics` | Resumo de projetos (requer Supabase) |

As respostas de geração devolvem o veredito inteiro: status, notas (total,
por seção e parcela do modelo), validação estrutural/consistência/origem com
observações legíveis, veredito da revisão crítica, modelo usado, troca de
modelo, truncamento e avisos.

```bash
# Criar projeto e conversar (troque o valor do header pela sua chave local)
curl -X POST http://localhost:5000/api/projects \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: SUA_CHAVE_LOCAL" \
  -d '{"name": "meu-projeto"}'

curl -X POST http://localhost:5000/api/projects/meu-projeto/chat \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: SUA_CHAVE_LOCAL" \
  -d '{"message": "Quero criar um app de delivery"}'
```

## Testes

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest test_formalizeai.py test_evals.py -v
```

São 86 testes no total (73 em `test_formalizeai.py`, 13 em `test_evals.py`),
com o cliente Groq simulado — nenhum teste chama a API real. Cobrem contrato
de formato, validador estrutural, consistência cruzada, nota por seção,
revisão crítica como gate, rastreabilidade, truncamento, fallback declarado,
rotas e o conjunto de avaliação.

## Avaliação com gabarito (`evals/`)

Cinco entrevistas fictícias (varejo, clínica, logística, educação e SaaS B2B)
com gabarito do que o SDD deve conter — requisitos com origem, entidades,
endpoints, riscos e o que **não** pode inventar — em `evals/cases.json`, com
SDDs de exemplo versionados em `evals/examples/`. O runner é determinístico:
validador/scorer/grounding existentes + cobertura do gabarito.

```bash
# Offline, sem rede e sem chave (modo pensado para a CI):
python evals/eval_runner.py --offline --check-baseline

# Relatório em JSON, ou um caso só:
python evals/eval_runner.py --offline --json
python evals/eval_runner.py --offline --case clinica-agendamento

# Ao vivo: gera o SDD de cada entrevista com o pipeline real.
# Exige GROQ_API_KEY no ambiente e fica fora da CI:
python evals/eval_runner.py --live
```

A linha de base registrada em `evals/baseline.json` é o piso dos exemplos
versionados: 5/5 casos válidos, nota média 18, cobertura média de 100% e zero
invenções contra o gabarito. Regressão abaixo dela faz o comando sair com
erro e `test_evals.py` falhar. Atualize a base só com mudança intencional e
justificada.

## Estrutura do projeto

```
formalizeAi_v2/
├── app.py               # Entry point Flask (create_app) e interface na raiz
├── routes.py            # Endpoints da API (blueprint /api) e trava X-Api-Key
├── orchestrator.py      # Pipeline de geração/correção, gate e veredito
├── prompt_engine.py     # Prompts de entrevista, geração e correção
├── groq_client.py       # Cliente Groq: fallback declarado e truncamento
├── validator.py         # Estrutura por seção, consistência e grounding
├── scorer.py            # Nota heurística, nota por seção e parcela LLM
├── reviewer.py          # Revisão crítica LLM como gate
├── auth.py              # JWT implementado, ainda não aplicado às rotas
├── cache.py             # Cache Redis ou memória
├── rate_limit.py        # Rate limiting por IP ou chave
├── config.py            # Contrato das 15 seções e variáveis de ambiente
├── supabase_client.py   # Persistência Supabase com fallback local
├── templates/
│   └── index.html       # Interface: entrevista, SDD e painel de veredito
├── docs/
│   └── exemplo-sdd.md   # SDD fictício de exemplo (formato)
├── evals/
│   ├── cases.json       # 5 entrevistas fictícias com gabarito
│   ├── examples/        # SDDs de exemplo versionados
│   ├── eval_runner.py   # Runner determinístico (offline / ao vivo)
│   └── baseline.json    # Linha de base registrada
├── test_formalizeai.py  # Testes do pipeline e das rotas (73)
├── test_evals.py        # Testes do conjunto de avaliação (13)
├── Dockerfile           # Imagem com libs do WeasyPrint, gunicorn na 5000
├── docker-compose.yml   # Aplicação + Redis, valores só do ambiente
├── requirements.txt
├── requirements-dev.txt # pytest e pytest-mock
└── .env.example         # Nomes das variáveis, sem valores reais
```

## Estado e limites honestos

- **Sem demo viva.** Não há instância pública publicada; rode local ou via
  Docker. Qualquer badge ou menção antiga a deploy não é promessa de serviço
  no ar.
- **CI pendente de colagem manual.** O workflow `.github/workflows/ci.yml`
  ainda não está no repositório (a automação que prepara os PRs não tem
  permissão para criá-lo). Até o dono colá-lo pela interface web do GitHub, o
  badge de CI no topo não fica verde e os testes rodam só localmente.
- **Autenticação real é a chave de serviço.** Com `X_API_KEY` definida, as
  rotas de projeto/chat/geração/PDF/analytics exigem o header `X-Api-Key`;
  sem ela, ficam abertas (só rate limiting). O JWT de `auth.py` está
  implementado, mas **não é aplicado a nenhuma rota** — não conte com ele
  como trava de acesso, e não exponha a aplicação na internet sem a chave.
- **Rotação de chaves é passo do dono.** Versões antigas do
  `docker-compose.yml` já trouxeram valores literais de chave no histórico
  público do repositório. O compose atual lê só do ambiente, mas os valores
  antigos continuam no histórico: rotacionar a chave Groq e trocar a
  `X_API_KEY` antes de qualquer vitrine é responsabilidade do dono. Nenhum
  valor é reproduzido aqui.
- **Dependências antigas.** As versões pinadas em `requirements.txt` são de
  2023/24; atualizar e revalidar a suíte é trabalho conhecido, ainda não
  feito.
- **Interface mínima de propósito.** Página única sem framework: sem lista
  de projetos na tela, documento em Markdown cru e sem entrevista guiada.
  O motor está à frente da casca — as próximas melhorias naturais são essas.

## Autor

**Dione Castro Alves** — InNovaIdeia Assessoria em Tecnologia (desde 2009),
Franca, SP, Brasil.
GitHub: [@Foxactive1](https://github.com/Foxactive1)

## Licença

MIT — veja [LICENSE](LICENSE).

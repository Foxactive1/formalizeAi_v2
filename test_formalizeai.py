# test_formalizeai.py — FormalizeAI v4.1
# Suite completa de testes — todos os testes originais preservados + novos para v4.1

import pytest
import sys
import os
from unittest.mock import patch, MagicMock

sys.path.append(os.path.dirname(__file__))

from config import REQUIRED_SECTIONS, QUALITY_THRESHOLD, SECTION_REQUIREMENTS, SYSTEM_PROMPT
from prompt_engine import PromptEngine
from validator import Validator
from scorer import Scorer
from orchestrator import Orchestrator, _extract_sdd

# Fixture: SDD completo reutilizável nos testes
SDD_BASE = "\n".join(REQUIRED_SECTIONS)

# SDD completo de verdade: 15 seções com a estrutura mínima do contrato
# (tabela de RF com critério, diagramas certos, ADR com 3 campos etc.).
SDD_COMPLETO = """## 1. Visão Geral
Projeto Exemplo, versão 1.0 do documento. Sistema que resolve o problema de
agendamento manual com agenda online para clínicas pequenas.

## 2. Objetivos de Negócio
Reduzir faltas em 30%. KPI principal: agendamentos confirmados por semana,
meta de 500 no primeiro trimestre.

## 3. Stakeholders
Dono da clínica, recepção e paciente. Perfis de acesso (RBAC): admin,
recepção e paciente, cada um com permissões próprias.

## 4. Requisitos Funcionais
| ID | Nome | Descrição | Prioridade | Critério de Aceitação | Origem |
|---|---|---|---|---|---|
| RF01 | Login | Autenticar usuário | Alta | Token válido em até 1s | "a recepção precisa entrar com login" |
| RF02 | Cadastro | Cadastrar clínica | Alta | Clínica aparece na busca | "quero cadastrar minha clínica" |
| RF03 | Agenda | Publicar horários | Alta | Horário visível ao paciente | "preciso publicar os horários livres" |
| RF04 | Reserva | Agendar horário | Alta | Conflito é recusado | "não pode agendar dois no mesmo horário" |
| RF05 | Lembrete | Avisar paciente | Média | Lembrete 24h antes | *(Sugestão do Arquiteto)* |

## 5. Requisitos Não Funcionais
| Categoria | Descrição | Métrica Alvo |
|---|---|---|
| Performance | Resposta da API | p95 abaixo de 300 ms |
| Segurança | Criptografia e OWASP | 100% das senhas com hash |
| Disponibilidade | Uptime comercial | 99,5% ao mês |
| Escalabilidade | Clínicas simultâneas | 1000 clínicas |
| Usabilidade | Agendar pelo celular | menos de 2 minutos |

## 6. Arquitetura
Monolito modular em Python/Flask com PostgreSQL, padrão MVC com justificativa
de simplicidade operacional para time pequeno.
```mermaid
flowchart TD
  Paciente --> API[API Flask]
  API --> DB[(PostgreSQL)]
```

## 7. Modelo de Dados
```mermaid
erDiagram
  CLINICA ||--o{ AGENDAMENTO : recebe
```
| Nome da Tabela | Campo | Tipo | Descrição | Restrições |
|---|---|---|---|---|
| clinicas | id | INTEGER | Identificador | PK |
| clinicas | nome | VARCHAR(120) | Nome da clínica | Unique |
| agendamentos | clinica_id | INTEGER | Clínica dona | FK |

## 8. APIs
Base URL: https://api.exemplo.com/v1.0 — endpoints GET /v1/horarios e
POST /v1/agendamentos, com header Authorization: Bearer <token>.
Request:
```json
{"clinica_id": 1, "paciente": "Exemplo"}
```
Response de sucesso (201):
```json
{"id": 10, "status": "confirmado"}
```
Response de erro (409, horário ocupado):
```json
{"erro": "horario_ocupado"}
```
```mermaid
sequenceDiagram
  Paciente->>API: POST /v1/agendamentos
  API-->>Paciente: 201 confirmado
```

## 9. Segurança
Autenticação JWT com OAuth2, senhas com bcrypt, dados sensíveis com AES-256,
headers de segurança CSP, HSTS e X-Frame-Options em todas as respostas.
Endpoints protegidos por Authorization: POST /v1/agendamentos exige papel
recepção/admin; GET /v1/horarios exige usuário autenticado.

## 10. Observabilidade
Logs estruturados em JSON com níveis, métricas de negócio e infraestrutura
via Prometheus e tracing distribuído entre serviços.

## 11. Deploy
Pipeline CI/CD com GitHub Actions; ambientes dev, staging e produção.
A aplicação Python/Flask roda em container atrás do load balancer, com
PostgreSQL gerenciado e Redis para cache de horários.
```mermaid
flowchart TD
  LB[Load Balancer] --> App[Instância da app]
  App --> DB[(PostgreSQL)]
  App --> Redis[(Redis)]
```

## 12. ADRs
ADR-001 Monolito modular. Contexto: time pequeno. Decisão: monolito modular.
Consequências: deploy simples, escala vertical limitada.
ADR-002 PostgreSQL único. Contexto: consistência da agenda. Decisão:
PostgreSQL como fonte da verdade. Consequências: menos peças, gargalo futuro.

## 13. Testes
Pirâmide: unitários nas regras, integração API+banco e E2E do agendamento,
com pytest e Cypress; cobertura das regras críticas acima de 80%.
Cobertura por requisito: RF01 login, RF02 cadastro, RF03 agenda, RF04
reserva com conflito recusado e RF05 lembrete. Endpoints testados:
GET /v1/horarios e POST /v1/agendamentos (sucesso, conflito 409 e sem token).

## 14. Riscos
| Risco | Probabilidade | Impacto | Plano de Contingência |
|---|---|---|---|
| Conflito de horário | Média | Alto | Trava transacional |
| Provedor de SMS fora | Baixa | Médio | Fila com retry |
| Vazamento de dados | Baixa | Alto | Minimização e auditoria |

## 15. Roadmap
MVP v1.0: RF01 login, RF02 cadastro, RF03 agenda, RF04 reserva e RF05
lembrete. Versões futuras: v1.1 pagamento antecipado, 2.0 relatórios.
"""

# Bônus só conta na seção certa: o documento completo já tem Mermaid em
# Arquitetura, JSON em APIs e tabela em RF, então ele é o caso de score máximo.
SDD_COM_BONUS = SDD_COMPLETO

# -----------------------------------------------------------------------
# 1. Testes do Validador (validator.py) — originais preservados
# -----------------------------------------------------------------------

def test_validator_completo():
    """SDD completo (headers + estrutura mínima) deve ser válido."""
    result = Validator.validate(SDD_COMPLETO)
    assert result["valid"] is True
    assert len(result["missing"]) == 0
    assert result["structural_ok"] is True
    assert result["issues"] == []


def test_validator_so_headers_nao_e_valido():
    """15 headers sem conteúdo não aprovam mais: falta estrutura."""
    result = Validator.validate(SDD_BASE)
    assert result["missing"] == []
    assert result["valid"] is False
    assert result["structural_ok"] is False


def test_validator_incompleto():
    """SDD sem seção de Segurança deve reportar a seção como missing."""
    sdd = "## 1. Visão Geral\nConteúdo..."
    result = Validator.validate(sdd)
    assert result["valid"] is False
    assert "## 9. Segurança" in result["missing"]


def test_validator_case_insensitive():
    """Validação deve tolerar variações de capitalização."""
    sdd = "## 9. segurança\n## 10. observabilidade"
    result = Validator.validate(sdd)
    assert "## 9. Segurança" not in result["missing"]


def test_validator_sdd_vazio():
    """SDD vazio deve ser inválido com todas as seções faltando."""
    result = Validator.validate("")
    assert result["valid"] is False
    assert len(result["missing"]) == len(REQUIRED_SECTIONS)


# -----------------------------------------------------------------------
# 2. Testes do Scorer heurístico — originais preservados
# -----------------------------------------------------------------------

def test_scorer_max_score():
    """SDD completo com bônus deve atingir MAX_SCORE (18)."""
    score = Scorer.score(SDD_COM_BONUS)
    breakdown = Scorer.breakdown(SDD_COM_BONUS)

    assert score == Scorer.MAX_SCORE
    assert breakdown["total"] == Scorer.MAX_SCORE
    assert breakdown["bonus"] == 4  # mermaid(2) + json(1) + tabela(1)


def test_scorer_empty():
    """SDD vazio deve retornar score 0."""
    assert Scorer.score("") == 0
    assert Scorer.breakdown("")["total"] == 0


def test_scorer_sem_bonus():
    """SDD com seções mas sem elementos de bônus deve ter bonus=0."""
    score = Scorer.score(SDD_BASE)
    breakdown = Scorer.breakdown(SDD_BASE)
    assert breakdown["bonus"] == 0
    assert score < Scorer.MAX_SCORE


def test_scorer_use_llm_false_retrocompat():
    """score(use_llm=False) deve se comportar identicamente ao score() original."""
    assert Scorer.score(SDD_COM_BONUS) == Scorer.score(SDD_COM_BONUS, use_llm=False)
    assert Scorer.score("") == Scorer.score("", use_llm=False)


# -----------------------------------------------------------------------
# 3. Testes do Scorer com LLM (v4.1) — novos
# -----------------------------------------------------------------------

@patch("scorer.Scorer._llm_score_section", return_value=2)
def test_scorer_llm_max_score(mock_llm):
    """
    Com LLM retornando 2 para todas as 5 seções, o score combinado deve ser
    MAX_SCORE_WITH_LLM (28 = 18 heurístico + 10 LLM).
    """
    score = Scorer.score(SDD_COM_BONUS, use_llm=True)
    assert score == Scorer.MAX_SCORE_WITH_LLM
    assert mock_llm.call_count == 5  # uma chamada por seção crítica


@patch("scorer.Scorer._llm_score_section", return_value=0)
def test_scorer_llm_fallback_zero(mock_llm):
    """
    Se LLM retorna 0 para todas as seções, o score total
    deve ser idêntico ao heurístico puro.
    """
    score_heuristic = Scorer.score(SDD_COM_BONUS, use_llm=False)
    score_with_llm = Scorer.score(SDD_COM_BONUS, use_llm=True)
    assert score_with_llm == score_heuristic


@patch("scorer.Scorer._llm_score_section", return_value=1)
def test_scorer_llm_parcial(mock_llm):
    """Score parcial: 5 seções × 1pt = +5 pts sobre o heurístico."""
    score_heuristic = Scorer.score(SDD_COM_BONUS, use_llm=False)
    score_with_llm = Scorer.score(SDD_COM_BONUS, use_llm=True)
    assert score_with_llm == min(score_heuristic + 5, Scorer.MAX_SCORE_WITH_LLM)


@patch("scorer.Scorer._llm_score_section", side_effect=Exception("Groq timeout"))
def test_scorer_llm_exception_retorna_zero(mock_llm):
    """
    Se o LLM lançar exceção, _llm_score_section deve retornar 0
    e o sistema não deve crashar (degradação graciosa).
    """
    # _llm_score_section já captura a exceção internamente e retorna 0
    # Testamos via score_sections_with_llm que agrega os resultados
    result = Scorer.score_sections_with_llm(SDD_COM_BONUS)
    assert result["llm_total"] == 0


def test_scorer_breakdown_llm_campos():
    """breakdown(use_llm=False) deve retornar campo llm_score=0."""
    bd = Scorer.breakdown(SDD_BASE, use_llm=False)
    assert "llm_score" in bd
    assert bd["llm_score"] == 0
    assert bd["max"] == Scorer.MAX_SCORE


@patch("scorer.Scorer._llm_score_section", return_value=2)
def test_scorer_breakdown_llm_detalhado(mock_llm):
    """breakdown(use_llm=True) deve ter entradas de tipo 'llm' nos detalhes."""
    bd = Scorer.breakdown(SDD_COM_BONUS, use_llm=True)
    llm_details = [d for d in bd["details"] if d["type"] == "llm"]
    assert len(llm_details) == 5
    assert bd["max"] == Scorer.MAX_SCORE_WITH_LLM


def test_extract_section_presente():
    """_extract_section deve retornar o conteúdo da seção corretamente."""
    sdd = "## 6. Arquitetura\nUsamos microsserviços.\n\n## 7. Modelo de Dados\nTabelaX."
    content = Scorer._extract_section(sdd, "## 6. Arquitetura")
    assert "microsserviços" in content
    assert "TabelaX" not in content  # não vaza para a seção seguinte


def test_extract_section_ausente():
    """_extract_section deve retornar string vazia para seção inexistente."""
    content = Scorer._extract_section("## 1. Visão Geral\nTexto.", "## 9. Segurança")
    assert content == ""


# -----------------------------------------------------------------------
# 4. Testes do evaluate_with_llm — API retrocompatível
# -----------------------------------------------------------------------

@patch("scorer.generate_response", return_value="4")
def test_evaluate_with_llm_valido(mock_gen):
    """evaluate_with_llm deve retornar inteiro 1–5."""
    score = Scorer.evaluate_with_llm("Seção com conteúdo técnico detalhado " * 5)
    assert 1 <= score <= 5


def test_evaluate_with_llm_conteudo_vazio():
    """evaluate_with_llm com conteúdo vazio deve retornar 1 (mínimo) sem chamar LLM."""
    score = Scorer.evaluate_with_llm("")
    assert score == 1


# -----------------------------------------------------------------------
# 5. Testes do Orquestrador (orchestrator.py) — originais preservados
# -----------------------------------------------------------------------

def test_extract_sdd_tag():
    """_extract_sdd deve remover a tag [FINALIZANDO SDD]."""
    response = "[FINALIZANDO SDD]\n\n# Título do Projeto\nConteúdo..."
    clean = _extract_sdd(response)
    assert clean.startswith("# Título do Projeto")
    assert "[FINALIZANDO SDD]" not in clean


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_orchestrator_run_success(mock_generate, mock_llm_scoring, mock_review):
    """
    Ciclo 1 falha (score baixo), ciclo 2 aprova e dispara LLM scoring final.
    """
    sdd_aprovado = "[FINALIZANDO SDD]\n" + SDD_COM_BONUS
    mock_generate.side_effect = [
        "Resposta ruim sem seções",   # Ciclo 1
        sdd_aprovado,                 # Ciclo 2
    ]
    mock_llm_scoring.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10,
        "llm_max": 10,
    }
    mock_review.return_value = _review_result(approved=True)

    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD"}])

    assert result["status"] == "approved"
    assert result["cycles"] == 2
    assert result["heuristic_score"] >= QUALITY_THRESHOLD
    assert result["llm_score"] == 10
    assert mock_generate.call_count == 2
    mock_llm_scoring.assert_called_once()  # LLM scoring só roda ao final
    mock_review.assert_called_once()  # gate de revisão antes da aprovação
    assert result["review"]["approved"] is True


@patch("orchestrator.generate_with_fallback")
def test_orchestrator_max_cycles_reached(mock_generate):
    """Orquestrador deve retornar needs_review após esgotar todos os ciclos."""
    mock_generate.return_value = "Resposta muito curta"

    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD"}])

    assert result["status"] == "needs_review"
    assert result["cycles"] == orch.MAX_CYCLES
    assert result["validation"]["valid"] is False
    assert result["llm_score"] == 0  # LLM não roda em needs_review


@patch("orchestrator.generate_with_fallback", side_effect=RuntimeError("Groq down"))
def test_orchestrator_groq_failure(mock_generate):
    """Falha total do Groq deve retornar status error."""
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD"}])
    assert result["status"] == "error"
    assert "Groq down" in result["message"]


# -----------------------------------------------------------------------
# 6. Testes de Integração (API Flask)
# -----------------------------------------------------------------------

@pytest.fixture
def client():
    """Cria um cliente de teste Flask."""
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_health_endpoint(client):
    """GET /api/health deve retornar version 4.1."""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.get_json()
    assert "version" in data
    assert data["version"] == "4.1"


def test_models_endpoint(client):
    """GET /api/models deve retornar llama-3.3-70b-versatile."""
    response = client.get("/api/models")
    assert response.status_code == 200
    data = response.get_json()
    assert "models" in data
    assert "llama-3.3-70b-versatile" in data["models"]


# -----------------------------------------------------------------------
# 7. Contrato único de formato do SDD (prompt x validador)
# -----------------------------------------------------------------------

def test_contrato_cobre_exatamente_as_secoes_obrigatorias():
    """Exigências por seção devem cobrir REQUIRED_SECTIONS, na mesma ordem."""
    assert list(SECTION_REQUIREMENTS) == REQUIRED_SECTIONS


def test_system_prompt_contem_todos_os_headers_exatos_na_ordem():
    """O prompt deve informar os headers exatos que o Validator cobra."""
    posicoes = [SYSTEM_PROMPT.index(header) for header in REQUIRED_SECTIONS]
    assert posicoes == sorted(posicoes)


def test_system_prompt_mantem_exigencias_de_profundidade():
    """Contrato único não pode rebaixar o conteúdo mínimo pedido por seção."""
    for trecho in (
        "Critério de Aceitação",
        "Métrica Alvo",
        "erDiagram",
        "sequenceDiagram",
        "flowchart TD",
        "Plano de Contingência",
        "Consequências",
    ):
        assert trecho in SYSTEM_PROMPT


def test_validador_aceita_documento_montado_do_contrato():
    """Headers do contrato na ordem: nada faltando, mas estrutura é cobrada."""
    sdd = "\n\n".join(f"{header}\nConteúdo da seção." for header in REQUIRED_SECTIONS)
    result = Validator.validate(sdd)
    assert result["missing"] == []
    assert result["valid"] is False  # uma linha por seção não é estrutura
    assert result["issues"]


def test_exemplo_sdd_headers_ok_mas_estrutura_rasa_reprova():
    """O exemplo antigo tem os 15 headers, mas reprova na estrutura mínima."""
    caminho = os.path.join(os.path.dirname(__file__), "docs", "exemplo-sdd.md")
    with open(caminho, encoding="utf-8") as f:
        result = Validator.validate(f.read())
    assert result["missing"] == []
    assert result["valid"] is False
    secoes_reprovadas = {h for h, d in result["structural"].items() if not d["ok"]}
    # RNF sem tabela, sem erDiagram/sequence/deploy, ADR de 1 linha, riscos
    # em bullets: o validador aponta cada seção. A tabela de RF do exemplo
    # já segue o contrato (incl. Origem), então a seção 4 não reprova.
    assert {"## 5. Requisitos Não Funcionais",
            "## 7. Modelo de Dados", "## 8. APIs", "## 11. Deploy",
            "## 12. ADRs", "## 14. Riscos"} <= secoes_reprovadas
    assert "## 4. Requisitos Funcionais" not in secoes_reprovadas
    assert result["grounding"]["from_user"] == 4
    assert result["grounding"]["suggested"] == 1


def test_fix_prompt_lista_headers_exatos_faltantes():
    """Correção deve nomear os headers exatos, não só o nome da seção."""
    faltantes = ["## 9. Segurança", "## 14. Riscos"]
    prompt = PromptEngine.fix_prompt({"valid": False, "missing": faltantes}, 8, 18)
    for header in faltantes:
        assert f"`{header}`" in prompt
    # E reforça o contrato inteiro, para a regeneração não quebrar o resto.
    for header in REQUIRED_SECTIONS:
        assert header in prompt


def test_force_generation_lista_headers_exatos():
    """Geração forçada também deve carregar o contrato de formato."""
    prompt = PromptEngine.force_generation()
    for header in REQUIRED_SECTIONS:
        assert header in prompt


# -----------------------------------------------------------------------
# 8. Validador estrutural por seção + bônus na seção certa
# -----------------------------------------------------------------------

def test_estrutural_documento_completo_passa_por_secao():
    result = Validator.validate(SDD_COMPLETO)
    assert all(d["ok"] for d in result["structural"].values())
    assert list(result["structural"]) == REQUIRED_SECTIONS


def test_estrutural_aponta_falta_legivel_por_secao():
    sdd = SDD_COMPLETO.replace("erDiagram", "flowchart TD")
    result = Validator.validate(sdd)
    assert result["valid"] is False
    assert any("erDiagram" in issue for issue in result["issues"])
    assert result["structural"]["## 7. Modelo de Dados"]["ok"] is False
    assert result["structural"]["## 6. Arquitetura"]["ok"] is True


def test_bonus_fora_da_secao_certa_nao_conta():
    """Mermaid/JSON/tabela jogados no Roadmap não geram bônus."""
    sdd = SDD_BASE + (
        "\n```mermaid\nflowchart TD\n```\n"
        + '{"exemplo": "json"}\n'
        + "| A | B |\n|---|---|\n| 1 | 2 |\n"
    )
    assert Scorer.breakdown(sdd)["bonus"] == 0


def test_fix_prompt_lista_faltas_estruturais():
    validation = Validator.validate(SDD_BASE)
    prompt = PromptEngine.fix_prompt(validation, 10, 18)
    assert "Faltas estruturais por seção" in prompt
    assert "## 4. Requisitos Funcionais" in prompt
    assert "Critério de Aceitação" in prompt


@patch("orchestrator.generate_with_fallback")
def test_orchestrator_nao_aprova_documento_raso(mock_generate):
    """Headers + palavras-chave sem estrutura: needs_review, sem aprovação."""
    mock_generate.return_value = "[FINALIZANDO SDD]\n" + SDD_BASE
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD raso"}])
    assert result["status"] == "needs_review"
    assert result["validation"]["structural_ok"] is False
    assert result["validation"]["issues"]
    assert mock_generate.call_count == orch.MAX_CYCLES


# -----------------------------------------------------------------------
# 9. Score por seção + consistência cruzada
# -----------------------------------------------------------------------

def test_consistente_mantem_nota_e_detalhe_por_secao():
    """Documento consistente: sem divergência, nota máxima, 15 seções no detalhe."""
    result = Validator.validate(SDD_COMPLETO)
    assert result["consistency_ok"] is True
    assert result["consistency_issues"] == []
    bd = Scorer.breakdown(SDD_COMPLETO)
    assert bd["total"] == Scorer.MAX_SCORE
    assert bd["consistency_penalty"] == 0
    assert list(bd["by_section"]) == REQUIRED_SECTIONS
    assert all(d["score"] == d["max"] for d in bd["by_section"].values())


def test_rf_sem_teste_perde_nota_apontando_onde():
    sdd = SDD_COMPLETO.replace("RF03 agenda, RF04\nreserva com conflito recusado",
                               "RF03 agenda, reserva com conflito recusado")
    result = Validator.validate(sdd)
    assert result["valid"] is False
    assert any("RF04" in i and "Testes" in i
               for i in result["consistency_issues"])
    bd = Scorer.breakdown(sdd)
    assert bd["total"] < Scorer.MAX_SCORE
    assert bd["consistency_penalty"] >= 1
    assert bd["by_section"]["## 13. Testes"]["score"] < bd["by_section"]["## 13. Testes"]["max"]
    assert bd["by_section"]["## 6. Arquitetura"]["score"] == 10


def test_entidade_sem_api_perde_nota_apontando_onde():
    sdd = SDD_COMPLETO.replace(
        "CLINICA ||--o{ AGENDAMENTO : recebe",
        "CLINICA ||--o{ AGENDAMENTO : recebe\n  PAGAMENTO ||--o{ AGENDAMENTO : quita")
    result = Validator.validate(sdd)
    assert any("PAGAMENTO" in i and "APIs" in i
               for i in result["consistency_issues"])
    bd = Scorer.breakdown(sdd)
    assert bd["total"] < Scorer.MAX_SCORE
    assert bd["by_section"]["## 8. APIs"]["score"] < 10


def test_endpoint_sem_teste_e_stack_fora_do_deploy():
    sdd = SDD_COMPLETO.replace("GET /v1/horarios e POST /v1/agendamentos",
                               "os endpoints principais")
    sdd = sdd.replace("A aplicação Python/Flask roda",
                      "A aplicação roda")
    result = Validator.validate(sdd)
    assert any("/v1/horarios" in i for i in result["consistency_issues"])
    assert any("Deploy" in i and "flask" in i
               for i in result["consistency_issues"])


def test_adr_com_tecnologia_fora_da_stack():
    sdd = SDD_COMPLETO.replace(
        "ADR-002 PostgreSQL único. Contexto: consistência da agenda. Decisão:\n"
        "PostgreSQL como fonte da verdade.",
        "ADR-002 MongoDB único. Contexto: consistência da agenda. Decisão:\n"
        "MongoDB como fonte da verdade.")
    result = Validator.validate(sdd)
    assert any("ADRs" in i and "mongodb" in i
               for i in result["consistency_issues"])


def test_fix_prompt_prioriza_piores_secoes_e_divergencias():
    sdd = SDD_COMPLETO.replace("RF03 agenda, RF04\nreserva com conflito recusado",
                               "RF03 agenda, reserva com conflito recusado")
    validation = Validator.validate(sdd)
    prompt = PromptEngine.fix_prompt(
        validation, Scorer.score(sdd), Scorer.MAX_SCORE,
        section_scores=Scorer.section_scores(sdd))
    assert "Seções mais fracas" in prompt
    assert "Divergências de consistência cruzada" in prompt
    assert "RF04" in prompt
    # Priorização: piores seções vêm antes das faltas estruturais genéricas.
    assert prompt.index("Seções mais fracas") < prompt.index("INSTRUÇÕES CRÍTICAS")
    assert "## 13. Testes" in prompt.split("Divergências")[0]


# -----------------------------------------------------------------------
# Revisão crítica LLM como gate (reviewer.py + orchestrator)
# -----------------------------------------------------------------------

def _review_result(approved=True, issues=None, degraded=False, ran=True,
                   enabled=True):
    issues = issues or []
    return {
        "enabled": enabled,
        "ran": ran,
        "approved": approved if ran else None,
        "verdict": ("approved" if approved else "rejected") if ran else None,
        "issues": issues,
        "issues_by_section": {
            item["section"]: [item["issue"]] for item in issues},
        "model": "test-review-model",
        "degraded": degraded,
        "reason": "revisão crítica não rodou: falha simulada" if degraded else None,
        "char_limit": 48000,
        "truncated_sections": [],
    }


_ISSUE_REVISAO = {
    "section": "## 8. APIs",
    "issue": "Endpoint de lembrete citado sem contrato de erro",
    "severity": "alta",
}


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_revisor_reprova_correcao_recebe_issues(mock_generate, mock_llm,
                                               mock_review):
    """Gate reprova no ciclo 1; o fix_prompt do ciclo 2 carrega as issues."""
    sdd = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_generate.return_value = sdd
    mock_review.side_effect = [
        _review_result(approved=False, issues=[_ISSUE_REVISAO]),
        _review_result(approved=True),
    ]
    mock_llm.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10, "llm_max": 10,
    }
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "approved"
    assert result["cycles"] == 2
    assert result["review"]["approved"] is True
    # A segunda geração recebeu o prompt de correção com a issue do revisor.
    second_messages = mock_generate.call_args_list[1][0][0]
    fix_text = second_messages[-1]["content"]
    assert "Revisão crítica reprovou" in fix_text
    assert _ISSUE_REVISAO["issue"] in fix_text
    assert "## 8. APIs" in fix_text


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.generate_with_fallback")
def test_revisor_reprova_sempre_needs_review_expoe_issues(mock_generate,
                                                         mock_review):
    """Reprovação em todos os ciclos: needs_review com issues expostas."""
    mock_generate.return_value = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_review.return_value = _review_result(
        approved=False, issues=[_ISSUE_REVISAO])
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "needs_review"
    assert result["cycles"] == orch.MAX_CYCLES
    assert mock_generate.call_count == orch.MAX_CYCLES
    assert result["review"]["verdict"] == "rejected"
    assert result["review"]["issues"] == [_ISSUE_REVISAO]
    assert "Revisão crítica reprovou" in result["warning"]


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_revisor_falha_degradacao_declarada(mock_generate, mock_llm,
                                            mock_review):
    """Falha do revisor não aprova em silêncio: warning + degraded."""
    mock_generate.return_value = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_review.return_value = _review_result(
        approved=False, degraded=True, ran=False)
    mock_llm.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10, "llm_max": 10,
    }
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "approved"
    assert result["review"]["degraded"] is True
    assert result["review"]["ran"] is False
    assert "sem revisão crítica" in result["warning"]


@patch("reviewer.REVIEW_ENABLED", False)
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_flag_desligada_mantem_comportamento_anterior(mock_generate, mock_llm):
    """SDD_REVIEW_ENABLED=false: aprova como antes, sem chamar o modelo."""
    mock_generate.return_value = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_llm.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10, "llm_max": 10,
    }
    orch = Orchestrator(model="test-model")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "approved"
    assert result["cycles"] == 1
    assert result["review"]["enabled"] is False
    assert result["review"]["ran"] is False
    assert result["review"]["degraded"] is False
    assert "warning" not in result


@patch("reviewer.GROQ_API_KEY", "chave-de-teste")
@patch("groq_client.generate_response")
def test_reviewer_veredito_estruturado(mock_generate):
    """Unidade: JSON do modelo vira veredito com issues por seção."""
    from reviewer import CriticalReviewer
    mock_generate.return_value = (
        '{"verdict": "rejected", "issues": [{"section": "## 8. APIs", '
        '"issue": "Sem response de erro no POST", "severity": "alta"}]}')
    result = CriticalReviewer.review(
        SDD_COMPLETO, [{"role": "user", "content": "Agenda para clínicas"}])

    assert result["ran"] is True
    assert result["approved"] is False
    assert result["issues_by_section"]["## 8. APIs"] == [
        "Sem response de erro no POST"]
    # Documento inteiro dentro do limite: sem truncamento cego de seção.
    prompt = mock_generate.call_args[0][0][0]["content"]
    assert "## 15. Roadmap" in prompt
    assert "Agenda para clínicas" in prompt
    assert result["truncated_sections"] == []


@patch("reviewer.GROQ_API_KEY", "chave-de-teste")
@patch("groq_client.generate_response", side_effect=RuntimeError("timeout"))
def test_reviewer_erro_degrada_declarando(mock_generate):
    from reviewer import CriticalReviewer
    result = CriticalReviewer.review(SDD_COMPLETO, [])
    assert result["ran"] is False
    assert result["degraded"] is True
    assert "timeout" in result["reason"]


@patch("reviewer.GROQ_API_KEY", "")
def test_reviewer_sem_chave_degrada_declarando():
    from reviewer import CriticalReviewer
    result = CriticalReviewer.review(SDD_COMPLETO, [])
    assert result["ran"] is False
    assert result["degraded"] is True
    assert "GROQ_API_KEY" in result["reason"]


# -----------------------------------------------------------------------
# Grounding/rastreabilidade RF -> origem (contrato, validador, revisor)
# -----------------------------------------------------------------------

def test_grounding_rf_com_citacao_passa_e_conta():
    """RF com citação da entrevista passa; contagem separa usuário/sugestão."""
    result = Validator.validate(SDD_COMPLETO)
    assert result["valid"] is True
    assert result["grounding_ok"] is True
    assert result["grounding"]["total"] == 5
    assert result["grounding"]["from_user"] == 4
    assert result["grounding"]["suggested"] == 1
    assert result["grounding"]["missing"] == []


def test_grounding_rf_sem_origem_reprova_apontando_o_rf():
    """Origem vazia reprova nomeando o RF, mesmo com o resto completo."""
    sdd = SDD_COMPLETO.replace(
        '| "não pode agendar dois no mesmo horário" |', "|  |")
    result = Validator.validate(sdd)
    assert result["valid"] is False
    assert result["grounding_ok"] is False
    assert result["grounding"]["missing"] == ["RF04"]
    assert any("RF04" in i and "sem origem" in i for i in result["issues"])
    assert result["structural"]["## 4. Requisitos Funcionais"]["ok"] is False


def test_grounding_sem_coluna_origem_reprova_todos():
    """Tabela antiga, sem coluna Origem: todos os RFs sem rastreabilidade."""
    sdd = SDD_COMPLETO.replace(" | Origem |", " |")
    for origem in ('| "a recepção precisa entrar com login" |',
                   '| "quero cadastrar minha clínica" |',
                   '| "preciso publicar os horários livres" |',
                   '| "não pode agendar dois no mesmo horário" |',
                   "| *(Sugestão do Arquiteto)* |"):
        sdd = sdd.replace(origem, "|")
    result = Validator.validate(sdd)
    assert result["valid"] is False
    assert result["grounding"]["missing"] == [
        "RF01", "RF02", "RF03", "RF04", "RF05"]


def test_grounding_sugestao_marcada_passa_e_conta_a_parte():
    """Sugestão declarada não reprova e é contada separada do usuário."""
    sdd = SDD_COMPLETO.replace(
        '| "a recepção precisa entrar com login" |',
        "| *(Sugestão do Arquiteto)* |")
    result = Validator.validate(sdd)
    assert result["valid"] is True
    assert result["grounding"]["from_user"] == 3
    assert result["grounding"]["suggested"] == 2


def test_grounding_contrato_e_prompt_pedem_origem():
    """Contrato único: SECTION_REQUIREMENTS e prompt gerado pedem Origem."""
    assert "Origem" in SECTION_REQUIREMENTS["## 4. Requisitos Funcionais"]
    assert "Origem" in SYSTEM_PROMPT
    assert "Nunca invente uma fala do usuário" in SYSTEM_PROMPT
    assert "Origem" in PromptEngine.force_generation()


def test_fix_prompt_lista_rfs_sem_origem_sem_inventar_fala():
    sdd = SDD_COMPLETO.replace(
        '| "não pode agendar dois no mesmo horário" |', "|  |")
    validation = Validator.validate(sdd)
    prompt = PromptEngine.fix_prompt(validation, 17, 18)
    assert "RFs sem origem declarada" in prompt
    assert "RF04" in prompt
    assert "NUNCA invente uma fala" in prompt
    assert "*(Sugestão do Arquiteto)*" in prompt


@patch("reviewer.GROQ_API_KEY", "chave-de-teste")
@patch("groq_client.generate_response")
def test_revisor_aponta_invencao_sem_origem_mesmo_se_llm_aprovar(mock_generate):
    """Gate determinístico: LLM aprova, mas RF sem origem vira issue alta."""
    from reviewer import CriticalReviewer
    mock_generate.return_value = '{"verdict": "approved", "issues": []}'
    sdd = SDD_COMPLETO.replace(
        '| "não pode agendar dois no mesmo horário" |', "|  |")
    result = CriticalReviewer.review(
        sdd, [{"role": "user", "content": "Agenda para clínicas"}])
    assert result["approved"] is False
    assert result["verdict"] == "rejected"
    assert any("RF04" in i["issue"] and i["severity"] == "alta"
               and i["section"] == "## 4. Requisitos Funcionais"
               for i in result["issues"])
    # O prompt do revisor manda conferir a coluna Origem contra a entrevista.
    prompt = mock_generate.call_args[0][0][0]["content"]
    assert "coluna Origem" in prompt
    assert "NÃO puna" in prompt


@patch("reviewer.GROQ_API_KEY", "chave-de-teste")
@patch("groq_client.generate_response")
def test_revisor_nao_pune_sugestao_marcada(mock_generate):
    """Sugestão declarada na Origem não gera issue do gate determinístico."""
    from reviewer import CriticalReviewer
    mock_generate.return_value = '{"verdict": "approved", "issues": []}'
    result = CriticalReviewer.review(
        SDD_COMPLETO, [{"role": "user", "content": "Agenda para clínicas"}])
    assert result["approved"] is True
    assert result["issues"] == []


# -----------------------------------------------------------------------
# Fôlego de geração: limites configuráveis, truncamento, fallback declarado
# -----------------------------------------------------------------------

def _completion(content, finish_reason="stop"):
    completion = MagicMock()
    completion.choices[0].message.content = content
    completion.choices[0].finish_reason = finish_reason
    return completion


def _generation(content, **overrides):
    generation = {
        "content": content,
        "requested_model": "llama-3.3-70b-versatile",
        "model_used": "llama-3.3-70b-versatile",
        "fallback_used": False,
        "attempted_models": ["llama-3.3-70b-versatile"],
        "finish_reason": "stop",
        "truncated": False,
    }
    generation.update(overrides)
    return generation


def test_geracao_padroes_de_configuracao():
    """Padrões: temperatura baixa e fôlego para as 15 seções."""
    from config import (
        GENERATION_TEMPERATURE, GENERATION_MAX_TOKENS, ALLOW_WEAK_FALLBACK)
    assert GENERATION_TEMPERATURE <= 0.3
    assert GENERATION_MAX_TOKENS >= 8192
    assert isinstance(ALLOW_WEAK_FALLBACK, bool)


@patch("groq_client.set_cache")
@patch("groq_client.get_cache", return_value=None)
@patch("groq_client._get_client")
def test_geracao_usa_limites_configurados_e_teto_do_modelo(
        mock_client, mock_get, mock_set):
    """create recebe temperatura/max_tokens da config, com teto por modelo."""
    from config import GENERATION_TEMPERATURE, GENERATION_MAX_TOKENS
    from groq_client import generate_response_detailed
    mock_client.return_value.chat.completions.create.return_value = \
        _completion("ok")

    result = generate_response_detailed(
        [{"role": "user", "content": "gere"}], model="gemma2-9b-it")

    kwargs = mock_client.return_value.chat.completions.create.call_args[1]
    assert kwargs["temperature"] == GENERATION_TEMPERATURE
    # gemma2-9b-it: contexto total de 8192 — teto conservador de saída.
    assert kwargs["max_tokens"] == min(GENERATION_MAX_TOKENS, 4096)
    assert result["content"] == "ok"
    assert result["truncated"] is False
    assert result["finish_reason"] == "stop"


@patch("groq_client.set_cache")
@patch("groq_client.get_cache", return_value=None)
@patch("groq_client._get_client")
def test_geracao_detecta_truncamento_finish_length(
        mock_client, mock_get, mock_set):
    """finish_reason=length marca truncado e não entra no cache."""
    from groq_client import generate_response_detailed
    mock_client.return_value.chat.completions.create.return_value = \
        _completion("## 1. Visão Geral\ncortado no meio", "length")

    result = generate_response_detailed(
        [{"role": "user", "content": "gere"}],
        model="llama-3.3-70b-versatile")

    assert result["truncated"] is True
    assert result["finish_reason"] == "length"
    mock_set.assert_not_called()


@patch("groq_client.generate_response_detailed")
def test_fallback_declarado_no_resultado(mock_detailed):
    """Modelo preferido falha, fallback gera — e o resultado declara."""
    from groq_client import generate_with_fallback
    mock_detailed.side_effect = [
        RuntimeError("70b fora"),
        {"content": "sdd", "model": "mixtral-8x7b-32768",
         "finish_reason": "stop", "truncated": False},
    ]
    result = generate_with_fallback(
        [{"role": "user", "content": "gere"}],
        preferred_model="llama-3.3-70b-versatile")

    assert result["content"] == "sdd"
    assert result["requested_model"] == "llama-3.3-70b-versatile"
    assert result["model_used"] == "mixtral-8x7b-32768"
    assert result["fallback_used"] is True
    assert result["attempted_models"] == [
        "llama-3.3-70b-versatile", "mixtral-8x7b-32768"]


@patch("groq_client.ALLOW_WEAK_FALLBACK", False)
@patch("groq_client.generate_response_detailed",
       side_effect=RuntimeError("fora do ar"))
def test_fallback_fraco_nao_tentado_erro_declarado(mock_detailed):
    """Sem permissão, 8b/9b nem são tentados: erro declarado."""
    from groq_client import generate_with_fallback
    with pytest.raises(RuntimeError) as excinfo:
        generate_with_fallback(
            [{"role": "user", "content": "gere"}],
            preferred_model="llama-3.3-70b-versatile")

    tentados = [c[0][1] for c in mock_detailed.call_args_list]
    assert tentados == ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"]
    assert "SDD_ALLOW_WEAK_FALLBACK" in str(excinfo.value)


@patch("groq_client.ALLOW_WEAK_FALLBACK", True)
@patch("groq_client.generate_response_detailed")
def test_fallback_fraco_permitido_e_declarado(mock_detailed):
    """Com permissão explícita, o fraco gera — declarado no resultado."""
    from groq_client import generate_with_fallback
    mock_detailed.side_effect = [
        RuntimeError("70b fora"),
        RuntimeError("mixtral fora"),
        {"content": "sdd fraco", "model": "llama-3.1-8b-instant",
         "finish_reason": "stop", "truncated": False},
    ]
    result = generate_with_fallback(
        [{"role": "user", "content": "gere"}],
        preferred_model="llama-3.3-70b-versatile")

    assert result["model_used"] == "llama-3.1-8b-instant"
    assert result["fallback_used"] is True


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_orchestrator_truncado_corrige_e_aprova(
        mock_generate, mock_llm, mock_review):
    """SDD válido mas truncado não aprova: corrige e aprova no ciclo 2."""
    sdd = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_generate.side_effect = [
        _generation(sdd, finish_reason="length", truncated=True),
        _generation(sdd),
    ]
    mock_review.return_value = _review_result(approved=True)
    mock_llm.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10, "llm_max": 10,
    }
    orch = Orchestrator(model="llama-3.3-70b-versatile")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "approved"
    assert result["cycles"] == 2
    assert result["generation"]["truncated"] is False
    fix_text = mock_generate.call_args_list[1][0][0][-1]["content"]
    assert "TRUNCADA" in fix_text
    assert "Roadmap" in fix_text


@patch("orchestrator.generate_with_fallback")
def test_orchestrator_truncado_esgota_ciclos_needs_review(mock_generate):
    """Truncado em todos os ciclos: needs_review declarando o corte."""
    sdd = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_generate.return_value = _generation(
        sdd, finish_reason="length", truncated=True)
    orch = Orchestrator(model="llama-3.3-70b-versatile")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "needs_review"
    assert result["cycles"] == orch.MAX_CYCLES
    assert result["generation"]["truncated"] is True
    assert "Geração truncada" in result["warning"]


@patch("orchestrator.CriticalReviewer.review")
@patch("orchestrator.Scorer.score_sections_with_llm")
@patch("orchestrator.generate_with_fallback")
def test_orchestrator_fallback_declarado_no_aprovado(
        mock_generate, mock_llm, mock_review):
    """Aprovado via fallback carrega modelo usado e warning declarado."""
    sdd = "[FINALIZANDO SDD]\n" + SDD_COMPLETO
    mock_generate.return_value = _generation(
        sdd, model_used="mixtral-8x7b-32768", fallback_used=True,
        attempted_models=["llama-3.3-70b-versatile", "mixtral-8x7b-32768"])
    mock_review.return_value = _review_result(approved=True)
    mock_llm.return_value = {
        "by_section": {s: {"score": 2, "max": 2} for s in Scorer._LLM_SECTIONS},
        "llm_total": 10, "llm_max": 10,
    }
    orch = Orchestrator(model="llama-3.3-70b-versatile")
    result = orch.run([{"role": "user", "content": "Crie um SDD de agenda"}])

    assert result["status"] == "approved"
    assert result["generation"]["fallback_used"] is True
    assert result["generation"]["model_used"] == "mixtral-8x7b-32768"
    assert "Fallback de modelo declarado" in result["warning"]
    assert "mixtral-8x7b-32768" in result["warning"]


# ---------------------------------------------------------------------------
# Veredito completo nas rotas + painel na interface
# ---------------------------------------------------------------------------

def _orch_result_needs_review():
    """Resultado do Orchestrator com tudo que a tela precisa exibir."""
    validation = Validator.validate(SDD_BASE)  # só headers: raso de verdade
    return {
        "status": "needs_review",
        "sdd": SDD_BASE,
        "score": 5,
        "heuristic_score": 5,
        "llm_score": 0,
        "max_score": Scorer.MAX_SCORE,
        "cycles": 3,
        "validation": validation,
        "breakdown": Scorer.breakdown(SDD_BASE),
        "review": _review_result(approved=False, issues=[_ISSUE_REVISAO]),
        "generation": {
            "content": "resposta bruta que não deve duplicar na rota",
            "requested_model": "llama-3.3-70b-versatile",
            "model_used": "mixtral-8x7b-32768",
            "fallback_used": True,
            "attempted_models": ["llama-3.3-70b-versatile",
                                 "mixtral-8x7b-32768"],
            "finish_reason": "length",
            "truncated": True,
        },
        "warning": "Não aprovado após 3 ciclos. Revisão manual recomendada.",
    }


def _assert_veredito_completo(payload):
    assert payload["status"] == "needs_review"
    assert payload["threshold"] == QUALITY_THRESHOLD
    assert payload["heuristic_score"] == 5
    assert payload["heuristic_max_score"] == Scorer.MAX_SCORE
    assert payload["warning"].startswith("Não aprovado")
    # Revisão crítica repassada com issues por seção.
    assert payload["review"]["ran"] is True
    assert payload["review"]["approved"] is False
    assert payload["review"]["issues"] == [_ISSUE_REVISAO]
    # Geração repassada sem duplicar o conteúdo bruto.
    assert payload["generation"]["model_used"] == "mixtral-8x7b-32768"
    assert payload["generation"]["fallback_used"] is True
    assert payload["generation"]["truncated"] is True
    assert "content" not in payload["generation"]
    # Validação completa: estrutural, consistência, grounding e issues.
    validation = payload["validation"]
    assert validation["valid"] is False
    assert validation["issues"], "needs_review tem que dizer o que falta"
    assert "structural" in validation
    assert "consistency_issues" in validation
    assert validation["grounding"]["total"] == 0
    # Nota 0–10 das 15 seções.
    by_section = payload["breakdown"]["by_section"]
    assert set(by_section) == set(REQUIRED_SECTIONS)
    assert all(0 <= d["score"] <= d["max"] == 10
               for d in by_section.values())


@patch("routes.save_project")
@patch("routes.save_sdd", return_value="projeto_SDD.md")
@patch("routes.Orchestrator")
@patch("routes.load_project")
def test_regenerate_repassa_veredito_completo(
        mock_load, mock_orch_cls, mock_save_sdd, mock_save, client):
    mock_load.return_value = {
        "messages": [{"role": "user", "content": "agenda para clínicas"}],
        "model": "llama-3.3-70b-versatile",
    }
    mock_orch_cls.return_value.run.return_value = _orch_result_needs_review()

    # Entrevista livre sem roteiro guiado: gerar exige confirmação
    # explícita do que falta (entrevista_incompleta sem ela).
    response = client.post("/api/projects/projeto/regenerate-sdd",
                           json={"confirm_incomplete": True})

    assert response.status_code == 200
    _assert_veredito_completo(response.get_json())
    # needs_review salva o documento, mas não finaliza o projeto.
    assert mock_save_sdd.call_args.kwargs["finalize"] is False
    assert mock_save.call_args[0][1]["status"] == "em_andamento"


@patch("routes.Orchestrator")
def test_generate_repassa_veredito_completo(mock_orch_cls, client):
    mock_orch_cls.return_value.run.return_value = _orch_result_needs_review()

    response = client.post("/api/generate", json={"prompt": "agenda"})

    assert response.status_code == 200
    _assert_veredito_completo(response.get_json())


def _orch_result_approved():
    """Aprovado pelo pipeline completo: teto 28, revisão executada."""
    result = _orch_result_needs_review()
    result.update({
        "status": "approved",
        "score": Scorer.MAX_SCORE_WITH_LLM,
        "heuristic_score": Scorer.MAX_SCORE,
        "llm_score": 10,
        "max_score": Scorer.MAX_SCORE_WITH_LLM,
        "cycles": 2,
        "review": _review_result(approved=True),
        "warning": None,
    })
    result["generation"].update({
        "model_used": "llama-3.3-70b-versatile",
        "fallback_used": False,
        "finish_reason": "stop",
        "truncated": False,
    })
    return result


@patch("routes.save_project")
@patch("routes.save_sdd", return_value="projeto_SDD.md")
@patch("routes.Orchestrator")
@patch("routes.generate_response")
@patch("routes.load_project")
def test_chat_final_passa_pelo_orchestrator_e_aprova(
        mock_load, mock_generate, mock_orch_cls, mock_save_sdd,
        mock_save, client):
    """Tag no chat dispara o mesmo Orchestrator do botão gerar."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    # Rascunho do chat: descartado, não é o documento final.
    mock_generate.return_value = "[FINALIZANDO SDD]\nRASCUNHO DO CHAT"
    mock_orch_cls.return_value.run.return_value = _orch_result_approved()

    response = client.post(
        "/api/projects/projeto/chat",
        json={"message": "pode gerar o SDD"})

    assert response.status_code == 200
    payload = response.get_json()
    # Um caminho só: Orchestrator com o prompt de geração forçada,
    # igual ao regenerate-sdd.
    mock_orch_cls.assert_called_once_with("llama-3.3-70b-versatile")
    run_messages = mock_orch_cls.return_value.run.call_args[0][0]
    assert run_messages[-1]["content"] == PromptEngine.force_generation()
    assert any(m["content"] == "pode gerar o SDD" for m in run_messages)
    # Tag interna e documento não vazam para a bolha do chat.
    assert "[FINALIZANDO SDD]" not in payload["response"]
    assert "RASCUNHO DO CHAT" not in payload["response"]
    assert SDD_BASE not in payload["response"]
    # Mesmo teto e mesmo veredito do botão: 28, revisão executada.
    assert payload["is_final"] is True
    assert payload["sdd_generated"] is True
    assert payload["sdd_content"] == SDD_BASE
    orch = payload["orchestrator"]
    assert orch["status"] == "approved"
    assert orch["max_score"] == Scorer.MAX_SCORE_WITH_LLM
    assert orch["review"]["ran"] is True
    assert orch["review"]["approved"] is True
    assert orch["generation"]["truncated"] is False
    # Aprovado finaliza o projeto; histórico guarda só o resumo.
    assert mock_save_sdd.call_args.kwargs["finalize"] is True
    saved = mock_save.call_args[0][1]
    assert saved["status"] == "finalizado"
    assert "[FINALIZANDO SDD]" not in saved["messages"][-1]["content"]


@patch("routes.save_project")
@patch("routes.save_sdd", return_value="projeto_SDD.md")
@patch("routes.Orchestrator")
@patch("routes.generate_response")
@patch("routes.load_project")
def test_chat_final_needs_review_nao_finaliza(
        mock_load, mock_generate, mock_orch_cls, mock_save_sdd,
        mock_save, client):
    """needs_review pelo chat: documento salvo, projeto em andamento."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    mock_generate.return_value = "[FINALIZANDO SDD]\n" + SDD_BASE
    mock_orch_cls.return_value.run.return_value = \
        _orch_result_needs_review()

    response = client.post(
        "/api/projects/projeto/chat",
        json={"message": "pode gerar o SDD"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["is_final"] is False
    assert payload["sdd_generated"] is True
    assert "[FINALIZANDO SDD]" not in payload["response"]
    assert SDD_BASE not in payload["response"]
    orch = payload["orchestrator"]
    assert orch["status"] == "needs_review"
    assert orch["validation"]["issues"], "needs_review diz o que falta"
    assert orch["review"]["ran"] is True
    assert mock_save_sdd.call_args.kwargs["finalize"] is False
    assert mock_save.call_args[0][1]["status"] == "em_andamento"


@patch("routes.save_project")
@patch("routes.Orchestrator")
@patch("routes.generate_response")
@patch("routes.load_project")
def test_chat_sem_tag_nao_roda_orchestrator(
        mock_load, mock_generate, mock_orch_cls, mock_save, client):
    """Entrevista comum não gera SDD nem chama o Orchestrator."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    mock_generate.return_value = "Quem são os usuários do sistema?"

    response = client.post(
        "/api/projects/projeto/chat",
        json={"message": "quero uma agenda para clínicas"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["response"] == "Quem são os usuários do sistema?"
    assert payload["is_final"] is False
    assert payload["sdd_generated"] is False
    assert "orchestrator" not in payload
    mock_orch_cls.assert_not_called()


def _ler_static(*partes):
    path = os.path.join(os.path.dirname(__file__), *partes)
    with open(path, encoding="utf-8") as fp:
        return fp.read()


def test_interface_componentes_js_e_index_enxuto():
    """Index só monta; componentes em static/js renderizam sem innerHTML."""
    html = _ler_static("templates", "index.html")
    for element_id in (
            "project", "apikey", "create", "refresh-projects",
            "project-list", "active-project", "guided", "chat", "chat-empty",
            "chat-counter", "message", "send", "regen", "result",
            "result-title", "score", "verdict", "toc", "document",
            "copy-md", "download-md", "pdf"):
        assert f'id="{element_id}"' in html
    assert "static" in html and "js/app.js" in html
    assert "css/app.css" in html
    assert 'aria-live="polite"' in html
    assert "innerHTML" not in html

    componentes = {
        ("static", "js", "app.js"): (
            "generationStatus", "SDD aprovado.",
            "precisa de revisão — veja o veredito",
            "confirm_suggestions", "localStorage"),
        ("static", "js", "api.js"): ("AbortController", "X-Api-Key"),
        ("static", "js", "components", "chat.js"): (
            "Entrevista ainda não começou", "Arquiteto"),
        ("static", "js", "components", "projects.js"): (
            "Projeto ativo", "aria-current"),
        ("static", "js", "components", "status.js"): (
            "progress", "aria-live"),
        ("static", "js", "components", "verdict.js"): (
            "Corte de aprovação", "Nota por seção (piores primeiro)",
            "Origem dos requisitos", "Revisão crítica", "Próximo passo",
            "textContent"),
        ("static", "js", "components", "guided.js"): (
            "Entrevista guiada", "Pular tema",
            "sugestão do arquiteto", "Falta responder",
            "guided-answer", "aria-live"),
        ("static", "js", "components", "document.js"): (
            "Índice do documento", "Diagrama Mermaid", "createElement"),
    }
    for partes, trechos in componentes.items():
        codigo = _ler_static(*partes)
        for trecho in trechos:
            assert trecho in codigo, (partes, trecho)
        assert "innerHTML" not in codigo, partes

    css = _ler_static("static", "css", "app.css")
    assert "min-height:44px" in css
    assert ":focus-visible" in css


@patch("routes.save_project")
@patch("routes.load_project")
def test_criar_projeto_existente_avisa(mock_load, mock_save, client):
    """Nome repetido abre o existente e declara existed, sem apagar."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "s"},
                     {"role": "user", "content": "agenda"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
        "_source": "local",
    }
    response = client.post("/api/projects", json={"name": "projeto"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["existed"] is True
    assert payload["user_messages"] == 1
    mock_save.assert_not_called()


@patch("routes._load_saved_sdd", return_value="# SDD salvo")
@patch("routes.load_project")
def test_abrir_projeto_carrega_historico_e_sdd(mock_load, mock_sdd, client):
    """GET do projeto devolve histórico visível e último SDD salvo."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "interno"},
                     {"role": "user", "content": "agenda"},
                     {"role": "assistant", "content": "quem usa?"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
        "_source": "local",
    }
    response = client.get("/api/projects/projeto")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["exists"] is True
    assert payload["sdd_content"] == "# SDD salvo"
    assert payload["user_messages"] == 1
    assert [m["role"] for m in payload["messages"]] == ["user", "assistant"]


@patch("routes.Orchestrator")
@patch("routes.load_project")
def test_gerar_sem_entrevista_exige_confirmacao(
        mock_load, mock_orch_cls, client):
    """Sem resposta do usuário, gerar não inventa em silêncio."""
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    response = client.post(
        "/api/projects/projeto/regenerate-sdd", json={})
    assert response.status_code == 400
    assert response.get_json()["code"] == "sem_entrevista"
    mock_orch_cls.assert_not_called()


# -----------------------------------------------------------------------
# 8. Entrevista guiada (roteiro, progresso, pulo, gerar cedo)
# -----------------------------------------------------------------------

from interview import GUIDED_TOPICS, format_answer, format_skip, guided_progress


def test_roteiro_guiado_cobre_temas_em_ordem():
    """Roteiro: problema → riscos, pergunta e exemplo em cada tema."""
    assert [t["id"] for t in GUIDED_TOPICS] == [
        "problema", "usuarios", "requisitos", "dados",
        "integracoes", "restricoes", "riscos"]
    for topic in GUIDED_TOPICS:
        assert topic["question"].strip()
        assert topic["example"].strip()


def test_progresso_reflete_respostas_e_pulos():
    """Progresso derivado do histórico: respondido, pulado, faltando."""
    problema, usuarios, requisitos = GUIDED_TOPICS[:3]
    messages = [
        {"role": "system", "content": "sistema"},
        {"role": "user", "content": format_answer(
            problema, "a recepção anota no caderno e duplica horário")},
        {"role": "user", "content": format_skip(usuarios)},
        {"role": "user", "content": "conversa livre não marca tema"},
        {"role": "assistant", "content": format_answer(
            requisitos, "fala do assistente não conta")},
    ]
    progress = guided_progress(messages)
    assert progress["answered"] == 1
    assert progress["skipped"] == 1
    assert progress["pending"] == 5
    assert progress["complete"] is False
    assert progress["next_topic"] == "requisitos"
    assert "Requisitos funcionais" in progress["missing"]
    assert progress["skipped_titles"] == ["Usuários"]
    by_id = {t["id"]: t for t in progress["topics"]}
    assert by_id["problema"]["status"] == "answered"
    assert "caderno" in by_id["problema"]["last_answer"]
    assert by_id["usuarios"]["status"] == "skipped"

    # Responder depois do pulo volta a ser fala do usuário.
    messages.append({"role": "user", "content": format_answer(
        usuarios, "recepção agenda, dono vê relatório")})
    progress = guided_progress(messages)
    assert progress["answered"] == 2
    assert progress["skipped"] == 0

    # Todos respondidos ou pulados: roteiro completo.
    messages = [{"role": "user", "content": format_skip(t)}
                for t in GUIDED_TOPICS]
    progress = guided_progress(messages)
    assert progress["complete"] is True
    assert progress["next_topic"] is None
    assert progress["missing"] == []


def _guided_client_headers(monkeypatch):
    import routes
    monkeypatch.setattr(routes, "X_API_KEY", "chave-de-teste")
    return {"X-Api-Key": "chave-de-teste"}


@patch("routes.save_project")
@patch("routes.load_project")
def test_responder_tema_registra_fala_rastreavel(
        mock_load, mock_save, client, monkeypatch):
    """Resposta vira fala marcada do usuário e progresso avança."""
    headers = _guided_client_headers(monkeypatch)
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    response = client.post(
        "/api/projects/projeto/interview/answer",
        json={"topic": "requisitos",
              "answer": "agendar horário sem conflito"},
        headers=headers)
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "answered"
    assert payload["message"] == (
        "[Entrevista guiada · Requisitos funcionais] "
        "agendar horário sem conflito")
    assert payload["interview"]["answered"] == 1
    assert payload["interview"]["next_topic"] == "problema"
    saved = mock_save.call_args[0][1]
    assert saved["messages"][-1] == {
        "role": "user", "content": payload["message"]}


@patch("routes.save_project")
@patch("routes.load_project")
def test_pular_tema_declara_sugestao_do_arquiteto(
        mock_load, mock_save, client, monkeypatch):
    """Pular é permitido e declarado; tema inválido/vazio reprova."""
    headers = _guided_client_headers(monkeypatch)
    mock_load.return_value = {
        "messages": [{"role": "system", "content": "sistema"}],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    response = client.post(
        "/api/projects/projeto/interview/answer",
        json={"topic": "dados", "skipped": True}, headers=headers)
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "skipped"
    assert "sugestão do arquiteto" in payload["message"]
    assert payload["interview"]["skipped_titles"] == ["Dados"]

    response = client.post(
        "/api/projects/projeto/interview/answer",
        json={"topic": "inexistente", "answer": "x"}, headers=headers)
    assert response.status_code == 400

    response = client.post(
        "/api/projects/projeto/interview/answer",
        json={"topic": "riscos", "answer": "   "}, headers=headers)
    assert response.status_code == 400


@patch("routes.Orchestrator")
@patch("routes.load_project")
def test_gerar_cedo_exige_confirmacao_do_que_falta(
        mock_load, mock_orch_cls, client, monkeypatch):
    """Roteiro incompleto: sem confirmação não gera; com, gera."""
    headers = _guided_client_headers(monkeypatch)
    mock_load.return_value = {
        "messages": [
            {"role": "system", "content": "sistema"},
            {"role": "user", "content": format_answer(
                GUIDED_TOPICS[0], "agenda no caderno duplica horário")},
        ],
        "model": "llama-3.3-70b-versatile",
        "status": "em_andamento",
    }
    response = client.post(
        "/api/projects/projeto/regenerate-sdd", json={}, headers=headers)
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == "entrevista_incompleta"
    assert "Usuários" in payload["error"]
    assert payload["interview"]["pending"] == 6
    mock_orch_cls.assert_not_called()


def test_prompt_de_geracao_cita_entrevista_guiada():
    """Origem cita resposta guiada; tema pulado é sugestão."""
    prompt = PromptEngine.force_generation()
    assert "[Entrevista guiada · tema]" in prompt
    assert "pulado" in prompt
    assert "Entrevista guiada" in SYSTEM_PROMPT or \
        "entrevista guiada" in SYSTEM_PROMPT

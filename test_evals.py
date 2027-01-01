# test_evals.py — conjunto de avaliação do SDD com gabarito (evals/).
#
# Offline e determinístico: nenhum teste chama rede nem precisa de chave.
# A linha de base em evals/baseline.json é o piso registrado dos exemplos
# versionados; regressão abaixo dela falha aqui e na CI.
import json
import os
import sys
from pathlib import Path

sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "evals"))

import eval_runner  # noqa: E402

CASES = eval_runner.load_cases()
BASELINE = eval_runner.load_baseline()
EVALS_DIR = Path(__file__).parent / "evals"


def _example(case):
    return (EVALS_DIR / case["example_sdd"]).read_text(encoding="utf-8")


# -----------------------------------------------------------------------
# Casos: gabarito íntegro e rastreável à entrevista fictícia
# -----------------------------------------------------------------------

def test_cinco_casos_dos_dominios_esperados():
    assert len(CASES) >= 5
    assert {c["domain"] for c in CASES} >= {
        "varejo", "clínica", "logística", "educação", "SaaS B2B"}


def test_gabarito_completo_por_caso():
    for case in CASES:
        expected = case["expected"]
        assert len(expected["functional_requirements"]) >= 5, case["id"]
        assert len(expected["entities"]) >= 2, case["id"]
        assert len(expected["endpoints"]) >= 2, case["id"]
        assert len(expected["risks"]) >= 3, case["id"]
        assert expected["forbidden"], case["id"]
        assert (EVALS_DIR / case["example_sdd"]).exists(), case["id"]


def test_origem_do_gabarito_vem_da_entrevista_ou_e_sugestao():
    for case in CASES:
        falas = [m["content"] for m in case["interview"] if m["role"] == "user"]
        for rf in case["expected"]["functional_requirements"]:
            assert rf["origin"] == eval_runner.SUGGESTION_MARKER \
                or rf["origin"] in falas, (case["id"], rf["id"])


def test_proibido_nao_aparece_na_entrevista():
    # Se a entrevista citasse o termo, ele deixaria de ser invenção proibida.
    for case in CASES:
        entrevista = eval_runner._norm(
            " ".join(m["content"] for m in case["interview"]))
        for termo in case["expected"]["forbidden"]:
            assert eval_runner._norm(termo) not in entrevista, (case["id"], termo)


# -----------------------------------------------------------------------
# Runner offline: exemplos versionados contra o gabarito e a linha de base
# -----------------------------------------------------------------------

def test_exemplos_offline_validos_cobertura_total_sem_invencao():
    for case in CASES:
        result = eval_runner.evaluate_case(case, _example(case))
        assert result["valid"], (case["id"], result["issues"])
        assert result["coverage"] == 1.0, (case["id"], result["missing"])
        assert result["forbidden_hits"] == [], case["id"]
        assert result["grounding"]["missing"] == [], case["id"]


def test_sem_regressao_contra_linha_de_base():
    results = eval_runner.run_offline(CASES)
    assert eval_runner.check_baseline(results, BASELINE) == []


def test_linha_de_base_cobre_todos_os_casos():
    assert set(BASELINE["cases"]) == {c["id"] for c in CASES}
    aggregate = BASELINE["aggregate"]
    assert aggregate["valid_cases"] == len(CASES)
    assert aggregate["forbidden_hits"] == 0


# -----------------------------------------------------------------------
# Runner detecta o que o gabarito manda detectar
# -----------------------------------------------------------------------

def test_runner_aponta_rf_faltando():
    case = CASES[0]
    sdd = _example(case).replace("catálogo", "vitrine").replace("Catálogo", "Vitrine")
    result = eval_runner.evaluate_case(case, sdd)
    assert result["coverage"] < 1.0
    assert result["missing"]["functional_requirements"], result["missing"]


def test_runner_aponta_invencao_proibida():
    case = CASES[0]
    termo = case["expected"]["forbidden"][0]
    sdd = _example(case) + f"\n\nTambém terá {termo} em breve.\n"
    result = eval_runner.evaluate_case(case, sdd)
    assert result["forbidden_hits"] == [termo]


def test_runner_aponta_origem_trocada():
    case = CASES[0]
    origem = case["expected"]["functional_requirements"][0]["origin"]
    sdd = _example(case).replace(origem, "fala que o usuário nunca disse")
    result = eval_runner.evaluate_case(case, sdd)
    faltando = result["missing"]["functional_requirements"]
    assert faltando and faltando[0]["origin_missing"] is True


def test_regressao_abaixo_da_base_e_apontada():
    results = eval_runner.run_offline(CASES)
    results[0] = dict(results[0], score=results[0]["score"] - 1)
    regressions = eval_runner.check_baseline(results, BASELINE)
    assert any(CASES[0]["id"] in item for item in regressions)


def test_relatorio_legivel_e_json_serializavel():
    results = eval_runner.run_offline(CASES)
    report = eval_runner.format_report(
        results, eval_runner.check_baseline(results, BASELINE))
    assert "Agregado:" in report
    assert "Sem regressão" in report
    json.dumps({"results": results}, ensure_ascii=False)


def test_modo_ao_vivo_sem_chave_falha_declarando(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    try:
        eval_runner.run_live(CASES[:1])
    except SystemExit as exc:
        assert "GROQ_API_KEY" in str(exc)
    else:
        raise AssertionError("run_live sem chave deveria declarar a falta")

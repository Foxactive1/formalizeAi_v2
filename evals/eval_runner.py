# evals/eval_runner.py — conjunto de avaliação do SDD com gabarito.
#
# Degrau 7 do plano de nível: em vez de afirmar que cada mudança melhora o
# SDD, medir. Cada caso em cases.json é uma entrevista fictícia com gabarito
# (RFs esperados com origem, entidades, endpoints, riscos e o que NÃO pode
# inventar). O runner avalia um SDD contra o gabarito de forma determinística
# e sem rede: validador/scorer/grounding existentes + cobertura do gabarito.
#
# Uso:
#   python evals/eval_runner.py --offline                  # exemplos versionados
#   python evals/eval_runner.py --offline --check-baseline # falha se regredir
#   python evals/eval_runner.py --offline --json           # relatório em JSON
#   GROQ_API_KEY=... python evals/eval_runner.py --live    # gera de verdade
#                                                          # (fora da CI)
import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scorer import Scorer  # noqa: E402
from validator import Validator, split_sections  # noqa: E402

RF_SECTION = "## 4. Requisitos Funcionais"
DATA_SECTION = "## 7. Modelo de Dados"
API_SECTION = "## 8. APIs"
RISK_SECTION = "## 14. Riscos"
SUGGESTION_MARKER = "*(Sugestão do Arquiteto)*"


def _norm(text: str) -> str:
    """Minúsculas sem acento, para casar gabarito e SDD sem fragilidade."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def load_cases(path: Path = EVALS_DIR / "cases.json") -> list:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cases"]


def load_baseline(path: Path = EVALS_DIR / "baseline.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate_case(case: dict, sdd: str) -> dict:
    """Avalia um SDD contra o gabarito do caso. Determinístico, sem rede."""
    expected = case["expected"]
    sections = split_sections(sdd or "")
    rf_body = _norm(sections.get(RF_SECTION, ""))
    data_body = _norm(sections.get(DATA_SECTION, ""))
    api_body = _norm(sections.get(API_SECTION, ""))
    risk_body = _norm(sections.get(RISK_SECTION, ""))
    whole = _norm(sdd)

    missing = {"functional_requirements": [], "entities": [],
               "endpoints": [], "risks": []}
    covered = total = 0

    for rf in expected["functional_requirements"]:
        total += 1
        keywords_ok = all(_norm(kw) in rf_body for kw in rf["keywords"])
        origin_ok = _norm(rf["origin"]) in rf_body
        if keywords_ok and origin_ok:
            covered += 1
        else:
            missing["functional_requirements"].append({
                "id": rf["id"],
                "keywords_missing": [kw for kw in rf["keywords"]
                                     if _norm(kw) not in rf_body],
                "origin_missing": not origin_ok,
            })

    for entity in expected["entities"]:
        total += 1
        stem = _norm(entity)
        if stem in data_body and stem in api_body:
            covered += 1
        else:
            missing["entities"].append(entity)

    for endpoint in expected["endpoints"]:
        total += 1
        label = f"{endpoint['method']} {endpoint['path']}"
        if _norm(label) in api_body:
            covered += 1
        else:
            missing["endpoints"].append(label)

    for risk in expected["risks"]:
        total += 1
        if _norm(risk) in risk_body:
            covered += 1
        else:
            missing["risks"].append(risk)

    forbidden_hits = [term for term in expected["forbidden"]
                      if _norm(term) in whole]
    validation = Validator.validate(sdd or "")
    breakdown = Scorer.breakdown(sdd or "", use_llm=False)
    section_scores = breakdown["by_section"]

    return {
        "id": case["id"],
        "domain": case["domain"],
        "valid": validation["valid"],
        "score": breakdown["total"],
        "max_score": breakdown["max"],
        "min_section_score": min(
            (s["score"] for s in section_scores.values()), default=0),
        "grounding": validation["grounding"],
        "coverage": round(covered / total, 4) if total else 0.0,
        "covered": covered,
        "expected_total": total,
        "missing": missing,
        "forbidden_hits": forbidden_hits,
        "issues": validation["issues"],
    }


def aggregate(results: list) -> dict:
    if not results:
        return {"valid_cases": 0, "mean_score": 0.0, "mean_coverage": 0.0,
                "forbidden_hits": 0}
    return {
        "valid_cases": sum(1 for r in results if r["valid"]),
        "mean_score": round(sum(r["score"] for r in results) / len(results), 2),
        "mean_coverage": round(
            sum(r["coverage"] for r in results) / len(results), 4),
        "forbidden_hits": sum(len(r["forbidden_hits"]) for r in results),
    }


def check_baseline(results: list, baseline: dict) -> list:
    """Regressões contra a linha de base registrada (lista legível)."""
    regressions = []
    by_id = {r["id"]: r for r in results}
    for case_id, floor in baseline["cases"].items():
        result = by_id.get(case_id)
        if result is None:
            regressions.append(f"{case_id}: caso ausente na avaliação")
            continue
        if floor["valid"] and not result["valid"]:
            regressions.append(f"{case_id}: deixou de ser válido "
                               f"({len(result['issues'])} issue(s))")
        if result["score"] < floor["score"]:
            regressions.append(f"{case_id}: score {result['score']} "
                               f"abaixo da base {floor['score']}")
        if result["coverage"] < floor["coverage"]:
            regressions.append(f"{case_id}: cobertura {result['coverage']} "
                               f"abaixo da base {floor['coverage']}")
        if len(result["forbidden_hits"]) > floor["forbidden_hits"]:
            regressions.append(f"{case_id}: invenções proibidas "
                               f"{result['forbidden_hits']}")
    agg, agg_floor = aggregate(results), baseline["aggregate"]
    if agg["valid_cases"] < agg_floor["valid_cases"]:
        regressions.append(f"agregado: {agg['valid_cases']} casos válidos, "
                           f"base {agg_floor['valid_cases']}")
    if agg["mean_score"] < agg_floor["mean_score"]:
        regressions.append(f"agregado: score médio {agg['mean_score']}, "
                           f"base {agg_floor['mean_score']}")
    if agg["mean_coverage"] < agg_floor["mean_coverage"]:
        regressions.append(f"agregado: cobertura média {agg['mean_coverage']}, "
                           f"base {agg_floor['mean_coverage']}")
    if agg["forbidden_hits"] > agg_floor["forbidden_hits"]:
        regressions.append(f"agregado: {agg['forbidden_hits']} invenção(ões) "
                           f"proibida(s), base {agg_floor['forbidden_hits']}")
    return regressions


def format_report(results: list, regressions: list = None) -> str:
    lines = ["Avaliação do SDD contra o gabarito (evals/cases.json)", ""]
    for r in results:
        status = "válido" if r["valid"] else "INVÁLIDO"
        lines.append(
            f"- {r['id']} ({r['domain']}): {status}, score "
            f"{r['score']}/{r['max_score']}, cobertura {r['coverage']:.0%} "
            f"({r['covered']}/{r['expected_total']}), grounding "
            f"{r['grounding']['from_user']} do usuário + "
            f"{r['grounding']['suggested']} sugerido(s), pior seção "
            f"{r['min_section_score']}/10")
        for kind, items in r["missing"].items():
            if items:
                lines.append(f"    faltando ({kind}): {items}")
        if r["forbidden_hits"]:
            lines.append(f"    INVENTOU o que não podia: {r['forbidden_hits']}")
        for issue in r["issues"]:
            lines.append(f"    issue: {issue}")
    agg = aggregate(results)
    lines += ["",
              f"Agregado: {agg['valid_cases']}/{len(results)} casos válidos, "
              f"score médio {agg['mean_score']}, cobertura média "
              f"{agg['mean_coverage']:.0%}, invenções proibidas "
              f"{agg['forbidden_hits']}"]
    if regressions is not None:
        if regressions:
            lines.append("REGRESSÃO contra evals/baseline.json:")
            lines.extend(f"  - {item}" for item in regressions)
        else:
            lines.append("Sem regressão contra evals/baseline.json.")
    return "\n".join(lines)


def run_offline(cases: list) -> list:
    """Avalia os SDDs de exemplo versionados. Sem rede, sem chave (CI)."""
    results = []
    for case in cases:
        sdd = (EVALS_DIR / case["example_sdd"]).read_text(encoding="utf-8")
        results.append(evaluate_case(case, sdd))
    return results


def run_live(cases: list) -> list:
    """Gera o SDD de cada entrevista com o Orchestrator real. Fora da CI:
    exige GROQ_API_KEY e rede; serve para medir o gerador, não o exemplo."""
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("Modo ao vivo exige GROQ_API_KEY no ambiente "
                         "(nunca no repositório).")
    from config import DEFAULT_MODEL
    from orchestrator import Orchestrator

    results = []
    for case in cases:
        outcome = Orchestrator(DEFAULT_MODEL).run(case["interview"])
        results.append(evaluate_case(case, outcome.get("sdd", "")))
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Avalia SDDs contra o gabarito de evals/cases.json")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true",
                      help="SDDs de exemplo versionados, sem rede (CI)")
    mode.add_argument("--live", action="store_true",
                      help="gera com o Orchestrator real (exige GROQ_API_KEY)")
    parser.add_argument("--check-baseline", action="store_true",
                        help="falha (exit 1) se regredir vs evals/baseline.json")
    parser.add_argument("--case", help="avalia só o caso com este id")
    parser.add_argument("--json", action="store_true",
                        help="relatório em JSON em vez de texto")
    args = parser.parse_args(argv)

    cases = load_cases()
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            parser.error(f"caso desconhecido: {args.case}")
    results = run_offline(cases) if args.offline else run_live(cases)
    regressions = check_baseline(results, load_baseline()) \
        if args.check_baseline and not args.case else None

    if args.json:
        print(json.dumps({"results": results, "aggregate": aggregate(results),
                          "regressions": regressions},
                         ensure_ascii=False, indent=2))
    else:
        print(format_report(results, regressions))
    return 1 if regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())

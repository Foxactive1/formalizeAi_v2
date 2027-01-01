# orchestrator.py — FormalizeAI v4.1
#
# MUDANÇAS v4.1:
# - hash() nativo substituído por sha256 (determinístico entre restarts)
# - use_llm=True no ciclo final: após aprovação heurística, o LLM avalia
#   as 5 seções críticas individualmente para enriquecer o score final
# - Threshold adaptativo: score heurístico usa MAX_SCORE (18);
#   score LLM usa MAX_SCORE_WITH_LLM (28) apenas como informação de qualidade
#
# Revisão crítica como gate: depois da aprovação heurística e ANTES da
# aprovação final, o CriticalReviewer avalia o SDD contra o contrato e a
# entrevista. Reprovado volta ao ciclo de correção com as issues no
# fix_prompt; esgotados os ciclos, needs_review expõe as issues. Falha
# do revisor degrada de forma declarada no resultado (review.degraded +
# warning), nunca aprova em silêncio. Flag SDD_REVIEW_ENABLED desliga e
# mantém o comportamento anterior.

import json
import logging
from hashlib import sha256  # FIX: hash() nativo não é determinístico (PYTHONHASHSEED)
from validator import Validator
from scorer import Scorer
from groq_client import generate_with_fallback
from config import (
    QUALITY_THRESHOLD, REQUIRED_SECTIONS, MAX_ORCHESTRATION_CYCLES,
    REVIEW_ENABLED, REVIEW_MODEL,
)
from cache import get_cache, set_cache
from prompt_engine import PromptEngine
from reviewer import CriticalReviewer

log = logging.getLogger("formalizeai")


def _extract_sdd(text: str) -> str:
    """Remove a tag de controle [FINALIZANDO SDD] e retorna apenas o conteúdo."""
    if not text:
        return ""
    if "[FINALIZANDO SDD]" in text:
        text = text.split("[FINALIZANDO SDD]", 1)[1].strip()
    return text


def _safe_json(data: dict) -> dict:
    """Garante que o dicionário seja serializável para JSON."""
    try:
        json.dumps(data)
        return data
    except TypeError:
        clean = {}
        for k, v in data.items():
            try:
                json.dumps({k: v})
                clean[k] = v
            except TypeError:
                clean[k] = str(v)
        return clean


def _cache_key(messages: list, model: str) -> str:
    # FIX: sha256 é determinístico — hash() muda a cada restart por PYTHONHASHSEED
    # A flag/modelo da revisão entram na chave: resultado aprovado sem
    # revisão não pode ser servido depois que o gate é ligado.
    payload = json.dumps(
        {"messages": messages[-5:], "model": model,
         "review_enabled": REVIEW_ENABLED, "review_model": REVIEW_MODEL},
        sort_keys=True)
    return f"orch:{sha256(payload.encode()).hexdigest()}"


class Orchestrator:
    MAX_CYCLES = MAX_ORCHESTRATION_CYCLES

    def __init__(self, model: str):
        self.model = model

    def run(self, messages: list) -> dict:
        # Verifica cache antes de qualquer geração
        cache_key = _cache_key(messages, self.model)
        cached = get_cache(cache_key)
        if cached:
            log.info("Cache hit no Orchestrator")
            return json.loads(cached)

        sdd = ""
        score = 0
        validation = {"valid": False, "missing": REQUIRED_SECTIONS}
        last_response = ""
        interview_messages = list(messages)
        review = {
            "enabled": REVIEW_ENABLED,
            "ran": False,
            "approved": None,
            "verdict": None,
            "issues": [],
            "issues_by_section": {},
            "degraded": False,
            "reason": "revisão crítica não executada: aprovação "
                      "heurística não atingida",
        }

        for cycle in range(1, self.MAX_CYCLES + 1):
            log.info(f"Orchestrator: ciclo {cycle}/{self.MAX_CYCLES} — modelo {self.model}")

            try:
                last_response = generate_with_fallback(messages, preferred_model=self.model)
            except RuntimeError as e:
                log.error(f"Falha total na geração: {e}")
                return _safe_json({
                    "status": "error",
                    "message": str(e),
                    "cycles": cycle,
                })

            sdd = _extract_sdd(last_response)
            validation = Validator.validate(sdd)

            # Ciclos intermediários: usa apenas o score heurístico (rápido, sem custo LLM)
            score = Scorer.score(sdd, use_llm=False)

            log.info(
                f"Ciclo {cycle}: heuristic_score={score}/{Scorer.MAX_SCORE} "
                f"valid={validation['valid']} missing={len(validation['missing'])} "
                f"structural_issues={len(validation.get('issues') or [])} "
                f"consistency_issues={len(validation.get('consistency_issues') or [])}"
            )

            if validation["valid"] and score >= QUALITY_THRESHOLD:
                # Gate de revisão crítica antes da aprovação final.
                review = CriticalReviewer.review(sdd, interview_messages)
                if review["ran"] and not review["approved"]:
                    log.info(
                        f"Ciclo {cycle}: revisão crítica reprovou com "
                        f"{len(review['issues'])} issue(s)")
                    if cycle < self.MAX_CYCLES:
                        fix_msg = PromptEngine.fix_prompt(
                            validation, score, Scorer.MAX_SCORE,
                            section_scores=Scorer.section_scores(sdd),
                            review_issues=review["issues"])
                        messages = messages + [
                            {"role": "user", "content": fix_msg}]
                        continue
                    break  # ciclos esgotados: needs_review expõe as issues

                # Aprovado no gate (ou revisão desligada/degradada de forma
                # declarada) — LLM scoring final enriquece o score.
                log.info("Threshold heurístico atingido — executando LLM scoring final...")
                llm_result = Scorer.score_sections_with_llm(sdd)
                final_score = min(
                    score + llm_result["llm_total"], Scorer.MAX_SCORE_WITH_LLM)
                breakdown = Scorer.breakdown(sdd, use_llm=False)
                breakdown["llm_score"] = llm_result["llm_total"]
                breakdown["total"] = final_score
                breakdown["max"] = Scorer.MAX_SCORE_WITH_LLM
                breakdown["details"] = breakdown["details"] + [
                    {"criterion": f"[LLM] {name}", "type": "llm",
                     "points": data["score"], "max_points": data["max"],
                     "hit": data["score"] > 0}
                    for name, data in llm_result["by_section"].items()
                ]

                log.info(
                    f"LLM score: {llm_result['llm_total']}/{llm_result['llm_max']} | "
                    f"Score combinado final: {final_score}/{Scorer.MAX_SCORE_WITH_LLM}"
                )

                result = {
                    "status": "approved",
                    "sdd": sdd,
                    "score": final_score,
                    "heuristic_score": score,
                    "llm_score": llm_result["llm_total"],
                    "max_score": Scorer.MAX_SCORE_WITH_LLM,
                    "cycles": cycle,
                    "validation": validation,
                    "breakdown": breakdown,
                    "llm_sections": llm_result["by_section"],
                    "review": review,
                }
                if review.get("degraded"):
                    # Não aprova em silêncio: a degradação vai declarada.
                    result["warning"] = (
                        "Aprovado sem revisão crítica: "
                        + (review.get("reason") or "revisor indisponível")
                        + ". Revisão manual recomendada."
                    )
                result = _safe_json(result)
                set_cache(cache_key, json.dumps(result))
                return result

            # Não atingiu o threshold — injeta prompt de correção para o próximo ciclo
            if cycle < self.MAX_CYCLES:
                fix_msg = PromptEngine.fix_prompt(
                    validation, score, Scorer.MAX_SCORE,
                    section_scores=Scorer.section_scores(sdd))
                messages = messages + [{"role": "user", "content": fix_msg}]
                log.info(f"Ciclo {cycle} insuficiente — injetando prompt de correção")

        # Esgotou todos os ciclos sem aprovação — retorna o melhor resultado obtido
        breakdown = Scorer.breakdown(sdd, use_llm=False)
        review_note = ""
        if review.get("ran") and not review.get("approved"):
            review_note = (
                f" Revisão crítica reprovou com {len(review['issues'])} "
                f"issue(s) expostas em review.issues."
            )
        elif review.get("degraded"):
            review_note = (
                " " + (review.get("reason") or "Revisão crítica não rodou.")
                + "."
            )
        return _safe_json({
            "status": "needs_review",
            "sdd": sdd,
            "score": score,
            "heuristic_score": score,
            "llm_score": 0,
            "max_score": Scorer.MAX_SCORE,
            "cycles": self.MAX_CYCLES,
            "validation": validation,
            "breakdown": breakdown,
            "review": review,
            "warning": (
                f"Não aprovado após {self.MAX_CYCLES} ciclos "
                f"(score {score}/{Scorer.MAX_SCORE}, threshold {QUALITY_THRESHOLD}, "
                f"{len(validation.get('issues') or [])} falta(s) estrutural(is)/"
                f"de consistência).{review_note} "
                "Revisão manual recomendada."
            ),
        })

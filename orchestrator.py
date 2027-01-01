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
    GENERATION_TEMPERATURE, GENERATION_MAX_TOKENS, ALLOW_WEAK_FALLBACK,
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
         "review_enabled": REVIEW_ENABLED, "review_model": REVIEW_MODEL,
         "generation_temperature": GENERATION_TEMPERATURE,
         "generation_max_tokens": GENERATION_MAX_TOKENS,
         "allow_weak_fallback": ALLOW_WEAK_FALLBACK},
        sort_keys=True)
    return f"orch:{sha256(payload.encode()).hexdigest()}"


def _normalize_generation(raw, requested_model: str) -> dict:
    """Normaliza a geração para dict com metadados declarados.

    generate_with_fallback retorna dict (modelo usado, fallback,
    finish_reason, truncamento); texto puro (mocks/compatibilidade)
    vira dict assumindo o modelo solicitado, sem fallback.
    """
    if isinstance(raw, dict):
        generation = dict(raw)
        generation.setdefault("content", "")
        generation.setdefault("requested_model", requested_model)
        generation.setdefault(
            "model_used", generation.get("model") or requested_model)
        generation.setdefault(
            "fallback_used",
            generation["model_used"] != generation["requested_model"])
        generation.setdefault("attempted_models", [generation["model_used"]])
        generation.setdefault("finish_reason", None)
        generation.setdefault(
            "truncated", generation["finish_reason"] == "length")
        return generation
    return {
        "content": raw or "",
        "requested_model": requested_model,
        "model_used": requested_model,
        "fallback_used": False,
        "attempted_models": [requested_model],
        "finish_reason": None,
        "truncated": False,
    }


def _is_truncated(generation: dict, sdd: str) -> bool:
    """Truncamento: finish_reason length ou última seção ausente.

    Resposta curta sem nenhuma seção não é truncamento (é só ruim);
    documento que começou o SDD e não chegou à seção 15 foi cortado
    ou parou no meio — nos dois casos, não passa como completo.
    """
    if generation.get("truncated") or \
            generation.get("finish_reason") == "length":
        return True
    if not sdd or "## 1." not in sdd:
        return False
    return REQUIRED_SECTIONS[-1].lower() not in sdd.lower()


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
        generation = _normalize_generation("", self.model)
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
                raw_generation = generate_with_fallback(messages, preferred_model=self.model)
            except RuntimeError as e:
                log.error(f"Falha total na geração: {e}")
                return _safe_json({
                    "status": "error",
                    "message": str(e),
                    "cycles": cycle,
                    "generation": {
                        "requested_model": self.model,
                        "model_used": None,
                        "fallback_used": False,
                        "attempted_models": [],
                        "finish_reason": None,
                        "truncated": False,
                    },
                })

            generation = _normalize_generation(raw_generation, self.model)
            last_response = generation["content"]
            sdd = _extract_sdd(last_response)
            generation["truncated"] = _is_truncated(generation, sdd)
            if generation["fallback_used"]:
                log.warning(
                    f"Ciclo {cycle}: fallback de modelo declarado — "
                    f"solicitado={generation['requested_model']} "
                    f"usado={generation['model_used']}")
            if generation["truncated"]:
                log.warning(
                    f"Ciclo {cycle}: geração truncada "
                    f"(finish_reason={generation['finish_reason']}) — "
                    f"documento cortado não passa como completo")
            validation = Validator.validate(sdd)

            # Ciclos intermediários: usa apenas o score heurístico (rápido, sem custo LLM)
            score = Scorer.score(sdd, use_llm=False)

            log.info(
                f"Ciclo {cycle}: heuristic_score={score}/{Scorer.MAX_SCORE} "
                f"valid={validation['valid']} missing={len(validation['missing'])} "
                f"structural_issues={len(validation.get('issues') or [])} "
                f"consistency_issues={len(validation.get('consistency_issues') or [])}"
            )

            if validation["valid"] and score >= QUALITY_THRESHOLD \
                    and not generation["truncated"]:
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
                    "generation": generation,
                }
                warnings = []
                if review.get("degraded"):
                    # Não aprova em silêncio: a degradação vai declarada.
                    warnings.append(
                        "Aprovado sem revisão crítica: "
                        + (review.get("reason") or "revisor indisponível")
                        + ". Revisão manual recomendada."
                    )
                if generation["fallback_used"]:
                    warnings.append(
                        "Fallback de modelo declarado: solicitado "
                        f"{generation['requested_model']}, gerado por "
                        f"{generation['model_used']}."
                    )
                if warnings:
                    result["warning"] = " ".join(warnings)
                result = _safe_json(result)
                set_cache(cache_key, json.dumps(result))
                return result

            # Não atingiu o threshold (ou veio truncado) — injeta prompt
            # de correção para o próximo ciclo, declarando o truncamento.
            if cycle < self.MAX_CYCLES:
                fix_msg = PromptEngine.fix_prompt(
                    validation, score, Scorer.MAX_SCORE,
                    section_scores=Scorer.section_scores(sdd),
                    truncated=generation["truncated"])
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
        generation_note = ""
        if generation.get("truncated"):
            generation_note += (
                " Geração truncada (finish_reason="
                f"{generation.get('finish_reason')}, última seção "
                "ausente/incompleta) após todos os ciclos: o documento "
                "cortado não foi aceito como completo."
            )
        if generation.get("fallback_used"):
            generation_note += (
                " Fallback de modelo declarado: solicitado "
                f"{generation.get('requested_model')}, gerado por "
                f"{generation.get('model_used')}."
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
            "generation": generation,
            "warning": (
                f"Não aprovado após {self.MAX_CYCLES} ciclos "
                f"(score {score}/{Scorer.MAX_SCORE}, threshold {QUALITY_THRESHOLD}, "
                f"{len(validation.get('issues') or [])} falta(s) estrutural(is)/"
                f"de consistência).{review_note}{generation_note} "
                "Revisão manual recomendada."
            ),
        })

# reviewer.py — revisão crítica LLM como gate de aprovação do SDD
#
# Antes, o score LLM rodava depois da aprovação heurística, só como
# informação (modelo 8b, seção truncada em 1.500 caracteres): não bloqueava
# nem alimentava correção. Aqui o revisor roda ANTES da aprovação final,
# avalia o documento inteiro contra o contrato e devolve veredito
# estruturado. Reprovado entra no ciclo de correção com as issues;
# falha do revisor degrada de forma declarada no resultado, nunca aprova
# em silêncio.

import json
import logging
import re

from config import (
    GROQ_API_KEY,
    REQUIRED_SECTIONS,
    REVIEW_ENABLED,
    REVIEW_INTERVIEW_MAX_CHARS,
    REVIEW_MAX_CHARS,
    REVIEW_MODEL,
    SECTION_REQUIREMENTS,
)

log = logging.getLogger("formalizeai")

# Marcadores de prompts internos que não são fala do usuário na entrevista.
_INTERNAL_MARKERS = (
    "O SDD gerado não atingiu o padrão mínimo",
    "Com base em TUDO que foi discutido nesta entrevista",
)


def _disabled_result() -> dict:
    return {
        "enabled": False,
        "ran": False,
        "approved": None,
        "verdict": None,
        "issues": [],
        "issues_by_section": {},
        "model": REVIEW_MODEL,
        "degraded": False,
        "reason": "revisão crítica desligada (SDD_REVIEW_ENABLED=false)",
        "char_limit": REVIEW_MAX_CHARS,
        "truncated_sections": [],
    }


def _degraded_result(reason: str) -> dict:
    return {
        "enabled": True,
        "ran": False,
        "approved": None,
        "verdict": None,
        "issues": [],
        "issues_by_section": {},
        "model": REVIEW_MODEL,
        "degraded": True,
        "reason": reason,
        "char_limit": REVIEW_MAX_CHARS,
        "truncated_sections": [],
    }


def _split_sections(sdd: str) -> list:
    """[(header, texto)] na ordem do contrato; seção ausente entra vazia."""
    sections = []
    for header in REQUIRED_SECTIONS:
        pattern = re.compile(
            rf"^{re.escape(header)}.*?(?=^## |\Z)",
            re.MULTILINE | re.DOTALL,
        )
        match = pattern.search(sdd or "")
        sections.append((header, match.group(0).strip() if match else ""))
    return sections


def _fit_sections(sections: list, limit: int) -> tuple:
    """Monta o texto das seções inteiras dentro do limite declarado.

    Sem truncamento cego por seção: se o documento inteiro cabe, vai
    inteiro. Se não cabe, cada seção é resumida proporcionalmente
    mantendo início e fim, com marcador explícito do corte, e a lista
    de seções resumidas volta para o resultado declarar o que houve.
    """
    total = sum(len(text) for _header, text in sections)
    if total <= limit:
        return "\n\n".join(text for _header, text in sections if text), []

    truncated = []
    parts = []
    for header, text in sections:
        if not text:
            continue
        share = max(400, int(limit * len(text) / total))
        if len(text) <= share:
            parts.append(text)
            continue
        truncated.append(header)
        marker = (
            f"\n[... seção resumida para revisão: {share} de "
            f"{len(text)} caracteres, início e fim preservados ...]\n"
        )
        head = max(0, (share - len(marker)) * 2 // 3)
        tail = max(0, share - len(marker) - head)
        parts.append(text[:head] + marker + (text[-tail:] if tail else ""))
    return "\n\n".join(parts), truncated


def _interview_context(messages: list, limit: int) -> str:
    """Falas do usuário na entrevista (sem prompts internos), com limite."""
    turns = []
    for message in messages or []:
        if message.get("role") != "user":
            continue
        content = (message.get("content") or "").strip()
        if not content or content.startswith(_INTERNAL_MARKERS):
            continue
        turns.append(content)
    context = "\n---\n".join(turns)
    if len(context) > limit:
        context = (
            context[:limit]
            + f"\n[... entrevista resumida para revisão: {limit} de "
              f"{len(context)} caracteres ...]"
        )
    return context


def _build_prompt(sdd: str, messages: list) -> tuple:
    sections_text, truncated = _fit_sections(
        _split_sections(sdd), REVIEW_MAX_CHARS)
    contract = "\n".join(
        f"- `{header}`: {SECTION_REQUIREMENTS[header].splitlines()[0]}"
        for header in REQUIRED_SECTIONS
    )
    interview = _interview_context(messages, REVIEW_INTERVIEW_MAX_CHARS)
    prompt = (
        "Você é um revisor crítico de Software Design Documents. Avalie o "
        "SDD abaixo contra o contrato de seções e contra o que foi dito na "
        "entrevista. Reprove se houver: seção superficial ou genérica sem "
        "especificação concreta; incoerência entre seções (requisito, "
        "entidade, endpoint ou tecnologia que não conversa com o resto); "
        "lacuna relevante para implementar; ou invenção sem base na "
        "entrevista que NÃO esteja marcada como *(Sugestão do Arquiteto)*. "
        "Grounding dos RFs: confira a coluna Origem da tabela de Requisitos "
        "Funcionais — RF sem origem, com origem vazia ou com citação que "
        "não consta nas falas do usuário abaixo é invenção sem origem: "
        "issue de severidade alta na seção ## 4. Requisitos Funcionais, "
        "nomeando o RF. RF com *(Sugestão do Arquiteto)* na Origem é "
        "sugestão declarada: NÃO puna nem reprove por isso. "
        "Não reprove por estilo nem por preferência pessoal.\n\n"
        f"Contrato (header exato e conteúdo mínimo de cada seção):\n{contract}\n\n"
        f"Entrevista (falas do usuário, limite de "
        f"{REVIEW_INTERVIEW_MAX_CHARS} caracteres):\n"
        f"{interview or '(sem falas registradas)'}\n\n"
        f"SDD para revisão (limite de {REVIEW_MAX_CHARS} caracteres; "
        f"seções resumidas, se houver, estão marcadas no texto):\n"
        f"{sections_text}\n\n"
        "Responda APENAS com JSON válido, sem markdown, neste formato:\n"
        '{"verdict": "approved" ou "rejected", "issues": ['
        '{"section": "<header exato da seção>", '
        '"issue": "<problema concreto e corrigível>", '
        '"severity": "alta" ou "media"}]}\n'
        "Se aprovar, issues deve ser lista vazia. Cada issue deve apontar "
        "a seção exata e dizer o que corrigir."
    )
    return prompt, truncated


def _normalize_section(name: str) -> str:
    name = (name or "").strip()
    for header in REQUIRED_SECTIONS:
        if name == header or header in name or name in header:
            return header
    return name or "Geral"


def _parse_verdict(raw: str) -> dict:
    """Extrai e valida o veredito estruturado; inválido levanta ValueError."""
    if not raw:
        raise ValueError("resposta vazia do revisor")
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("resposta do revisor sem JSON")
    data = json.loads(raw[start:end + 1])
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict not in ("approved", "rejected"):
        raise ValueError(f"veredito inválido do revisor: {verdict!r}")
    issues = []
    for item in data.get("issues") or []:
        if not isinstance(item, dict):
            continue
        issue = str(item.get("issue") or "").strip()
        if not issue:
            continue
        issues.append({
            "section": _normalize_section(str(item.get("section") or "")),
            "issue": issue,
            "severity": str(item.get("severity") or "media").strip().lower(),
        })
    # Aprovado com issue bloqueante listada é contradição: o gate reprova.
    approved = verdict == "approved" and not issues
    by_section = {}
    for item in issues:
        by_section.setdefault(item["section"], []).append(item["issue"])
    return {
        "enabled": True,
        "ran": True,
        "approved": approved,
        "verdict": "approved" if approved else "rejected",
        "issues": issues,
        "issues_by_section": by_section,
        "model": REVIEW_MODEL,
        "degraded": False,
        "reason": None,
        "char_limit": REVIEW_MAX_CHARS,
        "truncated_sections": [],
    }


def _grounding_issues(sdd: str) -> list:
    """Invenção sem origem não depende do humor do modelo: RF sem Origem
    declarada vira issue alta determinística, mesmo se o LLM aprovar.
    Sugestão marcada não entra aqui — não é punida."""
    from validator import Validator

    grounding = Validator.validate(sdd or "")["grounding"]
    return [
        {
            "section": "## 4. Requisitos Funcionais",
            "issue": (
                f"{rf} sem origem declarada: cite a fala do usuário na "
                "entrevista ou marque *(Sugestão do Arquiteto)* na coluna "
                "Origem (invenção sem origem não aprova)"),
            "severity": "alta",
        }
        for rf in grounding["missing"]
    ]


def _apply_grounding_gate(result: dict, sdd: str) -> dict:
    """Mescla as issues determinísticas de grounding no veredito do LLM."""
    extra = [
        item for item in _grounding_issues(sdd)
        if not any(item["issue"].split(" sem origem")[0] in existing["issue"]
                   for existing in result["issues"])
    ]
    if not extra:
        return result
    result["issues"] = result["issues"] + extra
    for item in extra:
        result["issues_by_section"].setdefault(
            item["section"], []).append(item["issue"])
    result["approved"] = False
    result["verdict"] = "rejected"
    return result


class CriticalReviewer:
    """Gate de revisão crítica; ver review() para o contrato do retorno."""

    @staticmethod
    def review(sdd: str, messages: list = None) -> dict:
        """Revisa o SDD e devolve veredito estruturado.

        Retorno sempre com: enabled, ran, approved (True/False/None),
        verdict, issues [{section, issue, severity}], issues_by_section,
        model, degraded, reason, char_limit e truncated_sections.
        Flag desligada: ran=False, degraded=False (comportamento anterior).
        Sem chave, erro do modelo ou veredito inválido: ran=False,
        degraded=True e reason preenchido — quem chama declara a
        degradação no resultado em vez de aprovar em silêncio.
        """
        if not REVIEW_ENABLED:
            return _disabled_result()
        if not GROQ_API_KEY:
            log.warning("Revisão crítica sem GROQ_API_KEY — degradação declarada")
            return _degraded_result(
                "revisão crítica não rodou: GROQ_API_KEY não configurada")
        prompt, truncated = _build_prompt(sdd, messages)
        try:
            from groq_client import generate_response

            raw = generate_response(
                [{"role": "user", "content": prompt}],
                model=REVIEW_MODEL,
            )
            result = _apply_grounding_gate(_parse_verdict(raw), sdd)
        except Exception as e:
            log.warning(f"Revisão crítica falhou ({e}) — degradação declarada")
            result = _degraded_result(
                f"revisão crítica não rodou: {type(e).__name__}: {e}")
        result["truncated_sections"] = truncated
        if result["ran"]:
            log.info(
                f"Revisão crítica: {result['verdict']} "
                f"({len(result['issues'])} issue(s), modelo {REVIEW_MODEL})"
            )
        return result

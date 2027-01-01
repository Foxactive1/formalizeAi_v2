# validator.py — presença de headers + estrutura mínima por seção.
#
# O contrato de formato (config.SECTION_REQUIREMENTS, gerado para o prompt)
# promete conteúdo mínimo por seção; este validador cobra esse mínimo de
# forma determinística: tabela de RF com critério de aceitação, diagramas
# Mermaid do tipo certo na seção certa, ADR com os três campos etc.
# "valid" só é True sem header faltando E sem falta estrutural — documento
# raso com os 15 headers não aprova mais.
import re
import unicodedata

from config import REQUIRED_SECTIONS


def _norm(text: str) -> str:
    """Minúsculas sem acento, para casar 'Critério'/'criterio'/'CRITÉRIO'."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def split_sections(sdd: str) -> dict:
    """header exato -> corpo da seção (sem o header), na ordem do contrato."""
    sections = {}
    current = None
    by_norm = {_norm(h): h for h in REQUIRED_SECTIONS}
    for line in (sdd or "").splitlines():
        header = by_norm.get(_norm(line.strip()))
        if header is not None:
            current = header
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return {h: "\n".join(lines).strip() for h, lines in sections.items()}


def _table_rows(body: str) -> list:
    """Linhas de dados de tabelas Markdown (sem header nem separador)."""
    rows = []
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    for i, line in enumerate(lines):
        if re.fullmatch(r"\|[\s:|-]+\|", line):
            continue  # separador |---|---|
        if i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1]):
            continue  # header da tabela
        rows.append(line)
    return rows


def _table_header(body: str) -> str:
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    for i, line in enumerate(lines[:-1]):
        if re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1]):
            return _norm(line)
    return ""


def _mermaid_blocks(body: str) -> list:
    return re.findall(r"```mermaid\s*\n(.*?)```", body, re.DOTALL | re.IGNORECASE)


def _has_mermaid(body: str, *kinds: str) -> bool:
    return any(
        any(kind.lower() in block.lower() for kind in kinds)
        for block in _mermaid_blocks(body)
    )


def _check(body: str, header: str) -> list:
    """Faltas estruturais de uma seção, em linguagem legível."""
    issues = []
    text = _norm(body)

    def need(cond, msg):
        if not cond:
            issues.append(msg)

    need(len(body) >= 40, "conteúdo mínimo da seção (texto praticamente vazio)")

    if header == "## 2. Objetivos de Negócio":
        need(any(k in text for k in ("kpi", "metrica", "meta", "%")),
             "métrica/KPI mensurável de sucesso")
    elif header == "## 3. Stakeholders":
        need("rbac" in text or "perfis de acesso" in text,
             "perfis de acesso (RBAC)")
    elif header == "## 4. Requisitos Funcionais":
        need("criterio de aceitacao" in _table_header(body),
             "tabela de RF com coluna Critério de Aceitação")
        need("prioridade" in _table_header(body),
             "tabela de RF com coluna Prioridade")
        need(len(_table_rows(body)) >= 5,
             f"tabela de RF com pelo menos 5 linhas (tem {len(_table_rows(body))})")
    elif header == "## 5. Requisitos Não Funcionais":
        need("metrica" in _table_header(body),
             "tabela de RNF com coluna Métrica Alvo")
        need(len(_table_rows(body)) >= 5,
             f"tabela de RNF com pelo menos 5 linhas (tem {len(_table_rows(body))})")
        for cat in ("performance", "seguranca", "disponibilidade",
                    "escalabilidade", "usabilidade"):
            need(cat in text, f"categoria de RNF: {cat}")
        need(any(ch.isdigit() for ch in body),
             "métrica alvo numérica nos RNF")
    elif header == "## 6. Arquitetura":
        need(_has_mermaid(body, "flowchart", "C4Context"),
             "diagrama Mermaid de arquitetura (flowchart/C4Context)")
    elif header == "## 7. Modelo de Dados":
        need(_has_mermaid(body, "erDiagram"),
             "diagrama Mermaid erDiagram")
        header_row = _table_header(body)
        need(all(k in header_row for k in ("campo", "tipo", "restric")),
             "dicionário de dados em tabela (Campo, Tipo, Restrições)")
        need(len(_table_rows(body)) >= 3,
             "dicionário de dados com pelo menos 3 linhas")
    elif header == "## 8. APIs":
        need(re.search(r"/v\d", body) is not None,
             "base URL versionada (ex: /v1)")
        need("authorization" in text, "header Authorization nos endpoints")
        json_blocks = re.findall(r"```json\s*\n(.*?)```", body, re.DOTALL | re.IGNORECASE)
        need(len(json_blocks) >= 2,
             "exemplos JSON de request e response")
        need("erro" in text and re.search(r"\b4\d\d\b", body) is not None,
             "exemplo de response de erro (status 4xx)")
        need(_has_mermaid(body, "sequenceDiagram"),
             "diagrama Mermaid sequenceDiagram do fluxo principal")
    elif header == "## 9. Segurança":
        need("jwt" in text or "oauth" in text, "estratégia de autenticação (JWT/OAuth2)")
        need("bcrypt" in text or "aes" in text, "criptografia (bcrypt/AES)")
        need(any(k in text for k in ("csp", "hsts", "x-frame-options")),
             "headers de segurança (CSP/HSTS/X-Frame-Options)")
    elif header == "## 10. Observabilidade":
        need("log" in text, "estratégia de logs")
        need("metrica" in text, "métricas a monitorar")
        need("tracing" in text or "rastreamento" in text, "estratégia de tracing")
    elif header == "## 11. Deploy":
        need(_has_mermaid(body, "flowchart"),
             "diagrama Mermaid de infraestrutura (flowchart)")
        need("ci/cd" in text or "pipeline" in text, "pipeline CI/CD")
        need("staging" in text and ("producao" in text),
             "ambientes (staging e produção)")
    elif header == "## 12. ADRs":
        need(len(re.findall(r"ADR-\d+", body)) >= 2,
             "pelo menos 2 ADRs (ADR-001, ADR-002, ...)")
        for campo in ("contexto", "decisao", "consequencias"):
            need(text.count(campo) >= 2,
                 f"campo '{campo}' em cada ADR (mínimo 2 ocorrências)")
    elif header == "## 13. Testes":
        need("unitari" in text, "testes unitários na pirâmide")
        need("integracao" in text, "testes de integração na pirâmide")
        need("e2e" in text or "ponta a ponta" in text, "testes E2E na pirâmide")
    elif header == "## 14. Riscos":
        header_row = _table_header(body)
        need(all(k in header_row for k in ("probabilidade", "impacto", "contingencia")),
             "tabela de riscos (Probabilidade, Impacto, Plano de Contingência)")
        need(len(_table_rows(body)) >= 3,
             "tabela de riscos com pelo menos 3 linhas")
    elif header == "## 15. Roadmap":
        need("mvp" in text or "v1.0" in text or "1.0" in text,
             "MVP/versão 1.0 no roadmap")
        need(any(k in text for k in ("1.1", "2.0", "futur")),
             "versões futuras no roadmap")
    return issues


class Validator:
    @staticmethod
    def validate(sdd: str) -> dict:
        """valid = 15 headers presentes E estrutura mínima por seção.

        Retorna também o detalhe legível: structural[header] = {ok, issues}
        e issues = lista plana "header: falta" para prompt/log.
        """
        if not sdd:
            structural = {
                h: {"ok": False, "issues": ["seção ausente"]} for h in REQUIRED_SECTIONS
            }
            return {
                "valid": False,
                "missing": list(REQUIRED_SECTIONS),
                "structural": structural,
                "structural_ok": False,
                "issues": [f"{h}: seção ausente" for h in REQUIRED_SECTIONS],
            }
        sdd_lower = sdd.lower()
        missing = [
            sec for sec in REQUIRED_SECTIONS
            if sec not in sdd and sec.lower() not in sdd_lower
        ]
        bodies = split_sections(sdd)
        structural = {}
        issues = []
        for header in REQUIRED_SECTIONS:
            if header in missing or header not in bodies:
                sec_issues = ["seção ausente"]
            else:
                sec_issues = _check(bodies[header], header)
            structural[header] = {"ok": not sec_issues, "issues": sec_issues}
            issues.extend(f"{header}: {issue}" for issue in sec_issues)
        structural_ok = not issues
        return {
            "valid": not missing and structural_ok,
            "missing": missing,
            "structural": structural,
            "structural_ok": structural_ok,
            "issues": issues,
        }

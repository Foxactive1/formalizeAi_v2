# validator.py — presença de headers + estrutura mínima por seção.
#
# O contrato de formato (config.SECTION_REQUIREMENTS, gerado para o prompt)
# promete conteúdo mínimo por seção; este validador cobra esse mínimo de
# forma determinística: tabela de RF com critério de aceitação, diagramas
# Mermaid do tipo certo na seção certa, ADR com os três campos etc.
# "valid" só é True sem header faltando, sem falta estrutural, sem
# divergência de consistência cruzada entre seções E com grounding:
# cada RF declara a Origem (citação da entrevista ou marcador de
# sugestão) — documento raso, incoerente (RF sem teste, entidade sem
# API) ou com requisito inventado sem origem não aprova mais.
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
        need("origem" in _table_header(body),
             "tabela de RF com coluna Origem (citação da entrevista ou "
             "*(Sugestão do Arquiteto)*)")
        need(len(_table_rows(body)) >= 5,
             f"tabela de RF com pelo menos 5 linhas (tem {len(_table_rows(body))})")
        for rf in rf_grounding(body)["missing"]:
            issues.append(
                f"{rf} sem origem declarada (cite a fala do usuário ou "
                "marque *(Sugestão do Arquiteto)*)")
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


# ---------------------------------------------------------------------------
# Consistência cruzada determinística entre seções (sem NLP pesado):
# identificadores citados numa seção precisam aparecer onde o contrato manda.
# Só cobra o que existe: documento sem RF/entidade/endpoint não ganha falta
# cruzada (a falta estrutural já cobre a ausência).
# ---------------------------------------------------------------------------

_RF_RE = re.compile(r"\bRF[- ]?(\d{1,3})\b", re.IGNORECASE)
_ENDPOINT_RE = re.compile(r"/v\d+(?:/[\w\-{}]+)+")

# Léxico fechado de tecnologias para conferir Stack/Arquitetura/Deploy/ADR.
_TECHS = [
    "python", "flask", "fastapi", "django", "react", "angular", "vue",
    "node", "typescript", "javascript", "postgresql", "mysql", "mariadb",
    "sqlite", "mongodb", "redis", "docker", "kubernetes", "rabbitmq",
    "kafka", "nginx", "aws", "azure", "gcp", "firebase", "supabase",
    "graphql", "celery",
]


def _rf_ids(body: str) -> list:
    """IDs de RF normalizados (RF01, RF02, ...) na ordem em que aparecem."""
    ids = []
    for num in _RF_RE.findall(body or ""):
        rf = f"RF{int(num):02d}"
        if rf not in ids:
            ids.append(rf)
    return ids


# Origem vazia/placeholder não é rastreabilidade.
_ORIGEM_VAZIA = {"", "-", "—", "–", "n/a", "na", "nao informado",
                 "nao informada", "sem origem", "tbd", "..."}


def _cells(row: str) -> list:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def rf_grounding(body: str) -> dict:
    """Rastreabilidade RF -> origem na seção de Requisitos Funcionais.

    Cada RF da tabela declara a Origem: citação curta da fala do usuário
    na entrevista ou o marcador *(Sugestão do Arquiteto)*. Retorna
    {total, from_user, suggested, missing, origins}: sugestão marcada é
    aceita e contada à parte; RF sem coluna Origem, com origem vazia ou
    fora de tabela cai em missing, nomeado pelo ID.
    """
    header_cells = [_norm(c) for c in _cells(_table_header(body or ""))]
    origem_idx = next(
        (i for i, c in enumerate(header_cells) if "origem" in c), None)
    origins = {}
    missing = []
    from_user = suggested = 0
    for row in _table_rows(body or ""):
        cells = _cells(row)
        match = _RF_RE.search(cells[0]) if cells else None
        if not match:
            continue
        rf = f"RF{int(match.group(1)):02d}"
        origem = cells[origem_idx].strip() \
            if origem_idx is not None and origem_idx < len(cells) else ""
        origins[rf] = origem
        if _norm(origem).strip(" .") in _ORIGEM_VAZIA:
            missing.append(rf)
        elif "sugestao do arquiteto" in _norm(origem):
            suggested += 1
        else:
            from_user += 1
    if not origins:
        # RF fora de tabela (lista) não tem onde declarar origem.
        missing = _rf_ids(body or "")
        origins = {rf: "" for rf in missing}
    return {
        "total": len(origins),
        "from_user": from_user,
        "suggested": suggested,
        "missing": missing,
        "origins": origins,
    }


def _stem(word: str) -> str:
    """Radical simples p/ casar clinicas/clinica, agendamentos/agendamento."""
    w = _norm(word).strip("`_ ")
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _entities(body: str) -> list:
    """Entidades do erDiagram + tabelas do dicionário de dados."""
    entities = []
    for block in _mermaid_blocks(body or ""):
        for name in re.findall(r"(?m)^\s*([A-Za-z_][\w]*)\s*(?:\|\||\}o|\|\{)", block):
            if _stem(name) not in [_stem(e) for e in entities]:
                entities.append(name)
    if "tabela" in _table_header(body or ""):
        for row in _table_rows(body or ""):
            cells = [c.strip() for c in row.strip("|").split("|")]
            if cells and cells[0] and _stem(cells[0]) not in [_stem(e) for e in entities]:
                entities.append(cells[0])
    return entities


def _techs(body: str) -> list:
    text = _norm(body or "")
    return [t for t in _TECHS if re.search(rf"\b{re.escape(t)}\b", text)]


def cross_section_issues(sdd: str) -> dict:
    """header -> divergências de consistência atribuídas àquela seção.

    A falta cai na seção onde a citação deveria estar: RF sem teste derruba
    Testes, entidade sem API derruba APIs, tecnologia da Arquitetura ausente
    no Deploy derruba Deploy, ADR com tecnologia fora da stack derruba ADRs.
    """
    bodies = split_sections(sdd or "")
    issues = {h: [] for h in REQUIRED_SECTIONS}

    def body(header):
        return bodies.get(header, "")

    # RFs citados em Testes (cada um) e no Roadmap (cobertura declarada).
    rf_ids = _rf_ids(body("## 4. Requisitos Funcionais"))
    testes_ids = _rf_ids(body("## 13. Testes"))
    for rf in rf_ids:
        if rf not in testes_ids:
            issues["## 13. Testes"].append(
                f"{rf} sem cobertura citada em Testes (cite o ID no caso de teste)")
    if rf_ids:
        roadmap_ids = _rf_ids(body("## 15. Roadmap"))
        faltando = [rf for rf in rf_ids if rf not in roadmap_ids]
        if faltando:
            issues["## 15. Roadmap"].append(
                "RFs não citados no Roadmap: " + ", ".join(faltando))

    # Entidades do Modelo de Dados aparecem nas APIs.
    apis_norm = _norm(body("## 8. APIs"))
    for entity in _entities(body("## 7. Modelo de Dados")):
        if _stem(entity) not in apis_norm:
            issues["## 8. APIs"].append(
                f"entidade '{entity}' do Modelo de Dados não aparece nas APIs")

    # Endpoints citados em Testes (cada um) e protegidos em Segurança.
    endpoints = []
    for ep in _ENDPOINT_RE.findall(body("## 8. APIs")):
        if ep not in endpoints:
            endpoints.append(ep)
    testes = body("## 13. Testes")
    for ep in endpoints:
        if ep not in testes:
            issues["## 13. Testes"].append(
                f"endpoint {ep} sem teste citado em Testes")
    if endpoints:
        seguranca = body("## 9. Segurança")
        if not any(ep in seguranca for ep in endpoints) \
                and "endpoint" not in _norm(seguranca):
            issues["## 9. Segurança"].append(
                "endpoints das APIs não citados em Segurança "
                "(quais exigem autenticação/autorização)")

    # Tecnologias da Arquitetura aparecem no Deploy; ADRs coerentes com a stack.
    arq_techs = _techs(body("## 6. Arquitetura"))
    deploy_techs = _techs(body("## 11. Deploy"))
    faltando = [t for t in arq_techs if t not in deploy_techs]
    if faltando:
        issues["## 11. Deploy"].append(
            "tecnologias da Arquitetura ausentes no Deploy: "
            + ", ".join(faltando))
    stack = set(arq_techs) | set(deploy_techs)
    fora = [t for t in _techs(body("## 12. ADRs")) if t not in stack]
    if fora:
        issues["## 12. ADRs"].append(
            "ADR cita tecnologia fora da stack (Arquitetura/Deploy): "
            + ", ".join(fora))
    return issues


class Validator:
    @staticmethod
    def validate(sdd: str) -> dict:
        """valid = headers + estrutura + consistência cruzada + grounding.

        Retorna também o detalhe legível: structural[header] = {ok, issues},
        consistency[header] = [divergências], grounding = {total, from_user,
        suggested, missing, origins} (RFs do usuário vs sugeridos) e
        issues = lista plana "header: falta" para prompt/log.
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
                "consistency": {h: [] for h in REQUIRED_SECTIONS},
                "consistency_ok": True,
                "consistency_issues": [],
                "grounding": {"total": 0, "from_user": 0, "suggested": 0,
                              "missing": [], "origins": {}},
                "grounding_ok": False,
                "grounding_issues": [],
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
        grounding = rf_grounding(bodies.get("## 4. Requisitos Funcionais", ""))
        grounding_issues = [
            f"## 4. Requisitos Funcionais: {rf} sem origem declarada "
            "(cite a fala do usuário ou marque *(Sugestão do Arquiteto)*)"
            for rf in grounding["missing"]
        ]
        consistency = cross_section_issues(sdd)
        consistency_issues = [
            f"{header}: {issue}"
            for header in REQUIRED_SECTIONS
            for issue in consistency[header]
        ]
        return {
            "valid": not missing and structural_ok and not consistency_issues
                     and not grounding_issues,
            "missing": missing,
            "structural": structural,
            "structural_ok": structural_ok,
            "consistency": consistency,
            "consistency_ok": not consistency_issues,
            "consistency_issues": consistency_issues,
            "grounding": grounding,
            "grounding_ok": not grounding_issues,
            "grounding_issues": grounding_issues,
            "issues": issues + consistency_issues,
        }

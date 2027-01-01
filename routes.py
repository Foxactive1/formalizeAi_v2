import io
import re
import bleach
import logging
from functools import wraps
from prompt_engine import PromptEngine
from groq_client import generate_with_fallback  # opcional, pois o Orchestrator já usaort wraps
from datetime import datetime
from hashlib import sha256
from flask import Blueprint, jsonify, request, render_template, render_template_string, send_file
from config import AVAILABLE_MODELS, DEFAULT_MODEL, X_API_KEY, QUALITY_THRESHOLD, MAX_MESSAGE_LENGTH, SYSTEM_PROMPT, PROJECTS_DIR, GROQ_API_KEY, CACHE_TTL
from supabase_client import load_project, save_project, save_sdd, get_supabase
from groq_client import generate_response
from orchestrator import Orchestrator
from interview import (GUIDED_TOPICS, format_answer, format_skip,
                       guided_progress, topic_by_id)
from scorer import Scorer
from cache import CACHE, _redis_client
from rate_limit import rate_limit

log = logging.getLogger("formalizeai")
api_bp = Blueprint("api", __name__)   # sem url_prefix
# ---------------------------------------------------------------------------
# Template HTML para geração de PDF (suporte a Mermaid via Playwright)
# ---------------------------------------------------------------------------
PDF_HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{{ title }}</title>
    <style>
        body {
            font-family: 'Segoe UI', Helvetica, Arial, sans-serif;
            max-width: 1200px;
            margin: 2em auto;
            padding: 1.5em;
            line-height: 1.6;
            color: #1e1e1e;
        }
        h1, h2, h3, h4 {
            color: #0b5e42;
            border-bottom: 1px solid #eaecef;
            padding-bottom: 0.3em;
        }
        code {
            background: #f4f4f4;
            padding: 0.2em 0.4em;
            border-radius: 3px;
            font-family: 'Consolas', 'Monaco', monospace;
        }
        pre {
            background: #f6f8fa;
            padding: 1em;
            overflow-x: auto;
            border-radius: 6px;
        }
        table {
            border-collapse: collapse;
            width: 100%;
            margin: 1em 0;
        }
        th, td {
            border: 1px solid #ddd;
            padding: 8px 12px;
            text-align: left;
        }
        th {
            background: #f1f1f1;
        }
        .mermaid {
            text-align: center;
            margin: 1.5em 0;
        }
        @media print {
            body { margin: 0; }
            h1, h2, h3, h4 { page-break-after: avoid; }
            pre, .mermaid { page-break-inside: avoid; }
        }
    </style>
    <!-- Mermaid.js via ESM -->
    <script type="module">
        import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
        mermaid.initialize({
            startOnLoad: true,
            theme: 'default',
            securityLevel: 'strict',
            fontFamily: 'Segoe UI'
        });
        // Expõe função global para ser chamada pelo Playwright após carregamento
        window.renderMermaid = async function() {
            await mermaid.run({ querySelector: '.mermaid' });
        };
    </script>
</head>
<body>
    {{ content|safe }}
    <script>
        // Fallback: aguarda módulo ESM carregar e chama renderização
        (function() {
            if (typeof window.renderMermaid === 'undefined') {
                console.warn("Mermaid module not loaded yet, waiting...");
                setTimeout(() => {
                    if (window.renderMermaid) window.renderMermaid();
                }, 200);
            } else {
                window.renderMermaid();
            }
        })();
    </script>
</body>
</html>
"""

def require_api_key(f):
    """Fail closed: protected routes are never public when the key is unset."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not X_API_KEY:
            log.error("X_API_KEY ausente; rota protegida indisponível.")
            return jsonify({"error": "Autenticação não configurada no servidor."}), 503
        import hmac
        supplied = request.headers.get("X-Api-Key", "")
        if not supplied or not hmac.compare_digest(supplied, X_API_KEY):
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


_PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


def _validate_project_name(project_name):
    if not isinstance(project_name, str) or not _PROJECT_NAME_RE.fullmatch(project_name):
        raise ValueError("Nome de projeto inválido. Use até 80 caracteres alfanuméricos, ponto, hífen ou sublinhado.")
    if ".." in project_name:
        raise ValueError("Nome de projeto inválido.")
    return project_name


def validate_project_route(f):
    @wraps(f)
    def decorated(project_name, *args, **kwargs):
        try:
            _validate_project_name(project_name)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return f(project_name, *args, **kwargs)
    return decorated


def _sanitize_sdd_html(html):
    allowed_tags = {
        "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
        "strong", "em", "del", "blockquote", "ul", "ol", "li",
        "pre", "code", "table", "thead", "tbody", "tr", "th", "td",
        "a", "span", "div",
    }
    allowed_attrs = {"a": ["href", "title"], "code": ["class"],
                     "pre": ["class"], "div": ["class"], "span": ["class"]}
    return bleach.clean(html, tags=allowed_tags, attributes=allowed_attrs,
                        protocols={"http", "https", "mailto"}, strip=True)

def _validate_message(message: str) -> str:
    if not message or not isinstance(message, str):
        raise ValueError("Mensagem inválida ou vazia")
    msg = message.strip()
    if len(msg) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"Mensagem excede {MAX_MESSAGE_LENGTH} caracteres")
    return msg

# ------------------------- Veredito completo -------------------------
def _public_generation(generation):
    """generation sem o conteúdo bruto (já vai em sdd_content)."""
    if not isinstance(generation, dict):
        return generation
    return {k: v for k, v in generation.items() if k != "content"}

def _verdict_fields(result: dict) -> dict:
    """Campos do veredito que a interface exibe — nada descartado.

    Repassa review (revisão crítica), generation (modelo/fallback/
    truncamento), warning, validação completa (estrutural, consistência,
    grounding com issues) e breakdown com nota 0–10 por seção.
    """
    sdd = result.get("sdd") or ""
    return {
        "score": result.get("score"),
        "max_score": result.get("max_score", Scorer.MAX_SCORE),
        "heuristic_score": result.get("heuristic_score", result.get("score")),
        "heuristic_max_score": Scorer.MAX_SCORE,
        "llm_score": result.get("llm_score"),
        "llm_sections": result.get("llm_sections"),
        "threshold": QUALITY_THRESHOLD,
        "status": result.get("status"),
        "cycles": result.get("cycles"),
        "validation": result.get("validation"),
        "breakdown": result.get("breakdown") or Scorer.breakdown(sdd),
        "review": result.get("review"),
        "generation": _public_generation(result.get("generation")),
        "warning": result.get("warning"),
        "error": result.get("message"),
    }

def _generate_sdd_for_project(project_data: dict) -> dict:
    """Único caminho de geração de SDD de um projeto.

    Botão "Gerar SDD agora" e finalização pela entrevista passam pelo
    mesmo Orchestrator: mesmos ciclos de correção, revisão crítica,
    detecção de truncamento, fallback declarado e teto de score.
    """
    regen_messages = project_data["messages"] + [{
        "role": "user",
        "content": PromptEngine.force_generation(),
    }]
    return Orchestrator(project_data["model"]).run(regen_messages)

def _persist_generation(project_name, project_data, result):
    """Salva o SDD gerado; só marca finalizado quando aprovado.

    needs_review salva o documento para leitura, mas o projeto volta
    para em_andamento: documento reprovado não é projeto finalizado.
    """
    if not result.get("sdd"):
        return None
    approved = result.get("status") == "approved"
    sdd_path = save_sdd(project_name, result["sdd"], project_data,
                        finalize=approved)
    project_data["status"] = "finalizado" if approved else "em_andamento"
    return sdd_path

def _user_message_count(project_data):
    return sum(1 for m in project_data.get("messages", [])
               if m.get("role") == "user")

def _load_saved_sdd(project_name, project_data):
    """SDD salvo do projeto (Supabase ou arquivo local), ou None."""
    if project_data.get("id"):
        sb = get_supabase()
        if sb:
            try:
                result = (
                    sb.table("sdds").select("content")
                    .eq("project_id", project_data["id"])
                    .order("version", desc=True).limit(1).execute()
                )
                if result.data:
                    return result.data[0]["content"]
            except Exception as e:
                log.warning(f"Erro ao buscar SDD do Supabase: {e}")
    md_file = PROJECTS_DIR / f"{project_name}_SDD.md"
    if md_file.exists():
        try:
            return md_file.read_text(encoding="utf-8")
        except Exception as e:
            log.error(f"Erro ao ler arquivo local {md_file}: {e}")
    return None

# ------------------------- Models -------------------------
@api_bp.route("/models", methods=["GET"])
def list_models():
    return jsonify({"models": AVAILABLE_MODELS, "default": DEFAULT_MODEL})

# ------------------------- Projects CRUD -------------------------
@api_bp.route("/projects", methods=["GET"])
@require_api_key
@rate_limit
def list_projects():
    sb = get_supabase()
    if sb:
        try:
            result = sb.table("v_projects_summary").select("*").order("updated_at", desc=True).execute()
            return jsonify({"projects": result.data or [], "source": "supabase"})
        except Exception as e:
            log.warning(f"list_projects Supabase falhou: {e}")

    from config import PROJECTS_DIR
    import json
    projects = []
    for f in PROJECTS_DIR.glob("*.json"):
        name = f.stem
        try:
            with open(f, "r", encoding="utf-8") as fp:
                d = json.load(fp)
                status = d.get("status", "desconhecido")
                updated = d.get("updated_at") or d.get("created") or ""
        except Exception:
            status, updated = "erro", ""
        projects.append({"name": name, "status": status, "updated_at": updated})
    return jsonify({"projects": projects, "source": "local"})

@api_bp.route("/projects", methods=["POST"])
@require_api_key
@rate_limit
def create_project():
    data = request.json or {}
    project_name = (data.get("name") or f"projeto-{datetime.now().strftime('%Y%m%d-%H%M')}").strip()
    try:
        _validate_project_name(project_name)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    model = data.get("model", DEFAULT_MODEL)
    if model not in AVAILABLE_MODELS:
        return jsonify({"error": f"Modelo inválido. Escolha: {AVAILABLE_MODELS}"}), 400
    project_data = load_project(project_name)
    existed = bool(project_data["messages"])
    if not existed:
        project_data["messages"].append({"role": "system", "content": SYSTEM_PROMPT})
        project_data["model"] = model
        save_project(project_name, project_data)
    return jsonify({
        "project": project_name,
        "model": project_data.get("model", model),
        "status": project_data.get("status", "em_andamento"),
        # Nome repetido abre o existente: a interface avisa em vez de
        # fingir que criou um projeto novo vazio.
        "existed": existed,
        "user_messages": _user_message_count(project_data),
        # Roteiro guiado: progresso derivado do histórico, a tela
        # renderiza pergunta/exemplo/progresso sem duplicar a lista.
        "interview": guided_progress(project_data.get("messages", [])),
        "source": project_data.get("_source", "unknown"),
    })

@api_bp.route("/projects/<project_name>", methods=["GET"])
@require_api_key
@rate_limit
@validate_project_route
def get_project(project_name):
    data = load_project(project_name)
    exists = data.get("_source") != "new" or bool(data.get("messages"))
    payload = {k: v for k, v in data.items() if not k.startswith("_")}
    payload.update({
        "project": project_name,
        "exists": exists,
        "user_messages": _user_message_count(data),
        "interview": guided_progress(data.get("messages", [])),
        # Histórico visível: a mensagem de sistema é interna.
        "messages": [m for m in data.get("messages", [])
                     if m.get("role") in ("user", "assistant")],
        # Abrir projeto carrega o último SDD salvo, não tela vazia.
        "sdd_content": _load_saved_sdd(project_name, data) if exists else None,
    })
    return jsonify(payload)

@api_bp.route("/projects/<project_name>", methods=["PATCH"])
@require_api_key
@rate_limit
@validate_project_route
def update_project(project_name):
    body = request.json or {}
    project_data = load_project(project_name)
    if "model" in body:
        if body["model"] not in AVAILABLE_MODELS:
            return jsonify({"error": f"Modelo inválido. Escolha: {AVAILABLE_MODELS}"}), 400
        project_data["model"] = body["model"]
    if "status" in body:
        project_data["status"] = body["status"]
    save_project(project_name, project_data)
    return jsonify({"project": project_name, "model": project_data["model"], "status": project_data["status"]})

@api_bp.route("/projects/<project_name>", methods=["DELETE"])
@require_api_key
@rate_limit
@validate_project_route
def delete_project(project_name):
    sb = get_supabase()
    if sb:
        try:
            sb.table("projects").delete().eq("name", project_name).execute()
        except Exception as e:
            log.warning(f"delete Supabase falhou: {e}")
    from config import PROJECTS_DIR
    for suffix in [".json", "_SDD.md"]:
        f = PROJECTS_DIR / f"{project_name}{suffix}"
        if f.exists():
            try:
                f.unlink()
            except Exception as e:
                log.warning(f"Falha ao remover {f}: {e}")
    return jsonify({"status": "deleted", "project": project_name})

# ------------------------- Chat (with Orchestrator) -------------------------
@api_bp.route("/projects/<project_name>/chat", methods=["POST"])
@require_api_key
@rate_limit
@validate_project_route
def chat(project_name):
    try:
        body = request.json or {}
        user_message = _validate_message(body.get("message", ""))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    project_data = load_project(project_name)
    messages = project_data["messages"]
    model = project_data["model"]
    messages.append({"role": "user", "content": user_message})

    try:
        assistant_response = generate_response(messages, model)
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 503

    # A tag é sinal interno do modelo, nunca texto para o usuário.
    # Quando ela aparece, a geração roda pelo mesmo Orchestrator do
    # botão "Gerar SDD agora" — o rascunho do chat é descartado e o
    # documento final é o do pipeline completo, exibido no painel.
    wants_final = "[FINALIZANDO SDD]" in assistant_response
    sdd_content = None
    sdd_path = None
    orch_result = None
    is_final = False

    if wants_final:
        try:
            orch_result = _generate_sdd_for_project(project_data)
        except RuntimeError as e:
            log.error(f"chat finalização falhou para '{project_name}': {e}")
            orch_result = {"status": "error", "message": str(e),
                           "sdd": None, "cycles": 0}
        sdd_content = orch_result.get("sdd") or None
        sdd_path = _persist_generation(project_name, project_data,
                                       orch_result)
        if orch_result.get("status") == "approved":
            is_final = True
            assistant_response = (
                "SDD gerado e aprovado pelo pipeline completo "
                f"(score {orch_result.get('score')}/"
                f"{orch_result.get('max_score')}). "
                "Veja o veredito e o documento abaixo.")
        elif orch_result.get("status") == "needs_review":
            assistant_response = (
                "Gerei o SDD pelo pipeline completo, mas ele ainda "
                "precisa de revisão. Veja o que falta no veredito "
                "abaixo e continue a entrevista com essas informações.")
        else:
            assistant_response = (
                "Tentei gerar o SDD pelo pipeline completo, mas a "
                "geração falhou. Veja o aviso abaixo e tente de novo.")

    messages.append({"role": "assistant", "content": assistant_response})
    save_project(project_name, project_data)

    response_payload = {
        "project": project_name,
        "response": assistant_response,
        # is_final só é verdade com SDD aprovado; needs_review e erro
        # geraram tentativa (sdd_generated), não finalização.
        "is_final": is_final,
        "sdd_generated": orch_result is not None,
        "sdd_path": sdd_path,
        "sdd_content": sdd_content,
        "interview": guided_progress(messages),
    }
    if orch_result:
        response_payload["orchestrator"] = _verdict_fields(orch_result)
    return jsonify(response_payload)

# ------------------------- Entrevista guiada -------------------------
@api_bp.route("/projects/<project_name>/interview/answer", methods=["POST"])
@require_api_key
@rate_limit
@validate_project_route
def interview_answer(project_name):
    """Registra resposta (ou pulo) de um tema do roteiro guiado.

    Sem chamada ao modelo: a resposta vira fala do usuário no
    histórico, marcada com o tema, e é essa fala que a coluna
    Origem dos RFs cita. Pular declara que o tema vira sugestão
    do arquiteto. Devolve o progresso para a tela avançar.
    """
    body = request.json or {}
    topic = topic_by_id(body.get("topic", ""))
    if topic is None:
        return jsonify({
            "error": "Tema inválido. Temas do roteiro: "
                     + ", ".join(t["id"] for t in GUIDED_TOPICS),
        }), 400

    project_data = load_project(project_name)
    if not project_data["messages"]:
        project_data["messages"].append(
            {"role": "system", "content": SYSTEM_PROMPT})
    progress = guided_progress(project_data["messages"])
    current = next(t for t in progress["topics"]
                   if t["id"] == topic["id"])

    if body.get("skipped"):
        if current["status"] == "answered":
            return jsonify({
                "error": f"O tema \"{topic['title']}\" já foi "
                         "respondido; não dá para pular depois.",
                "interview": progress,
            }), 400
        message = format_skip(topic)
        status = "skipped"
    else:
        try:
            answer = _validate_message(body.get("answer", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        message = format_answer(topic, answer)
        status = "answered"

    project_data["messages"].append({"role": "user", "content": message})
    save_project(project_name, project_data)
    return jsonify({
        "project": project_name,
        "topic": topic["id"],
        "status": status,
        # A fala registrada, para a tela mostrar no histórico.
        "message": message,
        "user_messages": _user_message_count(project_data),
        "interview": guided_progress(project_data["messages"]),
    })

# ------------------------- Direct Generation -------------------------
@api_bp.route("/generate", methods=["POST"])
@require_api_key
@rate_limit
def generate_sdd():
    body = request.json or {}
    prompt = body.get("prompt", "").strip()
    if not prompt:
        return jsonify({"error": "Campo 'prompt' obrigatório"}), 400
    model = body.get("model", DEFAULT_MODEL)
    if model not in AVAILABLE_MODELS:
        return jsonify({"error": f"Modelo inválido. Escolha: {AVAILABLE_MODELS}"}), 400

    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
    orch = Orchestrator(model)
    result = orch.run(messages)
    project_id = sha256(prompt.encode()).hexdigest()[:16]
    if result.get("status") == "error":
        return jsonify({
            "project_id": project_id,
            "error": result.get("message", "falha na geração"),
            **_verdict_fields(result),
        }), 503
    return jsonify({
        "project_id": project_id,
        "sdd": result.get("sdd"),
        **_verdict_fields(result),
    })

# ------------------------- Regenerate -------------------------
@api_bp.route("/projects/<project_name>/regenerate-sdd", methods=["POST"])
@require_api_key
@rate_limit
@validate_project_route
def regenerate_sdd(project_name):
    project_data = load_project(project_name)
    if not project_data["messages"]:
        return jsonify({"error": "Projeto sem histórico"}), 400
    body = request.json or {}
    if (_user_message_count(project_data) == 0
            and not body.get("confirm_suggestions")):
        # Gerar sem entrevista inventa requisito sem origem: só com
        # confirmação explícita de que será sugestão do arquiteto.
        return jsonify({
            "error": "Entrevista ainda não começou: responda ao arquiteto "
                     "antes de gerar, ou confirme gerar só com sugestões.",
            "code": "sem_entrevista",
        }), 400
    progress = guided_progress(project_data["messages"])
    if (progress["pending"]
            and not body.get("confirm_incomplete")
            and not body.get("confirm_suggestions")):
        # Gerar cedo continua possível, mas com confirmação honesta
        # do que o roteiro ainda não cobriu — tema sem resposta vira
        # sugestão do arquiteto, nunca fala inventada do usuário.
        return jsonify({
            "error": "Entrevista guiada incompleta: faltam "
                     + ", ".join(progress["missing"])
                     + ". Responda esses temas ou confirme gerar "
                       "assim mesmo (o que falta vira sugestão do "
                       "arquiteto).",
            "code": "entrevista_incompleta",
            "interview": progress,
        }), 400

    try:
        result = _generate_sdd_for_project(project_data)
    except RuntimeError as e:
        log.error(f"regenerate_sdd falhou para '{project_name}': {e}")
        return jsonify({"error": str(e)}), 503

    if result.get("status") == "error":
        return jsonify({
            "project": project_name,
            "error": result.get("message", "falha na geração"),
            **_verdict_fields(result),
        }), 503

    sdd_path = _persist_generation(project_name, project_data, result)
    if result.get("sdd"):
        save_project(project_name, project_data)

    return jsonify({
        "project": project_name,
        "sdd_content": result["sdd"],
        "sdd_path": sdd_path,
        "interview": progress,
        **_verdict_fields(result),
    })

# ------------------------- Export PDF -------------------------
@api_bp.route("/projects/<project_name>/sdd/pdf", methods=["GET"])
@require_api_key
@rate_limit
@validate_project_route
def export_sdd_pdf(project_name):
    """
    Exporta o SDD do projeto como PDF.
    Suporta renderização de diagramas Mermaid via Playwright (modo headless).
    Caso o Playwright não esteja disponível, utiliza WeasyPrint (sem diagramas).
    """
    # 1. Buscar o conteúdo do SDD (Supabase ou arquivo local)
    project_data = load_project(project_name)
    sdd_content = _load_saved_sdd(project_name, project_data)

    if not sdd_content:
        return jsonify({"error": "Nenhum SDD encontrado para este projeto"}), 404

    # 2. Converter Markdown para HTML
    try:
        import markdown

        html_body = markdown.markdown(
            sdd_content,
            extensions=[
                "tables",
                "fenced_code",
                "codehilite",
                "toc",
                "nl2br",
                "sane_lists",
            ],
        )

        def convert_mermaid_blocks(html):
            """Converte <pre><code class="language-mermaid"> para <pre class="mermaid">
            para que o Mermaid.js detecte e renderize os diagramas corretamente."""
            pattern = re.compile(
                r'<pre><code class="language-mermaid">(.*?)</code></pre>', re.DOTALL
            )
            return pattern.sub(r'<pre class="mermaid">\1</pre>', html)

        html_body = _sanitize_sdd_html(convert_mermaid_blocks(html_body))

    except ImportError:
        # Fallback mínimo: exibir como texto pré-formatado
        from markupsafe import escape
        html_body = f"<pre>{escape(sdd_content)}</pre>"

    # 3. Renderizar HTML completo com template Jinja2
    try:
        html_content = render_template_string(
            PDF_HTML_TEMPLATE, title=f"SDD - {project_name}", content=html_body
        )
    except Exception as e:
        log.exception("Erro ao renderizar template HTML")
        return jsonify({"error": f"Erro ao preparar HTML: {str(e)}"}), 500

    # 4. Gerar PDF
    pdf_bytes = None

    # Tentativa principal: Playwright (recomendado — suporta Mermaid via JS)
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            page = browser.new_page()
            page.set_content(html_content, wait_until="networkidle")

            # Aguarda o módulo Mermaid carregar e executa a renderização
            page.wait_for_function("typeof window.renderMermaid === 'function'", timeout=5000)
            page.evaluate("window.renderMermaid()")
            # Pausa para garantir que os diagramas SVG sejam desenhados
            page.wait_for_timeout(1500)

            pdf_bytes = page.pdf(
                format="A4",
                margin={"top": "20mm", "right": "15mm", "bottom": "20mm", "left": "15mm"},
                print_background=True,
            )
            browser.close()
            log.info(f"PDF gerado com Playwright para projeto '{project_name}'")

    except ImportError:
        log.warning(
            "Playwright não instalado. Utilizando WeasyPrint "
            "(diagramas Mermaid não serão renderizados)."
        )
    except Exception as e:
        log.error(
            f"Falha ao gerar PDF com Playwright para '{project_name}': {e}. "
            "Tentando fallback WeasyPrint."
        )

    # Fallback: WeasyPrint (não executa JS — diagramas Mermaid ficam em branco)
    if pdf_bytes is None:
        try:
            from weasyprint import HTML

            pdf_file = io.BytesIO()
            HTML(string=html_content).write_pdf(pdf_file)
            pdf_bytes = pdf_file.getvalue()
            log.info(f"PDF gerado com WeasyPrint para projeto '{project_name}'")

        except ImportError:
            return (
                jsonify(
                    {
                        "error": (
                            "Nenhuma biblioteca de PDF disponível. "
                            "Instale 'playwright' ou 'weasyprint'."
                        )
                    }
                ),
                500,
            )
        except Exception as e:
            log.exception("Erro ao gerar PDF com WeasyPrint")
            return jsonify({"error": f"Falha na geração do PDF: {str(e)}"}), 500

    # 5. Enviar o arquivo PDF ao cliente
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{project_name}_SDD.pdf",
    )

# ------------------------- Analytics -------------------------
@api_bp.route("/analytics", methods=["GET"])
@require_api_key
@rate_limit
def analytics():
    sb = get_supabase()
    if not sb:
        return jsonify({"error": "Supabase não configurado"}), 503
    try:
        result = sb.table("v_projects_summary").select("*").order("updated_at", desc=True).execute()
        projects = result.data or []
        total = len(projects)
        finalized = sum(1 for p in projects if p.get("status") == "finalizado")
        return jsonify({
            "total_projects": total,
            "finalizados": finalized,
            "em_andamento": total - finalized,
            "projects": projects,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ------------------------- Health -------------------------
@api_bp.route("/health", methods=["GET"])
def health():
    groq_ok = bool(GROQ_API_KEY)
    sb = get_supabase()
    sb_ok = False
    if sb:
        try:
            sb.table("projects").select("id").limit(1).execute()
            sb_ok = True
        except Exception:
            pass
    redis_ok = False
    from cache import _redis_client
    if _redis_client:
        try:
            _redis_client.ping()
            redis_ok = True
        except Exception:
            pass
    status_code = 200 if groq_ok else 503
    return jsonify({
        "status": "ok" if groq_ok else "missing_groq_key",
        "version": "4.1",
        "groq_key": "configurada" if groq_ok else "AUSENTE",
        "supabase": "conectado" if sb_ok else "não configurado / erro",
        "redis": "conectado" if redis_ok else "não configurado (cache em memória)",
        "model": DEFAULT_MODEL,
        "quality_threshold": QUALITY_THRESHOLD,
        "quality_max_score": Scorer.MAX_SCORE,
        "storage": "supabase+local" if sb_ok else "local_only",
        "cache": {
            "backend": "redis" if redis_ok else "memory",
            "ttl_seconds": CACHE_TTL,
            "current_size": "gerenciado pelo Redis" if _redis_client else len(CACHE),
        },
        "time": datetime.now().isoformat(),
    }), status_code

# ------------------------- Frontend -------------------------
@api_bp.route("/")
def index():
    return render_template("index.html")
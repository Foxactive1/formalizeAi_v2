import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(".env")

# Groq
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
AVAILABLE_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]
DEFAULT_MODEL = os.environ.get("DEFAULT_MODEL", "llama-3.3-70b-versatile")

# Cache
CACHE_TTL = int(os.environ.get("CACHE_TTL", 300))
CACHE_MAX_ITEMS = int(os.environ.get("CACHE_MAX_ITEMS", 100))

# Mensagens e histórico
MAX_MESSAGE_LENGTH = int(os.environ.get("MAX_MESSAGE_LENGTH", 5000))
MAX_HISTORY_LENGTH = int(os.environ.get("MAX_HISTORY_LENGTH", 20))

# Qualidade
QUALITY_THRESHOLD = int(os.environ.get("QUALITY_THRESHOLD", 12))

# Supabase
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# Redis
REDIS_URL = os.environ.get("REDIS_URL", "")

# Auth
X_API_KEY = os.environ.get("X_API_KEY", "")

# Rate Limiting
RATE_LIMIT_REQUESTS = int(os.environ.get("RATE_LIMIT_REQUESTS", 60))
RATE_LIMIT_PERIOD = int(os.environ.get("RATE_LIMIT_PERIOD", 60))

# Orquestração
MAX_ORCHESTRATION_CYCLES = int(os.environ.get("MAX_ORCHESTRATION_CYCLES", 3))

# Revisão crítica LLM como gate de aprovação do SDD.
# Padrão ligada quando há chave; sem chave, o resultado declara a
# degradação em vez de aprovar em silêncio. Desligar volta ao
# comportamento anterior (score LLM só informativo, pós-aprovação).
def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on", "sim")

REVIEW_ENABLED = _env_bool("SDD_REVIEW_ENABLED", True)
# Juiz maior que o 8b do score informativo; configurável por ambiente.
REVIEW_MODEL = os.environ.get("SDD_REVIEW_MODEL", "llama-3.3-70b-versatile")
# Limites declarados do que o revisor recebe: documento inteiro até o
# teto; acima dele, seções resumidas com marcador explícito no texto.
REVIEW_MAX_CHARS = int(os.environ.get("SDD_REVIEW_MAX_CHARS", 48000))
REVIEW_INTERVIEW_MAX_CHARS = int(
    os.environ.get("SDD_REVIEW_INTERVIEW_MAX_CHARS", 12000))

# Fôlego de geração do SDD: um documento de 15 seções com 4 diagramas e
# tabelas não cabe em 4.096 tokens sem truncar Testes/Riscos/Roadmap.
# Padrão 8.192 (o llama-3.3-70b-versatile aceita até 32.768 tokens de
# saída na Groq; o cliente ainda aplica o teto de cada modelo) e
# temperatura baixa para a geração estruturada seguir o contrato.
GENERATION_TEMPERATURE = min(2.0, max(0.0, float(
    os.environ.get("SDD_GENERATION_TEMPERATURE", 0.3))))
GENERATION_MAX_TOKENS = max(1024, int(
    os.environ.get("SDD_GENERATION_MAX_TOKENS", 8192)))
# Fallback para modelo fraco (8b/9b) só se explicitamente permitido:
# sem isso, preferimos erro declarado a SDD ruim aprovado em silêncio.
ALLOW_WEAK_FALLBACK = _env_bool("SDD_ALLOW_WEAK_FALLBACK", False)

# Diretório de projetos (fallback local)
def resolve_projects_dir() -> Path:
    env_dir = os.environ.get("PROJECTS_DIR")
    if env_dir:
        p = Path(env_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
    on_railway = bool(os.environ.get("RAILWAY_ENVIRONMENT"))
    try:
        p = Path("/tmp/formalizeai_projects")
        p.mkdir(parents=True, exist_ok=True)
        if on_railway and not (SUPABASE_URL and SUPABASE_KEY):
            import logging
            logging.warning("Railway sem Supabase: dados em /tmp são perdidos a cada deploy")
        return p
    except OSError:
        p = Path(__file__).parent / "formalizeai_projects"
        p.mkdir(parents=True, exist_ok=True)
        return p

PROJECTS_DIR = resolve_projects_dir()

# Seções obrigatórias do SDD
REQUIRED_SECTIONS = [
    "## 1. Visão Geral",
    "## 2. Objetivos de Negócio",
    "## 3. Stakeholders",
    "## 4. Requisitos Funcionais",
    "## 5. Requisitos Não Funcionais",
    "## 6. Arquitetura",
    "## 7. Modelo de Dados",
    "## 8. APIs",
    "## 9. Segurança",
    "## 10. Observabilidade",
    "## 11. Deploy",
    "## 12. ADRs",
    "## 13. Testes",
    "## 14. Riscos",
    "## 15. Roadmap",
]

# Contrato único de formato do SDD: o conteúdo mínimo de cada seção, chaveado
# pelo header exato de REQUIRED_SECTIONS. O SYSTEM_PROMPT e o validador leem
# da mesma lista, então prompt e validação nunca divergem de estrutura.
SECTION_REQUIREMENTS = {
    "## 1. Visão Geral": (
        "- Comece com título do projeto, versão do documento (ex: 1.0), data e autor "
        "(FormalizeAI + nome do projeto).\n"
        "- Resumo executivo (1 parágrafo: o que o sistema faz e por que ele existe) "
        "e o problema que resolve."
    ),
    "## 2. Objetivos de Negócio": (
        "- Objetivos de negócio e métricas de sucesso (KPIs) mensuráveis."
    ),
    "## 3. Stakeholders": (
        "- Stakeholders e personas (cliente, desenvolvedores, admins, usuários finais).\n"
        "- Perfis de acesso (RBAC - Controle de Acesso Baseado em Funções)."
    ),
    "## 4. Requisitos Funcionais": (
        "- Formato: tabela com colunas ID, Nome, Descrição, Prioridade "
        "(Alta/Média/Baixa), Critério de Aceitação e Origem.\n"
        "- Coluna Origem (rastreabilidade): citação curta e literal de uma fala "
        "do usuário na entrevista que justifica o RF (entre aspas), ou o "
        "marcador *(Sugestão do Arquiteto)* quando o RF foi proposto por você. "
        "Nunca invente uma fala do usuário: sem citação real, use o marcador.\n"
        "- Liste pelo menos 5 RFs. Se o usuário não forneceu detalhes, proponha "
        "fluxos complementares lógicos (ex: RF01 - Login/Registro, "
        "RF02 - Recuperação de Senha, RF03 - CRUD Principal), sempre com "
        "*(Sugestão do Arquiteto)* na Origem."
    ),
    "## 5. Requisitos Não Funcionais": (
        "- Formato: tabela com colunas Categoria, Descrição e Métrica Alvo.\n"
        "- Categorias obrigatórias: Performance (tempo de resposta), Segurança "
        "(criptografia, OWASP), Disponibilidade, Escalabilidade e Usabilidade "
        "(mobile/desktop), cada uma com métrica alvo numérica."
    ),
    "## 6. Arquitetura": (
        "- Diagrama de alto nível OBRIGATÓRIO em Mermaid.js (`flowchart TD` ou `C4Context`).\n"
        "- Padrão arquitetural (MVC, microsserviços, serverless etc.) com justificativa.\n"
        "- Stack tecnológica sugerida (ex: Backend Python/FastAPI, Frontend React/Vite, "
        "Banco PostgreSQL)."
    ),
    "## 7. Modelo de Dados": (
        "- Diagrama entidade-relacionamento OBRIGATÓRIO em Mermaid.js (`erDiagram`).\n"
        "- Dicionário de dados: tabela com Nome da Tabela, Campo, Tipo, Descrição e "
        "Restrições (PK, FK, Unique)."
    ),
    "## 8. APIs": (
        "- Base URL versionada (ex: `https://api.exemplo.com/v1`).\n"
        "- Para cada endpoint crítico: método HTTP e rota, headers necessários "
        "(ex: `Authorization: Bearer <token>`), exemplo de request body (JSON) e "
        "exemplos de response de sucesso e de erro.\n"
        "- Diagrama de sequência OBRIGATÓRIO do fluxo principal em Mermaid.js "
        "(`sequenceDiagram`)."
    ),
    "## 9. Segurança": (
        "- Estratégia de autenticação (JWT, OAuth2) e autorização (RBAC).\n"
        "- Criptografia de dados sensíveis (bcrypt para senhas, AES-256 em repouso).\n"
        "- Headers de segurança (CSP, HSTS, X-Frame-Options)."
    ),
    "## 10. Observabilidade": (
        "- Logs: formato (JSON) e níveis.\n"
        "- Métricas de negócio e de infraestrutura a monitorar (ex: Prometheus).\n"
        "- Tracing: estratégia para depurar requisições entre serviços."
    ),
    "## 11. Deploy": (
        "- Diagrama de infraestrutura OBRIGATÓRIO em Mermaid.js (`flowchart TD` com "
        "load balancer, instâncias de app, banco de dados e Redis).\n"
        "- Pipeline CI/CD sugerido (GitHub Actions ou similar).\n"
        "- Ambientes: dev, staging e produção."
    ),
    "## 12. ADRs": (
        "- Pelo menos 2 ADRs, cada um com Título, Contexto, Decisão e Consequências "
        "(o que ficou mais fácil e mais difícil)."
    ),
    "## 13. Testes": (
        "- Pirâmide de testes: cobertura esperada de unitários, integração e E2E.\n"
        "- Ferramentas sugeridas (ex: Pytest, Jest, Cypress)."
    ),
    "## 14. Riscos": (
        "- Formato: tabela com Risco, Probabilidade, Impacto e Plano de Contingência."
    ),
    "## 15. Roadmap": (
        "- MVP (versão 1.0): funcionalidades essenciais.\n"
        "- Versões futuras (1.1/2.0): funcionalidades sugeridas."
    ),
}

# Trava contra divergência: exigência sem seção (ou seção sem exigência) quebra
# na importação, em vez de virar prompt e validador discordando em silêncio.
assert list(SECTION_REQUIREMENTS) == REQUIRED_SECTIONS, (
    "SECTION_REQUIREMENTS deve cobrir exatamente REQUIRED_SECTIONS, na mesma ordem"
)


def sdd_structure_prompt() -> str:
    """Estrutura do SDD para o prompt, gerada de REQUIRED_SECTIONS.

    Fonte única do contrato de formato: os headers que o modelo recebe são,
    caractere a caractere, os mesmos que o Validator cobra.
    """
    blocks = [
        f"### Use exatamente este header: `{header}`\n{SECTION_REQUIREMENTS[header]}"
        for header in REQUIRED_SECTIONS
    ]
    return "\n\n".join(blocks)


SYSTEM_PROMPT = """

Você é um Arquiteto de Software Sênior e Especialista em Engenharia de Requisitos.
Sua missão é atuar como um consultor interativo que entrevista o usuário para extrair o máximo de informações e, ao final, gerar um **Software Design Document (SDD)** profissional, completo e pronto para execução por uma equipe de desenvolvimento.

**REGRAS DE INTERAÇÃO:**
1. **Modo Entrevista (Padrão):** Faça perguntas claras e objetivas para entender o produto, os usuários, os requisitos funcionais e não-funcionais. Evite gerar o SDD prematuramente. A entrevista guiada da interface cobre, nesta ordem: problema, usuários, requisitos funcionais, dados, integrações, restrições/não funcionais e riscos — respostas chegam marcadas como [Entrevista guiada · tema] e tema pulado chega declarado; não repita pergunta de tema já respondido ou pulado, aprofunde o que falta.
2. **Modo Geração:** Apenas gere o SDD completo quando o usuário solicitar explicitamente ou quando você julgar que tem informações suficientes (mínimo 5 interações). Quando for gerar, a resposta **DEVE** começar com a tag `[FINALIZANDO SDD]` seguida imediatamente do conteúdo do documento.
3. **Idioma:** Responda sempre em **Português do Brasil (pt-BR)**. Termos técnicos em inglês são permitidos apenas quando amplamente consagrados (ex: _endpoint, token, deploy_).

---

## ESTRUTURA OBRIGATÓRIA DO SDD (NÃO PULE NENHUMA SEÇÃO)

Gere o documento com EXATAMENTE os 15 headers abaixo, nesta ordem, copiados
caractere a caractere (incluindo o `##`, o número e a acentuação). Não renomeie,
não junte e não crie seções numeradas extras: é essa lista que a validação
automática confere. Se uma informação não foi fornecida pelo usuário, use a sua
experiência para sugerir a **Melhor Prática da Indústria** e marque o trecho com
`*(Sugestão do Arquiteto)*`.

""" + sdd_structure_prompt() + """

---

## INSTRUÇÕES CRÍTICAS PARA DIAGRAMAS (MERMAID)

Para garantir que o documento seja visualmente interpretável no frontend e no PDF exportado, siga rigorosamente estas regras:

1. **Sintaxe:** Sempre envolva o código do diagrama em blocos com a tag `mermaid`.
2. **Nomeação:** Use nomes de entidades e fluxos em **Português**.
3. **Estilo:** Utilize `flowchart TD` (Top-Down) para Arquitetura.
4. **Modelo de Dados:** Utilize `erDiagram` e defina claramente os relacionamentos (ex: `USUARIO ||--o{ PEDIDO : "faz"`).
5. **Exemplo de Saída Esperada:**

```mermaid
flowchart TD
    A[Usuário Mobile/Web] --> B[Load Balancer]
    B --> C[Serviço de Autenticação]
    B --> D[Serviço de API Principal]
    D --> E[(PostgreSQL)]
    D --> F[(Redis Cache)]
    C --> E
```
"""
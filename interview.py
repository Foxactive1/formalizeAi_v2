# interview.py — Entrevista guiada: roteiro determinístico de temas.
#
# Fonte única do roteiro: a interface renderiza o que este módulo
# devolve (pergunta, exemplo, progresso), sem duplicar a lista em JS.
# Cada resposta vira uma fala do usuário no histórico do projeto,
# marcada com o tema — é essa fala que a coluna Origem dos RFs cita.
# Pular também vira fala declarada: tema pulado é sugestão do
# arquiteto, nunca invenção em nome do usuário. O progresso é
# derivado do histórico, então reabrir o projeto restaura o estado
# sem tabela nova.
import re

GUIDED_TOPICS = (
    {
        "id": "problema",
        "title": "Problema",
        "question": "Qual problema o sistema resolve? Como isso é feito "
                    "hoje, sem ele, e o que dói nesse jeito atual?",
        "example": "Ex.: \"Hoje a recepção anota os horários num caderno "
                   "e dois pacientes acabam marcados no mesmo horário.\"",
    },
    {
        "id": "usuarios",
        "title": "Usuários",
        "question": "Quem vai usar o sistema? Liste os perfis (ex.: dono, "
                    "equipe, cliente final) e o que cada um precisa fazer.",
        "example": "Ex.: \"A recepção agenda e cancela; o dono vê "
                   "relatórios; o paciente só consulta e confirma.\"",
    },
    {
        "id": "requisitos",
        "title": "Requisitos funcionais",
        "question": "Quais são as coisas mais importantes que o sistema "
                    "precisa fazer? Liste as funções principais, na "
                    "ordem de importância.",
        "example": "Ex.: \"Cadastrar cliente, agendar horário sem "
                   "conflito, enviar lembrete um dia antes e cancelar "
                   "com aviso.\"",
    },
    {
        "id": "dados",
        "title": "Dados",
        "question": "Quais informações o sistema guarda? Pense nas "
                    "coisas principais (ex.: cliente, pedido, produto) "
                    "e nos dados de cada uma.",
        "example": "Ex.: \"Paciente com nome, telefone e convênio; "
                   "consulta com data, horário, profissional e status.\"",
    },
    {
        "id": "integracoes",
        "title": "Integrações",
        "question": "O sistema conversa com algo de fora? Pagamento, "
                    "WhatsApp, e-mail, outro sistema que já existe?",
        "example": "Ex.: \"Lembrete por WhatsApp e cobrança por Pix; "
                   "sem integração com o sistema atual da clínica.\"",
    },
    {
        "id": "restricoes",
        "title": "Restrições e não funcionais",
        "question": "Quais limites valem? Prazo, orçamento, celular ou "
                    "computador, quantas pessoas ao mesmo tempo, dados "
                    "sensíveis que exigem cuidado (LGPD)?",
        "example": "Ex.: \"Precisa funcionar no celular da recepção, "
                   "até 5 pessoas ao mesmo tempo, dados de saúde com "
                   "acesso só da equipe.\"",
    },
    {
        "id": "riscos",
        "title": "Riscos",
        "question": "O que pode dar errado? O que mais preocupa você "
                    "nesse sistema e o que acontece se ele parar?",
        "example": "Ex.: \"Se cair no horário de pico, a recepção "
                   "volta pro caderno; vazamento de dados de paciente "
                   "é o maior medo.\"",
    },
)

_TOPICS_BY_ID = {topic["id"]: topic for topic in GUIDED_TOPICS}
_TOPICS_BY_TITLE = {topic["title"]: topic for topic in GUIDED_TOPICS}

_MARKER_RE = re.compile(
    r"^\[Entrevista guiada · (?P<title>.+?)\]\s*(?P<body>.*)$", re.DOTALL)
_SKIP_PREFIX = "(pulei este tema"


def topic_by_id(topic_id):
    """Tema do roteiro pelo id, ou None se não existir."""
    return _TOPICS_BY_ID.get(topic_id)


def format_answer(topic, answer):
    """Fala do usuário registrada no histórico, marcada com o tema."""
    return f"[Entrevista guiada · {topic['title']}] {answer.strip()}"


def format_skip(topic):
    """Fala declarada de pulo: o tema vira sugestão do arquiteto."""
    return (f"[Entrevista guiada · {topic['title']}] "
            "(pulei este tema — tratar como sugestão do arquiteto)")


def guided_progress(messages):
    """Progresso do roteiro derivado das falas marcadas no histórico.

    Tema respondido tem pelo menos uma resposta; pulado só conta como
    pulado enquanto não houver resposta (responder depois do pulo
    volta a ser fala do usuário). Conversa livre não marca tema:
    progresso honesto é só o que o roteiro cobriu.
    """
    answers = {topic["id"]: [] for topic in GUIDED_TOPICS}
    skipped = set()
    for message in messages or []:
        if message.get("role") != "user":
            continue
        match = _MARKER_RE.match(message.get("content") or "")
        if not match:
            continue
        topic = _TOPICS_BY_TITLE.get(match.group("title").strip())
        if topic is None:
            continue
        body = match.group("body").strip()
        if body.startswith(_SKIP_PREFIX):
            skipped.add(topic["id"])
        elif body:
            answers[topic["id"]].append(body)

    topics = []
    for topic in GUIDED_TOPICS:
        topic_answers = answers[topic["id"]]
        if topic_answers:
            status = "answered"
        elif topic["id"] in skipped:
            status = "skipped"
        else:
            status = "pending"
        topics.append({
            **topic,
            "status": status,
            "answers": len(topic_answers),
            "last_answer": topic_answers[-1][:280] if topic_answers else None,
        })

    pending = [t for t in topics if t["status"] == "pending"]
    return {
        "topics": topics,
        "total": len(topics),
        "answered": sum(1 for t in topics if t["status"] == "answered"),
        "skipped": sum(1 for t in topics if t["status"] == "skipped"),
        "pending": len(pending),
        "missing": [t["title"] for t in pending],
        "skipped_titles": [t["title"] for t in topics
                           if t["status"] == "skipped"],
        "complete": not pending,
        "next_topic": pending[0]["id"] if pending else None,
    }

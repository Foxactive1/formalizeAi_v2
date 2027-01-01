# prompt_engine.py
from config import REQUIRED_SECTIONS, SYSTEM_PROMPT

class PromptEngine:
    @staticmethod
    def initial_interview(user_message: str) -> str:
        """Retorna a mensagem do usuário para continuar a entrevista.
        O SYSTEM_PROMPT já fornece todas as diretrizes."""
        return user_message

    @staticmethod
    def force_generation() -> str:
        """Prompt para forçar a geração do SDD completo."""
        headers = "\n".join(f"  - `{header}`" for header in REQUIRED_SECTIONS)
        return (
            "Com base em TUDO que foi discutido nesta entrevista, "
            "gere agora o Software Design Document completo e atualizado. "
            "Responda exatamente com [FINALIZANDO SDD] seguido do documento inteiro em Markdown.\n\n"
            "Use EXATAMENTE estes 15 headers de seção, nesta ordem, copiados "
            "caractere a caractere (sem renomear, juntar ou criar seções "
            f"numeradas extras):\n{headers}\n\n"
            "Na tabela de Requisitos Funcionais, cada RF leva a coluna "
            "Origem: citação curta e literal de uma fala do usuário nesta "
            "entrevista, ou *(Sugestão do Arquiteto)* quando o RF for "
            "proposto por você. Nunca invente uma fala do usuário. "
            "Respostas marcadas como [Entrevista guiada · tema] são "
            "falas do usuário e podem ser citadas na Origem; tema "
            "declarado como pulado na entrevista guiada não tem fala "
            "do usuário, então o que vier dele leva "
            "*(Sugestão do Arquiteto)*."
        )

    @staticmethod
    def fix_prompt(validation: dict, score: int, max_score: int,
                   section_scores: dict = None,
                   review_issues: list = None,
                   truncated: bool = False) -> str:
        """Prompt de correção para o ciclo de orquestração.

        Lista os headers exatos faltantes, as faltas estruturais, as
        divergências de consistência cruzada e as seções mais fracas
        (menor nota primeiro), para o ciclo corrigir conteúdo priorizado
        em vez de gastar regeneração adivinhando o formato cobrado.
        """
        missing = validation.get("missing") or []
        structural = validation.get("structural") or {}
        structural_issues = [
            f"{header}: {issue}"
            for header in REQUIRED_SECTIONS
            for issue in (structural.get(header) or {}).get("issues") or []
            if issue != "seção ausente"
        ]
        if not structural_issues and not structural:
            # Validação antiga/sem detalhe: cai para a lista plana.
            structural_issues = [
                issue for issue in (validation.get("issues") or [])
                if not issue.endswith(": seção ausente")
            ]
        consistency_issues = validation.get("consistency_issues") or []
        grounding_missing = (validation.get("grounding") or {}).get("missing") or []
        if grounding_missing:
            # O bloco dedicado abaixo nomeia os RFs; não duplicar nas faltas.
            structural_issues = [
                issue for issue in structural_issues
                if "sem origem declarada" not in issue
                and "coluna Origem" not in issue
            ]

        if section_scores is None:
            consistency = validation.get("consistency") or {}
            section_scores = {}
            for header in REQUIRED_SECTIONS:
                faltas = len((structural.get(header) or {}).get("issues") or []) \
                    + len(consistency.get(header) or [])
                section_scores[header] = {
                    "score": max(0, 10 - 2 * faltas), "max": 10}
        ordem = {h: i for i, h in enumerate(REQUIRED_SECTIONS)}
        piores = sorted(
            (h for h in REQUIRED_SECTIONS
             if section_scores.get(h, {}).get("score", 10)
             < section_scores.get(h, {}).get("max", 10)),
            key=lambda h: (section_scores[h]["score"], ordem[h]),
        )[:5]
        if piores:
            piores_block = (
                "\nSeções mais fracas (prioridade de correção, menor nota primeiro):\n"
                + "\n".join(
                    f"  - {h}: {section_scores[h]['score']}/"
                    f"{section_scores[h].get('max', 10)}" for h in piores)
                + "\n"
            )
        else:
            piores_block = ""
        if consistency_issues:
            consistency_block = (
                "\nDivergências de consistência cruzada (corrija citando o "
                "identificador na seção indicada):\n"
                + "\n".join(f"  - {issue}" for issue in consistency_issues)
                + "\n"
            )
        else:
            consistency_block = ""
        if structural_issues:
            structural_block = (
                "\nFaltas estruturais por seção (corrija cada uma na seção indicada):\n"
                + "\n".join(f"  - {issue}" for issue in structural_issues)
                + "\n"
            )
        else:
            structural_block = ""
        if missing:
            missing_block = (
                "Headers exatos faltando (copie cada um caractere a caractere, "
                "incluindo `##`, número e acentuação):\n"
                + "\n".join(f"  - `{header}`" for header in missing)
            )
        else:
            missing_block = "Nenhum header faltando; o problema é profundidade do conteúdo."
        if grounding_missing:
            grounding_block = (
                "\nRFs sem origem declarada (rastreabilidade): "
                + ", ".join(grounding_missing)
                + ". Para cada um, preencha a coluna Origem com uma citação "
                "curta e literal de uma fala do usuário na entrevista ou "
                "marque *(Sugestão do Arquiteto)*. NUNCA invente uma fala "
                "do usuário: sem citação real nesta conversa, use o "
                "marcador.\n"
            )
        else:
            grounding_block = ""
        if review_issues:
            review_block = (
                "\nRevisão crítica reprovou o documento (corrija cada issue "
                "na seção indicada; invenção sem base na entrevista só pode "
                "ficar se marcada como *(Sugestão do Arquiteto)*):\n"
                + "\n".join(
                    f"  - {item.get('section', 'Geral')}: {item.get('issue', '')}"
                    for item in review_issues)
                + "\n"
            )
        else:
            review_block = ""
        if truncated:
            truncation_block = (
                "\nA geração anterior foi TRUNCADA (limite de tokens ou "
                "última seção ausente/incompleta): documento cortado não "
                "é aceito como completo. Regenere o SDD inteiro, mais "
                "conciso nas seções iniciais se preciso, garantindo "
                "Testes, Riscos e Roadmap completos até o fim da "
                "seção 15.\n"
            )
        else:
            truncation_block = ""
        all_headers = "\n".join(f"  - `{header}`" for header in REQUIRED_SECTIONS)
        return (
            f"O SDD gerado não atingiu o padrão mínimo.\n\n"
            f"Score atual: {score}/{max_score}.\n"
            f"{missing_block}\n{truncation_block}{piores_block}"
            f"{grounding_block}{review_block}"
            f"{consistency_block}{structural_block}\n"
            "**INSTRUÇÕES CRÍTICAS DE CORREÇÃO:**\n"
            "1. Regenere o documento com EXATAMENTE estes 15 headers, nesta ordem, "
            f"sem renomear, juntar ou criar seções numeradas extras:\n{all_headers}\n"
            "2. Preencha TODAS as seções obrigatórias com o conteúdo mínimo de cada uma.\n"
            "3. Cite cada RF pelo ID em Testes e no Roadmap, cada entidade do "
            "Modelo de Dados nas APIs e cada endpoint em Testes. Cada RF "
            "declara a Origem: citação literal da entrevista ou "
            "*(Sugestão do Arquiteto)*, sem inventar fala do usuário.\n"
            "4. **SUBSTITUA QUALQUER DESCRIÇÃO DE ARQUITETURA POR CÓDIGO MERMAID VÁLIDO.**\n"
            "5. Inclua exemplos de código de API (JSON) reais.\n\n"
            "Regenere o SDD completo agora."
        )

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
            f"numeradas extras):\n{headers}"
        )

    @staticmethod
    def fix_prompt(validation: dict, score: int, max_score: int) -> str:
        """Prompt de correção para o ciclo de orquestração.

        Lista os headers exatos faltantes (os mesmos de REQUIRED_SECTIONS,
        como o Validator os devolve), para o ciclo corrigir conteúdo em vez
        de gastar regeneração adivinhando o formato cobrado.
        """
        missing = validation.get("missing") or []
        structural_issues = [
            issue for issue in (validation.get("issues") or [])
            if not issue.endswith(": seção ausente")
        ]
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
        all_headers = "\n".join(f"  - `{header}`" for header in REQUIRED_SECTIONS)
        return (
            f"O SDD gerado não atingiu o padrão mínimo.\n\n"
            f"Score atual: {score}/{max_score}.\n"
            f"{missing_block}\n{structural_block}\n"
            "**INSTRUÇÕES CRÍTICAS DE CORREÇÃO:**\n"
            "1. Regenere o documento com EXATAMENTE estes 15 headers, nesta ordem, "
            f"sem renomear, juntar ou criar seções numeradas extras:\n{all_headers}\n"
            "2. Preencha TODAS as seções obrigatórias com o conteúdo mínimo de cada uma.\n"
            "3. **SUBSTITUA QUALQUER DESCRIÇÃO DE ARQUITETURA POR CÓDIGO MERMAID VÁLIDO.**\n"
            "4. Inclua exemplos de código de API (JSON) reais.\n\n"
            "Regenere o SDD completo agora."
        )

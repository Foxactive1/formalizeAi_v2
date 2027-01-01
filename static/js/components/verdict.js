import { el, list } from "../dom.js";

// Painel do veredito completo: nota, corte, o que falta, nota por
// seção, origem dos requisitos, revisão crítica e geração.
export function generationStatus(orch) {
  if (!orch) return "";
  if (orch.status === "approved") return "SDD aprovado.";
  if (orch.status === "needs_review")
    return "SDD gerado, mas precisa de revisão — veja o veredito.";
  return "A geração do SDD falhou — veja o veredito.";
}

export class Verdict {
  constructor(box) {
    this.box = box;
  }

  hide() { this.box.hidden = true; }

  show(orch) {
    if (!orch) { this.hide(); return; }
    const ok = orch.status === "approved";
    const isError = orch.status === "error";
    const validation = orch.validation || {};
    const review = orch.review || {};
    const generation = orch.generation || {};
    const reviewIssues = (review.issues || []).map((i) =>
      `${i.section || "geral"} [${i.severity || "sem severidade"}]: ${i.issue || ""}`);
    const issues = [...new Set([
      ...(validation.issues || []),
      ...(validation.grounding_issues || []),
    ])];

    const children = [el("h3", "Veredito")];
    const statusLine = el("p");
    statusLine.appendChild(el("span",
      ok ? "Aprovado" : isError ? "Erro na geração" : "Precisa de revisão",
      ok ? "ok" : "warn"));
    children.push(statusLine);

    const heuristic = orch.heuristic_score ?? orch.score;
    const heuristicMax = orch.heuristic_max_score ?? 18;
    let cut = `Corte de aprovação: nota heurística de pelo menos ` +
      `${orch.threshold ?? 12}/${heuristicMax} (a sua: ${heuristic}/${heuristicMax}) ` +
      "e validação completa sem faltas.";
    if (orch.llm_score != null && orch.max_score > heuristicMax) {
      cut += ` O total ${orch.score}/${orch.max_score} inclui ` +
        `+${orch.llm_score} da avaliação por modelo, que não decide a aprovação.`;
    }
    children.push(el("p", cut, "muted"));
    children.push(el("p", ok
      ? "Próximo passo: baixar o PDF ou o Markdown, ou seguir refinando na entrevista."
      : isError
        ? "Próximo passo: tente gerar de novo; se persistir, verifique a chave e o modelo."
        : "Próximo passo: corrija o que falta abaixo — continue a entrevista " +
          "com essas informações ou gere de novo para rodar os ciclos de correção.",
      "next-step"));

    const warnings = [];
    if (orch.warning) warnings.push(orch.warning);
    if (generation.truncated) warnings.push(
      "Geração truncada: o documento foi cortado e não foi aceito como completo.");
    if (generation.fallback_used) warnings.push(
      `Fallback de modelo: solicitado ${generation.requested_model}, ` +
      `gerado por ${generation.model_used}.`);
    if (review.degraded) warnings.push(
      "Revisão crítica degradada: " + (review.reason || "revisor indisponível") + ".");
    children.push(el("h3", "Avisos"),
      list([...new Set(warnings)], "Sem avisos."));

    // needs_review nunca aparece sem dizer o que falta.
    const faltas = [...issues, ...reviewIssues];
    if (isError && !faltas.length) faltas.push(
      orch.error || orch.warning || "A geração falhou sem detalhe do servidor.");
    if (!ok && !faltas.length) faltas.push(
      orch.warning || "A nota ficou abaixo do corte ou a validação reprovou; " +
      "veja as notas por seção abaixo.");
    children.push(el("h3", "O que falta"),
      list(faltas, "Nada faltando: estrutura, consistência e origem aprovadas."));

    children.push(el("h3", "Nota por seção (piores primeiro)"));
    const bySection = (orch.breakdown || {}).by_section || {};
    const entries = Object.entries(bySection)
      .sort((a, b) => (a[1].score ?? 0) - (b[1].score ?? 0));
    if (!entries.length) {
      children.push(el("p", "Sem notas por seção nesta resposta.", "muted"));
    } else {
      const ul = document.createElement("ul");
      entries.forEach(([header, data]) => {
        const li = document.createElement("li");
        const row = el("div", "", "section-score");
        row.append(el("span", header.replace(/^##\s*/, "")),
                   el("span", `${data.score}/${data.max}`, "pts"));
        li.appendChild(row);
        (data.issues || []).forEach((issue) =>
          li.appendChild(el("div", "— " + issue, "muted")));
        ul.appendChild(li);
      });
      children.push(ul);
    }

    const grounding = validation.grounding || {};
    let groundingText = grounding.total
      ? `${grounding.from_user} de ${grounding.total} requisitos vieram das ` +
        `suas falas; ${grounding.suggested} são sugestões do arquiteto.`
      : "Nenhum requisito com origem declarada foi encontrado.";
    if ((grounding.missing || []).length) {
      groundingText += ` Sem origem: ${grounding.missing.join(", ")}.`;
    }
    children.push(el("h3", "Origem dos requisitos"), el("p", groundingText));

    children.push(el("h3", "Revisão crítica"));
    if (review.ran && review.approved) {
      children.push(el("p", "Aprovado pela revisão crítica.", "ok"));
    } else if (review.ran) {
      children.push(el("p",
        `Reprovado pela revisão crítica (${reviewIssues.length} observação(ões)):`,
        "warn"), list(reviewIssues, "Sem observações."));
    } else {
      children.push(el("p",
        "Não executada" + (review.reason ? ": " + review.reason : "") + ".",
        "warn"));
    }

    let generationText = generation.model_used
      ? `Modelo usado: ${generation.model_used}.`
      : "Modelo usado não informado.";
    if (generation.fallback_used) {
      generationText += ` Solicitado: ${generation.requested_model}.`;
    }
    if (generation.truncated) generationText += " Documento truncado.";
    else if (generation.truncated === false) generationText += " Sem truncamento.";
    children.push(el("h3", "Geração"), el("p", generationText));

    this.box.replaceChildren(...children);
    this.box.hidden = false;
  }
}

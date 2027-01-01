import { el } from "../dom.js";

// Entrevista guiada: roteiro em ordem (problema, usuários, requisitos,
// dados, integrações, restrições, riscos) vindo do backend — pergunta,
// exemplo de boa resposta e progresso sem duplicar a lista em JS.
// Responder registra a fala do usuário marcada com o tema (é ela que
// a Origem dos RFs cita); pular declara que o tema vira sugestão do
// arquiteto. Tudo via createElement/textContent, sem HTML injetado.
const STATUS_LABEL = {
  answered: "respondido",
  skipped: "pulado (sugestão do arquiteto)",
  pending: "falta responder",
};
const STATUS_MARK = { answered: "✓", skipped: "↷", pending: "○" };

export class GuidedInterview {
  constructor(container, { onAnswer, onSkip }) {
    this.container = container;
    this.onAnswer = onAnswer;
    this.onSkip = onSkip;
    this.progress = null;
    this.selectedId = null;
    this.disabled = false;
    this.render();
  }

  setDisabled(value) {
    this.disabled = value;
    this.container.querySelectorAll("button, textarea").forEach((node) => {
      node.disabled = value;
    });
  }

  render(progress) {
    if (progress !== undefined) this.progress = progress;
    const box = el("div", "", "guided");
    box.appendChild(el("h3", "Entrevista guiada"));
    if (!this.progress) {
      box.appendChild(el("p",
        "Crie ou abra um projeto para começar o roteiro: problema, " +
        "usuários, requisitos, dados, integrações, restrições e riscos, " +
        "um tema de cada vez.", "muted"));
      this.container.replaceChildren(box);
      return;
    }

    const p = this.progress;
    const summary = el("p", "", "guided-summary");
    summary.setAttribute("aria-live", "polite");
    summary.textContent = p.complete
      ? `Roteiro completo: ${p.answered} tema(s) respondido(s)` +
        (p.skipped ? `, ${p.skipped} pulado(s) como sugestão do arquiteto` : "") +
        ". Já dá para gerar o SDD."
      : `Progresso: ${p.answered + p.skipped} de ${p.total} temas. ` +
        `Falta responder: ${p.missing.join(", ")}.`;
    box.appendChild(summary);

    // Progresso visível e navegável: tocar num tema abre a pergunta
    // dele (responder fora de ordem, revisitar pulado ou complementar).
    const list = el("ol", "", "guided-topics");
    p.topics.forEach((topic) => {
      const item = el("li");
      const button = el("button", "", "guided-topic " + topic.status);
      button.type = "button";
      button.disabled = this.disabled;
      button.setAttribute("aria-current",
        String(topic.id === this.currentId()));
      button.append(
        el("span", `${STATUS_MARK[topic.status]} ${topic.title}`, "guided-topic-title"),
        el("span", STATUS_LABEL[topic.status], "muted"));
      button.addEventListener("click", () => {
        this.selectedId = topic.id;
        this.render();
        const field = this.container.querySelector("#guided-answer");
        if (field) field.focus();
      });
      item.appendChild(button);
      list.appendChild(item);
    });
    box.appendChild(list);

    const current = p.topics.find((t) => t.id === this.currentId());
    if (current) box.appendChild(this.questionBox(current));
    this.container.replaceChildren(box);
  }

  currentId() {
    if (!this.progress) return null;
    const selected = this.progress.topics.find(
      (t) => t.id === this.selectedId);
    if (selected) return selected.id;
    return this.progress.next_topic;
  }

  questionBox(topic) {
    const box = el("div", "", "guided-question");
    box.appendChild(el("p", `Tema: ${topic.title}`, "guided-topic-name"));
    box.appendChild(el("p", topic.question, "guided-question-text"));
    box.appendChild(el("p", topic.example, "muted"));
    if (topic.status === "answered" && topic.last_answer) {
      box.appendChild(el("p",
        `Sua última resposta: “${topic.last_answer}”`, "muted"));
    }
    if (topic.status === "skipped") {
      box.appendChild(el("p",
        "Tema pulado: o que o SDD disser dele será sugestão do " +
        "arquiteto. Responder agora volta a ser fala sua.", "warn"));
    }

    const label = el("label",
      topic.status === "answered"
        ? "Complementar sua resposta"
        : "Sua resposta");
    label.htmlFor = "guided-answer";
    const field = document.createElement("textarea");
    field.id = "guided-answer";
    field.placeholder = "Responda com suas palavras — é esta fala que " +
      "o documento cita como origem dos requisitos.";
    field.disabled = this.disabled;
    box.append(label, field);

    const row = el("div", "", "row");
    const answer = el("button",
      topic.status === "answered" ? "Salvar complemento" : "Responder e avançar");
    answer.type = "button";
    answer.disabled = this.disabled;
    answer.addEventListener("click", () => {
      const text = field.value.trim();
      if (!text) {
        field.focus();
        return;
      }
      this.selectedId = null;
      this.onAnswer(topic.id, text);
    });
    row.appendChild(answer);

    if (topic.status !== "answered") {
      const skip = el("button", "Pular tema", "secondary");
      skip.type = "button";
      skip.disabled = this.disabled;
      skip.addEventListener("click", () => {
        this.selectedId = null;
        this.onSkip(topic.id);
      });
      row.appendChild(skip);
      box.appendChild(el("p",
        "Pular é permitido: o tema entra no SDD como sugestão do " +
        "arquiteto, declarado no documento.", "muted"));
    }
    box.appendChild(row);
    return box;
  }

  // Temas que ainda faltam, para a confirmação honesta ao gerar cedo.
  missingTitles() {
    return this.progress ? this.progress.missing : [];
  }

  skippedTitles() {
    return this.progress ? this.progress.skipped_titles : [];
  }
}

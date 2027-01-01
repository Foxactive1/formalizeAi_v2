import { el } from "../dom.js";

// Entrevista: bolhas com autor identificável, aria-live, estado vazio
// com pergunta inicial e contador de respostas do usuário.
export const FIRST_QUESTION =
  "Para começar: qual problema o sistema resolve, quem vai usar e " +
  "quais são as 3 coisas mais importantes que ele precisa fazer?";

export class Chat {
  constructor(container, emptyBox, counter) {
    this.container = container;
    this.emptyBox = emptyBox;
    this.counter = counter;
    this.userMessages = 0;
  }

  reset(messages = []) {
    this.container.replaceChildren();
    this.userMessages = 0;
    messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .forEach((m) => this.add(m.role, m.content, false));
    this.refresh();
  }

  add(role, text, refresh = true) {
    const div = el("div", "", "msg " + role);
    div.appendChild(el("span",
      role === "user" ? "Você" : "Arquiteto", "author"));
    div.appendChild(document.createTextNode(text));
    this.container.appendChild(div);
    this.container.scrollTop = this.container.scrollHeight;
    if (role === "user") this.userMessages += 1;
    if (refresh) this.refresh();
  }

  refresh() {
    const empty = this.userMessages === 0;
    this.emptyBox.hidden = !empty;
    if (empty) {
      this.emptyBox.replaceChildren(
        el("strong", "Entrevista ainda não começou. "),
        document.createTextNode(FIRST_QUESTION));
    }
    this.counter.textContent = this.userMessages === 0
      ? "Nenhuma resposta ainda — gere o SDD só depois de entrevistar, " +
        "ou ele será só sugestão do arquiteto."
      : `${this.userMessages} resposta(s) sua(s) na entrevista. ` +
        (this.userMessages < 3
          ? "Mais detalhes de usuários, requisitos e restrições melhoram o documento."
          : "Já dá para gerar; você pode refinar depois com o veredito.");
  }
}

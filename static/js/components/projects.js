import { el } from "../dom.js";

// Lista de projetos e projeto ativo sempre visível.
export class Projects {
  constructor(listEl, activeEl, onOpen) {
    this.listEl = listEl;
    this.activeEl = activeEl;
    this.onOpen = onOpen;
    this.active = "";
  }

  setActive(name, detail = "") {
    this.active = name || "";
    this.activeEl.hidden = !name;
    this.activeEl.replaceChildren();
    if (name) {
      this.activeEl.append(
        el("strong", "Projeto ativo: " + name),
        el("div", detail || "As ações abaixo valem para este projeto.", "muted"));
    }
    this.listEl.querySelectorAll("button").forEach((btn) => {
      btn.setAttribute("aria-current",
        btn.dataset.project === this.active ? "true" : "false");
    });
  }

  render(projects) {
    this.listEl.replaceChildren();
    if (!projects.length) {
      this.listEl.appendChild(el("li",
        "Nenhum projeto ainda. Crie o primeiro acima.", "muted"));
      return;
    }
    projects.forEach((project) => {
      const name = project.name || project.project || "";
      if (!name) return;
      const li = document.createElement("li");
      const btn = el("button",
        name + (project.status ? ` — ${project.status}` : ""));
      btn.type = "button";
      btn.dataset.project = name;
      btn.setAttribute("aria-current",
        name === this.active ? "true" : "false");
      btn.addEventListener("click", () => this.onOpen(name));
      li.appendChild(btn);
      this.listEl.appendChild(li);
    });
  }
}

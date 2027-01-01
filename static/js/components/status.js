import { el } from "../dom.js";

// Estados honestos: progresso com etapa e tempo decorrido, erro perto
// da ação (quem chama decide onde montar), nunca só "HTTP 404".
export class StatusBox {
  constructor(container) {
    this.container = container;
    this.timer = null;
  }

  clear() {
    this.stopTimer();
    this.container.replaceChildren();
  }

  info(text) {
    this.clear();
    const box = el("div", text, "progress");
    box.setAttribute("role", "status");
    this.container.appendChild(box);
  }

  error(text) {
    this.clear();
    const box = el("div", text, "error-box");
    box.setAttribute("role", "alert");
    this.container.appendChild(box);
    box.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  // Progresso da geração: etapa declarada + segundos contando, para a
  // espera longa (ciclos + revisão) não parecer travamento.
  progress(stage) {
    this.clear();
    const box = el("div", "", "progress");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    const label = el("span", stage + " ");
    const clock = el("span", "0s", "muted");
    box.append(label, clock);
    this.container.appendChild(box);
    const started = Date.now();
    this.timer = setInterval(() => {
      clock.textContent = Math.floor((Date.now() - started) / 1000) + "s";
    }, 1000);
  }

  stopTimer() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
}

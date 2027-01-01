import { Api } from "./api.js";
import { el } from "./dom.js";
import { Chat } from "./components/chat.js";
import { Projects } from "./components/projects.js";
import { StatusBox } from "./components/status.js";
import { Verdict, generationStatus } from "./components/verdict.js";
import { SddDocument } from "./components/document.js";
import { GuidedInterview } from "./components/guided.js";

// Orquestração da página: componentes reutilizáveis montados no index.
const $ = (id) => document.getElementById(id);
const api = new Api($("apikey"));
const chat = new Chat($("chat"), $("chat-empty"), $("chat-counter"));
const verdict = new Verdict($("verdict"));
const sddDocument = new SddDocument($("toc"), $("document"));
const projectStatus = new StatusBox($("project-status"));
const chatStatus = new StatusBox($("chat-status"));
const resultStatus = new StatusBox($("result-status"));

const guided = new GuidedInterview($("guided"), {
  onAnswer: (topic, answer) => answerGuided({ topic, answer }),
  onSkip: (topic) => answerGuided({ topic, skipped: true }),
});

let project = "";
let busy = false;
const LAST_PROJECT_KEY = "formalizeai:last-project";

const projects = new Projects($("project-list"), $("active-project"),
  (name) => openProject(name));

function setBusy(value) {
  busy = value;
  ["create", "refresh-projects", "send", "regen", "pdf", "copy-md",
   "download-md"].forEach((id) => { $(id).disabled = value; });
  $("message").disabled = value;
  guided.setDisabled(value);
}

async function run(statusBox, stage, fn) {
  if (busy) return;
  setBusy(true);
  if (stage) statusBox.progress(stage);
  try {
    await fn();
  } catch (error) {
    statusBox.error("Erro: " + error.message);
  } finally {
    statusBox.stopTimer();
    setBusy(false);
  }
}

function showResult(sdd, orch, focus = true) {
  if (!sdd && !orch) return;
  $("result").hidden = false;
  sddDocument.render(sdd || "");
  if (orch) {
    const ok = orch.status === "approved";
    const label = ok ? "aprovado"
      : orch.status === "error" ? "erro na geração" : "precisa de revisão";
    $("score").replaceChildren(el("span",
      orch.score == null ? label
        : `Score ${orch.score}/${orch.max_score} · ${label} · ciclos: ${orch.cycles ?? 1}`,
      ok ? "ok" : "warn"));
    verdict.show(orch);
  } else if (sdd) {
    $("score").replaceChildren(el("span",
      "Documento salvo deste projeto (sem veredito nesta abertura).", "muted"));
    verdict.hide();
  }
  if (focus) {
    $("result-title").focus({ preventScroll: true });
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function applyProject(data, { existed } = {}) {
  project = data.project || data.name || project;
  $("project").value = project;
  localStorage.setItem(LAST_PROJECT_KEY, project);
  const detail = `Modelo ${data.model || "padrão"} · status ` +
    `${data.status || "em_andamento"}. As ações abaixo valem para este projeto.`;
  projects.setActive(project, detail);
  guided.render(data.interview || null);
  chat.reset(data.messages || []);
  if (data.sdd_content) showResult(data.sdd_content, null, false);
  else { $("result").hidden = true; verdict.hide(); }
  if (existed) {
    projectStatus.info(
      `Projeto "${project}" já existia — aberto com histórico e ` +
      "documento salvo, nada foi apagado.");
  } else if (existed === false) {
    projectStatus.info(
      `Projeto "${project}" criado. Comece pela pergunta da entrevista abaixo.`);
  }
}

async function refreshProjects() {
  const data = await api.request("/api/projects");
  projects.render(data.projects || []);
}

async function openProject(name) {
  await run(projectStatus, "Abrindo projeto...", async () => {
    const data = await api.request(
      `/api/projects/${encodeURIComponent(name)}`);
    if (data.exists === false) {
      throw new Error(`Projeto "${name}" não existe mais. Atualize a lista.`);
    }
    applyProject({ ...data, project: name }, { existed: true });
    await refreshProjects().catch(() => {});
  });
}

$("create").addEventListener("click", () =>
  run(projectStatus, "Criando ou abrindo projeto...", async () => {
    const name = $("project").value.trim();
    const created = await api.request("/api/projects", {
      method: "POST",
      body: JSON.stringify(name ? { name } : {}),
    });
    // Abrir de verdade: histórico e SDD salvo vêm do GET do projeto.
    const data = await api.request(
      `/api/projects/${encodeURIComponent(created.project)}`);
    applyProject({ ...data, project: created.project },
      { existed: created.existed === true });
    await refreshProjects().catch(() => {});
  }));

$("refresh-projects").addEventListener("click", () =>
  run(projectStatus, "Atualizando lista de projetos...", async () => {
    await refreshProjects();
    projectStatus.info("Lista de projetos atualizada.");
  }));

$("project").addEventListener("input", () => {
  const typed = $("project").value.trim();
  if (project && typed && typed !== project) {
    projectStatus.info(
      `Você editou o nome, mas o projeto ativo continua "${project}". ` +
      "Clique em Criar / abrir para trocar.");
  }
});

async function sendMessage() {
  if (!project) throw new Error("crie ou abra um projeto primeiro");
  const message = $("message").value.trim();
  if (!message) {
    chatStatus.error("Escreva uma resposta antes de enviar.");
    $("message").focus();
    return;
  }
  chat.add("user", message);
  try {
    const data = await api.request(
      `/api/projects/${encodeURIComponent(project)}/chat`,
      { method: "POST", body: JSON.stringify({ message }) });
    $("message").value = "";
    chat.add("assistant", data.response || "(sem resposta)");
    if (data.interview) guided.render(data.interview);
    const status = generationStatus(data.orchestrator);
    if (status) chatStatus.info(status);
    else chatStatus.clear();
    showResult(data.sdd_content, data.orchestrator);
  } catch (error) {
    // Texto digitado preservado para corrigir e reenviar.
    $("message").value = message;
    throw error;
  }
}

$("send").addEventListener("click", () =>
  run(chatStatus, "Pensando (a finalização roda o pipeline completo)...",
    sendMessage));

$("message").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    if (!busy) $("send").click();
  }
});

async function answerGuided(payload) {
  await run(chatStatus, "Registrando resposta da entrevista guiada...",
    async () => {
      if (!project) throw new Error("crie ou abra um projeto primeiro");
      const data = await api.request(
        `/api/projects/${encodeURIComponent(project)}/interview/answer`,
        { method: "POST", body: JSON.stringify(payload) });
      // A fala registrada entra no histórico visível, marcada com o tema.
      chat.add("user", data.message);
      guided.render(data.interview);
      const progress = data.interview;
      chatStatus.info(progress.complete
        ? "Roteiro completo. Já dá para gerar o SDD."
        : `Registrado. Falta responder: ${progress.missing.join(", ")}.`);
      const field = document.getElementById("guided-answer");
      if (field) field.focus();
    });
}

$("regen").addEventListener("click", () =>
  run(chatStatus,
    "Gerando SDD: ciclos de correção, validação e revisão crítica...",
    async () => {
      if (!project) throw new Error("crie ou abra um projeto primeiro");
      let confirmSuggestions = false;
      let confirmIncomplete = false;
      const missing = guided.missingTitles();
      if (chat.userMessages > 0 && missing.length) {
        // Gerar cedo é permitido, com confirmação honesta do que
        // o roteiro ainda não cobriu.
        const skipped = guided.skippedTitles();
        confirmIncomplete = window.confirm(
          "A entrevista guiada ainda não cobriu: " +
          missing.join(", ") + ". Gerar agora deixa esses temas " +
          "como sugestão do arquiteto" +
          (skipped.length
            ? ` (já pulados: ${skipped.join(", ")})` : "") +
          ". Gerar mesmo assim?");
        if (!confirmIncomplete) {
          chatStatus.info(
            "Geração cancelada. Responda os temas que faltam no roteiro.");
          return;
        }
      }
      if (chat.userMessages === 0) {
        confirmSuggestions = window.confirm(
          "Você ainda não respondeu à entrevista. Gerar agora produz um " +
          "documento só com sugestões do arquiteto, sem origem nas suas " +
          "falas. Gerar mesmo assim?");
        if (!confirmSuggestions) {
          chatStatus.info(
            "Geração cancelada. Responda à pergunta inicial da entrevista.");
          $("message").focus();
          return;
        }
      }
      const data = await api.request(
        `/api/projects/${encodeURIComponent(project)}/regenerate-sdd`,
        { method: "POST",
          body: JSON.stringify({
            confirm_suggestions: confirmSuggestions,
            confirm_incomplete: confirmIncomplete,
          }) });
      chatStatus.info(generationStatus(data));
      if (data.interview) guided.render(data.interview);
      showResult(data.sdd_content, data);
    }));

$("pdf").addEventListener("click", () =>
  run(resultStatus, "Gerando PDF...", async () => {
    if (!project) throw new Error("crie ou abra um projeto primeiro");
    const blob = await api.downloadPdf(project);
    download(URL.createObjectURL(blob), project + "_SDD.pdf");
    resultStatus.info("PDF baixado.");
  }));

$("copy-md").addEventListener("click", () =>
  run(resultStatus, null, async () => {
    if (!sddDocument.markdown) throw new Error("nenhum documento para copiar");
    await navigator.clipboard.writeText(sddDocument.markdown);
    resultStatus.info("Markdown copiado.");
  }));

$("download-md").addEventListener("click", () =>
  run(resultStatus, null, async () => {
    if (!sddDocument.markdown) throw new Error("nenhum documento para baixar");
    const blob = new Blob([sddDocument.markdown],
      { type: "text/markdown;charset=utf-8" });
    download(URL.createObjectURL(blob), (project || "sdd") + "_SDD.md");
    resultStatus.info("Markdown baixado.");
  }));

function download(url, filename) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Recarregar restaura o último projeto aberto (nome na sessão local;
// a chave de API continua só no campo, nunca persistida).
(async () => {
  chat.reset([]);
  const last = localStorage.getItem(LAST_PROJECT_KEY);
  try {
    await refreshProjects();
  } catch (error) {
    projectStatus.error(
      "Não consegui listar os projetos: " + error.message +
      " Informe a X-Api-Key e clique em Atualizar lista.");
    return;
  }
  if (last) await openProject(last);
})();

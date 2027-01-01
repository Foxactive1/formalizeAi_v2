// Cliente da API: chave só na sessão (campo password), erro legível
// com a mensagem do servidor e timeout para nada travar para sempre.
export class Api {
  constructor(keyInput) {
    this.keyInput = keyInput;
  }

  headers(json = true) {
    const h = {};
    if (json) h["Content-Type"] = "application/json";
    const key = this.keyInput.value.trim();
    if (key) h["X-Api-Key"] = key;
    return h;
  }

  async request(path, options = {}, timeoutMs = 180000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response;
    try {
      response = await fetch(path, {
        ...options,
        headers: { ...this.headers(options.body !== undefined), ...(options.headers || {}) },
        signal: controller.signal,
      });
    } catch (error) {
      if (error.name === "AbortError") {
        throw new Error("A requisição demorou demais e foi interrompida. Tente de novo.");
      }
      throw new Error("Falha de rede: " + error.message);
    } finally {
      clearTimeout(timer);
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const err = new Error(data.error || `Erro HTTP ${response.status}`);
      err.status = response.status;
      err.code = data.code;
      err.data = data;
      throw err;
    }
    return data;
  }

  async downloadPdf(project) {
    const response = await fetch(
      `/api/projects/${encodeURIComponent(project)}/sdd/pdf`,
      { headers: this.headers(false) });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error ||
        `Não foi possível baixar o PDF (HTTP ${response.status}). ` +
        "Gere o SDD antes ou verifique a chave.");
    }
    return response.blob();
  }
}

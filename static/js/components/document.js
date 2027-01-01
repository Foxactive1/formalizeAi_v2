import { el, slugify } from "../dom.js";

// Renderizador de Markdown seguro, sem dependência: títulos, tabelas,
// listas, código, citações e ênfase viram nós via createElement e
// textContent. Nada do documento vira HTML executável. Mermaid fica
// como bloco rotulado honesto (código do diagrama), sem CDN pesada.
function inline(parent, text) {
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > last) {
      parent.appendChild(document.createTextNode(text.slice(last, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**")) {
      parent.appendChild(el("strong", token.slice(2, -2)));
    } else if (token.startsWith("`")) {
      parent.appendChild(el("code", token.slice(1, -1)));
    } else if (token.startsWith("[")) {
      const [, label, url] = token.match(/\[([^\]]+)\]\(([^)\s]+)\)/);
      if (/^https?:\/\//i.test(url)) {
        const a = el("a", label);
        a.href = url;
        a.rel = "noopener noreferrer";
        parent.appendChild(a);
      } else {
        parent.appendChild(document.createTextNode(label));
      }
    } else {
      parent.appendChild(el("em", token.slice(1, -1)));
    }
    last = match.index + token.length;
  }
  if (last < text.length) {
    parent.appendChild(document.createTextNode(text.slice(last)));
  }
  return parent;
}

function splitRow(line) {
  return line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
}

const isTableSeparator = (line) =>
  /^\|?[\s:|-]+\|?$/.test(line.trim()) && line.includes("-");

export class SddDocument {
  constructor(tocEl, docEl) {
    this.tocEl = tocEl;
    this.docEl = docEl;
    this.markdown = "";
  }

  render(markdown) {
    this.markdown = markdown || "";
    const lines = this.markdown.split(/\r?\n/);
    const nodes = [];
    const toc = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();
      if (!trimmed) { i += 1; continue; }

      const fence = trimmed.match(/^```(\w*)/);
      if (fence) {
        const lang = fence[1] || "";
        const code = [];
        i += 1;
        while (i < lines.length && !lines[i].trim().startsWith("```")) {
          code.push(lines[i]); i += 1;
        }
        i += 1;
        const pre = document.createElement("pre");
        pre.appendChild(el("code", code.join("\n")));
        if (lang === "mermaid") {
          const figure = el("figure", "", "diagram");
          figure.appendChild(el("figcaption",
            "Diagrama Mermaid (código-fonte; o PDF renderiza o desenho)"));
          figure.appendChild(pre);
          nodes.push(figure);
        } else {
          nodes.push(pre);
        }
        continue;
      }

      const heading = trimmed.match(/^(#{1,4})\s+(.*)$/);
      if (heading) {
        const level = heading[1].length;
        const text = heading[2].replace(/\*\*/g, "");
        const node = el("h" + level, text);
        node.id = "sdd-" + slugify(text);
        if (level === 2) toc.push({ id: node.id, text });
        nodes.push(node);
        i += 1;
        continue;
      }

      if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
        nodes.push(document.createElement("hr"));
        i += 1;
        continue;
      }

      if (trimmed.startsWith("|") && i + 1 < lines.length &&
          isTableSeparator(lines[i + 1])) {
        const table = document.createElement("table");
        const thead = document.createElement("thead");
        const headRow = document.createElement("tr");
        splitRow(line).forEach((cell) =>
          headRow.appendChild(inline(el("th"), cell)));
        thead.appendChild(headRow);
        table.appendChild(thead);
        const tbody = document.createElement("tbody");
        i += 2;
        while (i < lines.length && lines[i].trim().startsWith("|")) {
          const row = document.createElement("tr");
          splitRow(lines[i]).forEach((cell) =>
            row.appendChild(inline(el("td"), cell)));
          tbody.appendChild(row);
          i += 1;
        }
        table.appendChild(tbody);
        nodes.push(table);
        continue;
      }

      if (/^[-*]\s+/.test(trimmed) || /^\d+[.)]\s+/.test(trimmed)) {
        const ordered = /^\d+[.)]\s+/.test(trimmed);
        const listEl = document.createElement(ordered ? "ol" : "ul");
        while (i < lines.length &&
               (ordered ? /^\d+[.)]\s+/ : /^[-*]\s+/).test(lines[i].trim())) {
          const item = lines[i].trim().replace(/^([-*]|\d+[.)])\s+/, "");
          listEl.appendChild(inline(el("li"), item));
          i += 1;
        }
        nodes.push(listEl);
        continue;
      }

      if (trimmed.startsWith(">")) {
        const quote = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          quote.push(lines[i].trim().replace(/^>\s?/, ""));
          i += 1;
        }
        nodes.push(inline(el("blockquote"), quote.join(" ")));
        continue;
      }

      const paragraph = [trimmed];
      i += 1;
      while (i < lines.length && lines[i].trim() &&
             !/^(#{1,4}\s|```|[-*]\s|\d+[.)]\s|>|\|)/.test(lines[i].trim())) {
        paragraph.push(lines[i].trim());
        i += 1;
      }
      nodes.push(inline(el("p"), paragraph.join(" ")));
    }

    this.docEl.replaceChildren(...nodes);
    this.renderToc(toc);
  }

  renderToc(toc) {
    this.tocEl.replaceChildren();
    this.tocEl.hidden = toc.length === 0;
    if (!toc.length) return;
    this.tocEl.appendChild(el("strong", "Índice do documento"));
    const ol = document.createElement("ol");
    toc.forEach(({ id, text }) => {
      const li = document.createElement("li");
      const a = el("a", text);
      a.href = "#" + id;
      li.appendChild(a);
      ol.appendChild(li);
    });
    this.tocEl.appendChild(ol);
  }
}

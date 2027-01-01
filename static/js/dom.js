// Helpers de DOM: tudo via createElement/textContent, sem HTML injetado.
// Conteúdo do modelo nunca vira HTML executável.
export function el(tag, text = "", className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

export function list(items, emptyText) {
  if (!items.length) return el("p", emptyText, "muted");
  const ul = document.createElement("ul");
  items.forEach((item) => ul.appendChild(el("li", item)));
  return ul;
}

export function slugify(text) {
  return text
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

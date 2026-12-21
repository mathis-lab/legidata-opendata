// HTML publié par les sources (dispositif, exposé des motifs) : on n'en garde que les balises
// de mise en forme, sans attributs, avant de l'insérer dans la page.

const GARDEES = new Set([
  "P", "BR", "SUP", "SUB", "EM", "I", "STRONG", "B", "U", "UL", "OL", "LI", "BLOCKQUOTE",
  "TABLE", "THEAD", "TBODY", "TR", "TD", "TH",
]);
const ATTRIBUTS = new Set(["colspan", "rowspan"]);

function nettoyer(n: Node, doc: Document): Node[] {
  if (n.nodeType === Node.TEXT_NODE) return [doc.createTextNode(n.textContent ?? "")];
  if (n.nodeType !== Node.ELEMENT_NODE) return [];
  const el = n as Element;
  if (el.tagName === "SCRIPT" || el.tagName === "STYLE") return [];
  const enfants = [...el.childNodes].flatMap((c) => nettoyer(c, doc));
  if (!GARDEES.has(el.tagName)) return enfants;
  const copie = doc.createElement(el.tagName);
  for (const a of el.attributes) if (ATTRIBUTS.has(a.name)) copie.setAttribute(a.name, a.value);
  copie.append(...enfants);
  return [copie];
}

export function htmlSur(source: string): string {
  // Certaines sources échappent les entités deux fois (&amp;#x00C0;) : un premier passage les
  // ramène à du HTML ordinaire.
  const decode = source.replace(/&amp;(#x?[0-9a-f]+|[a-z]+);/gi, "&$1;");
  const doc = new DOMParser().parseFromString(decode, "text/html");
  const sortie = document.createElement("div");
  sortie.append(...[...doc.body.childNodes].flatMap((c) => nettoyer(c, document)));
  return sortie.innerHTML;
}

export function texte(html: string | null): string {
  if (!html) return "";
  return new DOMParser().parseFromString(html, "text/html").body.textContent?.replace(/\s+/g, " ").trim() ?? "";
}

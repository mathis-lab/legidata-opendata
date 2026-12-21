// Différence mot à mot entre le texte retiré et le texte ajouté par un amendement (plus
// longue sous-suite commune sur les mots et la ponctuation, comme git diff --word-diff).

export type Morceau = { type: "=" | "-" | "+"; texte: string };

const MAX = 400; // au-delà, pas de diff fin : tout retiré, tout ajouté

export function diffMots(avant: string, apres: string): Morceau[] {
  const a = avant.split(/(\s+|[.,;:!?()«»])/).filter(Boolean);
  const b = apres.split(/(\s+|[.,;:!?()«»])/).filter(Boolean);
  if (a.length * b.length > MAX * MAX) return [{ type: "-", texte: avant }, { type: "+", texte: apres }];
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const out: Morceau[] = [];
  const pousser = (type: Morceau["type"], t: string) => {
    const dernier = out[out.length - 1];
    if (dernier?.type === type) dernier.texte += t;
    else out.push({ type, texte: t });
  };
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      pousser("=", a[i]);
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) pousser("-", a[i++]);
    else pousser("+", b[j++]);
  }
  while (i < a.length) pousser("-", a[i++]);
  while (j < b.length) pousser("+", b[j++]);
  return out;
}

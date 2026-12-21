const nf = new Intl.NumberFormat("fr-FR");
const df = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeZone: "UTC" });
const dtf = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" });

export const num = (v: number) => nf.format(v);

/** Date ISO (AAAA-MM-JJ) lue en UTC, pour ne pas glisser d'un jour selon le fuseau. */
export const parseDay = (v: string) => new Date(`${v.slice(0, 10)}T00:00:00Z`);

export const day = (v: string | null | undefined) =>
  v ? df.format(parseDay(v)) : "—";

export const dateTime = (v: string | null | undefined) => (v ? dtf.format(new Date(v)) : "jamais");

export const year = (v: string) => v.slice(0, 4);

// Couleur de chaque statut de dossier (classe CSS .statut-<clé>).
export const STATUTS = [
  "promulgué",
  "adopté",
  "en cours",
  "rejeté",
  "retiré",
  "caduc",
  "fusionné",
  "inconnu",
] as const;

// Libellé des natures de dossier, au pluriel pour les filtres.
export const NATURES = { loi: "Lois", "résolution": "Résolutions", autre: "Contrôle et autres" } as const;

export const statutClass = (s: string) =>
  `statut statut-${s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, "-")}`;

export const legifranceJorf = (id: string) => `https://www.legifrance.gouv.fr/jorf/id/${id}`;
export const legifranceLoda = (id: string) => `https://www.legifrance.gouv.fr/loda/id/${id}`;
export const senatDossier = (signet: string) => `https://www.senat.fr/dossier-legislatif/${signet}.html`;

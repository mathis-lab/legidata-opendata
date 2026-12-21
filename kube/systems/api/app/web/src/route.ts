import { useEffect, useState } from "preact/hooks";
import { TAILLES } from "./Pager";

// Routage par le chemin (History API) : / (accueil et recherche, ?q=&statut=&nature=&page=), /dossier/<id>
// (?assemblee=&sort=&groupe=&division=&q=&tri=&page=&par= pour la liste des amendements)
// /amendement/<id> et /scrutin/<id>. Le serveur renvoie index.html sur ces chemins (app.py), et les
// filtres survivent au retour arrière. Les anciens liens en #/… sont réécrits au chargement.

export type FiltresAmendements = {
  assemblee: string;
  sort: string;
  groupe: string;
  division: string;
  q: string;
  tri: string;
  page: number;
  par: number;
};

export const SANS_FILTRE: FiltresAmendements = {
  assemblee: "",
  sort: "",
  groupe: "",
  division: "",
  q: "",
  tri: "ordre",
  page: 1,
  par: TAILLES[0],
};

export type Route =
  | { page: "accueil"; q: string; statut: string; nature: string; num: number }
  | { page: "dossier"; id: string; f: FiltresAmendements }
  | { page: "amendement"; id: string }
  | { page: "scrutin"; id: string };

export function parse(url: string): Route {
  const [path, query = ""] = url.split("?");
  const p = new URLSearchParams(query);
  const d = path.match(/^\/dossier\/(.+)$/);
  if (d) {
    const f = { ...SANS_FILTRE };
    for (const k of ["assemblee", "sort", "groupe", "division", "q", "tri"] as const) f[k] = p.get(k) ?? f[k];
    f.page = Number(p.get("page")) || 1;
    f.par = Number(p.get("par")) || SANS_FILTRE.par;
    return { page: "dossier", id: decodeURIComponent(d[1]), f };
  }
  const a = path.match(/^\/amendement\/(.+)$/);
  if (a) return { page: "amendement", id: decodeURIComponent(a[1]) };
  const s = path.match(/^\/scrutin\/(.+)$/);
  if (s) return { page: "scrutin", id: decodeURIComponent(s[1]) };
  return {
    page: "accueil",
    q: p.get("q") ?? "",
    statut: p.get("statut") ?? "",
    nature: p.get("nature") ?? "",
    num: Number(p.get("page")) || 1,
  };
}

export function href(r: Route): string {
  const p = new URLSearchParams();
  if (r.page === "amendement") return `/amendement/${encodeURIComponent(r.id)}`;
  if (r.page === "scrutin") return `/scrutin/${encodeURIComponent(r.id)}`;
  if (r.page === "dossier") {
    for (const [k, v] of Object.entries(r.f)) {
      if (v !== SANS_FILTRE[k as keyof FiltresAmendements]) p.set(k, String(v));
    }
    const s = p.toString();
    return `/dossier/${encodeURIComponent(r.id)}${s ? `?${s}` : ""}`;
  }
  if (r.q) p.set("q", r.q);
  if (r.statut) p.set("statut", r.statut);
  if (r.nature) p.set("nature", r.nature);
  if (r.num > 1) p.set("page", String(r.num));
  const s = p.toString();
  return s ? `/?${s}` : "/";
}

export const dossierHref = (id: string, f: Partial<FiltresAmendements> = {}) =>
  href({ page: "dossier", id, f: { ...SANS_FILTRE, ...f } });
export const amendementHref = (id: string) => href({ page: "amendement", id });
export const scrutinHref = (id: string) => href({ page: "scrutin", id });

const courante = () => location.pathname + location.search;

// Ancien lien #/dossier/… : même chemin sans le #, sans nouvelle entrée d'historique.
if (location.hash.startsWith("#/")) history.replaceState(null, "", location.hash.slice(1));

const NAVIGATION = "legidata:navigation";

export function naviguer(url: string) {
  history.pushState(null, "", url);
  window.dispatchEvent(new Event(NAVIGATION));
}

// Les liens internes (<a href="/dossier/…">) changent de page sans recharger ; /api/… (docs, JSON),
// les liens externes, les clics avec modificateur et les target="_blank" restent au navigateur.
function clic(e: MouseEvent) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = (e.target as Element | null)?.closest?.("a");
  if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
  const url = new URL(a.href, location.href);
  if (url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.preventDefault();
  if (url.pathname + url.search !== courante()) naviguer(url.pathname + url.search);
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(courante()));
  useEffect(() => {
    let precedent = location.pathname;
    const on = () => {
      setRoute(parse(courante()));
      // Changer de page remonte en haut ; changer un filtre de la même page non.
      if (location.pathname !== precedent) window.scrollTo(0, 0);
      precedent = location.pathname;
    };
    window.addEventListener("popstate", on);
    window.addEventListener(NAVIGATION, on);
    document.addEventListener("click", clic);
    return () => {
      window.removeEventListener("popstate", on);
      window.removeEventListener(NAVIGATION, on);
      document.removeEventListener("click", clic);
    };
  }, []);
  return route;
}

import { sortClass, TableAmendements } from "./AmendementPage";
import { url, useFetch } from "./api";
import { type Barre, Barres, Colonnes, type Colonne, Legende } from "./Charts";
import { num } from "./format";
import { Pager, ParPage } from "./Pager";
import { type FiltresAmendements, href, naviguer, SANS_FILTRE } from "./route";
import type { Amendement, Page, StatsAmendements } from "./types";

// Amendements d'un dossier : chiffres et graphiques (groupes, articles, auteurs, dépôts dans
// le temps), filtres gardés dans l'URL, liste paginée. Un clic sur une barre filtre la liste.

const SANS = "—"; // valeur absente (sort, groupe, article) côté API
const TRIS: [string, string][] = [
  ["ordre", "Numéro"],
  ["date", "Dépôt (ancien d'abord)"],
  ["date_desc", "Dépôt (récent d'abord)"],
];
const moisFmt = new Intl.DateTimeFormat("fr-FR", { month: "short", year: "2-digit", timeZone: "UTC" });
const jourFmt = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });

export function Amendements({ id, total, f }: { id: string; total: number; f: FiltresAmendements }) {
  const go = (patch: Partial<FiltresAmendements>) => {
    naviguer(href({ page: "dossier", id, f: { ...f, page: 1, ...patch } }));
  };
  const base = `/api/dossiers/${encodeURIComponent(id)}/amendements`;
  const stats = useFetch<StatsAmendements>(total > 0 ? url(`${base}/stats`, { assemblee: f.assemblee }) : null);
  const list = useFetch<Page<Amendement>>(
    total > 0
      ? url(base, {
          assemblee: f.assemblee,
          sort: f.sort,
          groupe: f.groupe,
          division: f.division,
          q: f.q,
          tri: f.tri,
          limit: f.par,
          offset: (f.page - 1) * f.par,
        })
      : null,
  );

  if (total === 0)
    return (
      <section class="card">
        <header>
          <h2>Amendements</h2>
        </header>
        <p class="empty">Aucun amendement relié à ce dossier.</p>
      </section>
    );

  const s = stats.data;
  const filtres = (["sort", "groupe", "division", "q"] as const).filter((k) => f[k]);
  return (
    <section class="card" id="amendements">
      <header>
        <h2>Amendements</h2>
        <span class="muted small">{num(total)} au total</span>
      </header>

      <div class="seg" role="group" aria-label="Assemblée">
        {["", "AN", "Sénat"].map((a) => (
          <button key={a} aria-pressed={f.assemblee === a} onClick={() => go({ assemblee: a, sort: "", groupe: "", division: "" })}>
            {a || "Les deux assemblées"}
          </button>
        ))}
      </div>

      {stats.error && <p class="err">Statistiques indisponibles : {stats.error}</p>}
      {s && <Statistiques s={s} f={f} go={go} />}

      <form
        class="filtres"
        onSubmit={(e) => {
          e.preventDefault();
          go({ q: String(new FormData(e.currentTarget).get("q") ?? "").trim() });
        }}
      >
        <input name="q" type="search" key={f.q} defaultValue={f.q} placeholder="Numéro, auteur, article…" aria-label="Chercher un amendement" />
        {s && (
          <>
            <select aria-label="Article" value={f.division} onChange={(e) => go({ division: e.currentTarget.value })}>
              <option value="">Tous les articles</option>
              {[...s.divisions]
                .sort((a, b) => (a.premier ?? 1e9) - (b.premier ?? 1e9))
                .map((d) => (
                  <option key={d.division ?? SANS} value={d.division ?? SANS}>
                    {d.division ?? "Sans article"} ({num(d.n)})
                  </option>
                ))}
            </select>
            <select aria-label="Groupe" value={f.groupe} onChange={(e) => go({ groupe: e.currentTarget.value })}>
              <option value="">Tous les groupes</option>
              {s.groupes.map((g) => (
                <option key={`${g.assemblee}${g.groupe}`} value={g.groupe ?? SANS}>
                  {g.groupe ?? "Sans groupe"} · {g.assemblee} ({num(g.n)})
                </option>
              ))}
            </select>
          </>
        )}
        <select aria-label="Tri" value={f.tri} onChange={(e) => go({ tri: e.currentTarget.value })}>
          {TRIS.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <ParPage par={f.par} onPar={(n) => go({ par: n })} />
      </form>

      {filtres.length > 0 && (
        <p class="actifs small">
          {filtres.map((k) => (
            <button key={k} class="puce" onClick={() => go({ [k]: "" })} aria-label={`Retirer le filtre ${f[k]}`}>
              {f[k] === SANS ? "non renseigné" : f[k]} ×
            </button>
          ))}
          <button class="link" onClick={() => go({ ...SANS_FILTRE, assemblee: f.assemblee, tri: f.tri, par: f.par })}>
            tout effacer
          </button>
        </p>
      )}

      {list.error && <p class="err">{list.error}</p>}
      {list.data && (
        <div aria-busy={list.loading} class={list.loading ? "charge" : ""}>
          <p class="muted small">
            {num(list.data.total)} amendement{list.data.total > 1 ? "s" : ""}
            {list.data.total > f.par &&
              ` · ${num((f.page - 1) * f.par + 1)}–${num(Math.min(f.page * f.par, list.data.total))}`}
          </p>
          {list.data.items.length === 0 ? <p class="empty">Aucun amendement ne correspond.</p> : <TableAmendements items={list.data.items} />}
          <Pager page={f.page} pages={Math.ceil(list.data.total / f.par)} onPage={(n) => go({ page: n })} />
        </div>
      )}
    </section>
  );
}

function Statistiques({ s, f, go }: { s: StatsAmendements; f: FiltresAmendements; go: (p: Partial<FiltresAmendements>) => void }) {
  const assemblees = [...new Set(s.groupes.map((g) => g.assemblee))].sort();
  const deux = assemblees.length > 1;
  const pct = s.total ? Math.round((100 * s.adoptes) / s.total) : 0;

  const groupes: Barre[] = s.groupes.slice(0, 12).map((g) => ({
    cle: g.groupe ?? SANS,
    label: g.groupe ?? "Sans groupe",
    detail: deux ? g.assemblee : undefined,
    n: g.n,
    adoptes: g.adoptes,
    assemblee: g.assemblee,
  }));
  const divisions: Barre[] = s.divisions.slice(0, 12).map((d) => ({
    cle: d.division ?? SANS,
    label: d.division ?? "Sans article",
    n: d.n,
    adoptes: d.adoptes,
    assemblee: f.assemblee,
  }));
  const auteurs: Barre[] = s.auteurs.slice(0, 10).map((a) => ({
    cle: a.auteur ?? "",
    label: a.auteur ?? "",
    detail: a.groupe ? `(${a.groupe})` : undefined,
    n: a.n,
    adoptes: a.adoptes,
    assemblee: a.assemblee,
  }));

  return (
    <>
      <div class="kpis petits">
        <div class="kpi">
          <span class="label">Déposés</span>
          <span class="value">{num(s.total)}</span>
        </div>
        <div class="kpi">
          <span class="label">Adoptés</span>
          <span class="value">
            {num(s.adoptes)} <span class="muted unite">{pct} %</span>
          </span>
        </div>
        {assemblees.map((a) => {
          const n = s.groupes.filter((g) => g.assemblee === a).reduce((t, g) => t + g.n, 0);
          return (
            <div class="kpi" key={a}>
              <span class="label">{a}</span>
              <span class="value">{num(n)}</span>
            </div>
          );
        })}
      </div>

      <Sorts s={s} f={f} go={go} />

      <div class="graphes">
        <figure>
          <figcaption>Par groupe politique</figcaption>
          <Barres items={groupes} actif={f.groupe} onChoisir={(b) => go({ groupe: f.groupe === b.cle ? "" : b.cle })} />
        </figure>
        <figure>
          <figcaption>Articles les plus amendés</figcaption>
          <Barres items={divisions} actif={f.division} onChoisir={(b) => go({ division: f.division === b.cle ? "" : b.cle })} />
        </figure>
        <figure>
          <figcaption>Dépôts dans le temps</figcaption>
          <Colonnes colonnes={periodes(s)} assemblees={assemblees} />
          {deux && <Legende assemblees={assemblees} />}
        </figure>
        <figure>
          <figcaption>Auteurs les plus actifs</figcaption>
          <Barres items={auteurs} onChoisir={(b) => go({ q: b.cle })} />
        </figure>
      </div>
      <p class="muted small">Longueur de barre : amendements déposés ; partie pleine et pourcentage : adoptés.</p>
    </>
  );
}

function Sorts({ s, f, go }: { s: StatsAmendements; f: FiltresAmendements; go: (p: Partial<FiltresAmendements>) => void }) {
  const parSort = new Map<string, number>();
  for (const x of s.sorts) parSort.set(x.sort ?? SANS, (parSort.get(x.sort ?? SANS) ?? 0) + x.n);
  const sorts = [...parSort].sort((a, b) => b[1] - a[1]);
  return (
    <div class="sorts">
      <strong>Sort</strong>
      <div class="stack" aria-hidden="true">
        {sorts.map(([sort, n]) => (
          <span key={sort} class={`${sortClass(sort === SANS ? null : sort)} part`} style={{ flexGrow: n }} title={`${sort} : ${num(n)}`} />
        ))}
      </div>
      <div class="chips">
        {sorts.map(([sort, n]) => (
          <button key={sort} aria-pressed={f.sort === sort} onClick={() => go({ sort: f.sort === sort ? "" : sort })}>
            <span class={sortClass(sort === SANS ? null : sort)}>{sort === SANS ? "sans sort" : sort}</span>
            <span class="muted">{num(n)}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/** Semaines de dépôt, regroupées par mois quand elles couvrent plus d'un an. */
function periodes(s: StatsAmendements): Colonne[] {
  if (s.semaines.length === 0) return [];
  const debut = Date.parse(s.semaines[0].semaine);
  const fin = Date.parse(s.semaines[s.semaines.length - 1].semaine);
  const parMois = fin - debut > 400 * 86_400_000;
  const cols = new Map<string, Colonne>();
  for (const w of s.semaines) {
    const cle = parMois ? w.semaine.slice(0, 7) : w.semaine;
    const d = new Date(`${parMois ? `${cle}-01` : cle}T00:00:00Z`);
    const col = cols.get(cle) ?? { cle, label: (parMois ? moisFmt : jourFmt).format(d), valeurs: {} };
    col.valeurs[w.assemblee] = (col.valeurs[w.assemblee] ?? 0) + w.n;
    cols.set(cle, col);
  }
  return [...cols.values()];
}

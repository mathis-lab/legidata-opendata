import { useEffect, useState } from "preact/hooks";
import { url, useFetch } from "./api";
import { Colonnes, Legende } from "./Charts";
import { dateTime, day, NATURES, num, statutClass } from "./format";
import { Pager } from "./Pager";
import { dossierHref, href, naviguer, type Route } from "./route";
import type { DossierResume, ImportStatus, Nature, Page, Stats } from "./types";

const PAR_PAGE = 20;

type Props = { route: Extract<Route, { page: "accueil" }> };

export function Accueil({ route }: Props) {
  const { q, statut, nature, num: page } = route;
  const stats = useFetch<Stats>("/api/stats");
  const results = useFetch<Page<DossierResume>>(
    url("/api/dossiers", { q, statut, nature, limit: PAR_PAGE, offset: (page - 1) * PAR_PAGE }),
  );
  const go = (r: Partial<Props["route"]>) => {
    naviguer(href({ ...route, num: 1, ...r }));
  };

  return (
    <>
      <SearchForm q={q} onSearch={(v) => go({ q: v })} />

      {stats.loading && !stats.data && <StatsSquelette />}
      {stats.data && (
        <section class="kpis">
          <Kpi label="Dossiers" value={stats.data.dossiers} />
          <Kpi label="Lois publiées au JO" value={stats.data.lois} />
          <Kpi label="Amendements" value={stats.data.amendements} />
        </section>
      )}
      {stats.error && <p class="err">Statistiques indisponibles : {stats.error}</p>}
      {stats.data && stats.data.amendements_par_annee.length > 0 && <ParAnnee s={stats.data} />}

      {stats.data && (
        <nav class="chips" aria-label="Filtrer par nature">
          <button aria-pressed={!nature} onClick={() => go({ nature: "" })}>
            Tous les textes
          </button>
          {(Object.keys(NATURES) as Nature[]).flatMap((k) => stats.data!.natures.filter((n) => n.nature === k)).map((n) => (
            <button key={n.nature} aria-pressed={nature === n.nature} onClick={() => go({ nature: n.nature })}>
              {NATURES[n.nature]}
              <span class="muted">{num(n.n)}</span>
            </button>
          ))}
        </nav>
      )}
      {stats.data && (
        <nav class="chips" aria-label="Filtrer par statut">
          <button aria-pressed={!statut} onClick={() => go({ statut: "" })}>
            Tous
          </button>
          {stats.data.statuts.map((s) => (
            <button key={s.statut} aria-pressed={statut === s.statut} onClick={() => go({ statut: s.statut })}>
              <span class={statutClass(s.statut)}>{s.statut}</span>
              <span class="muted">{num(s.n)}</span>
            </button>
          ))}
        </nav>
      )}

      <section class="card">
        <header>
          <h2>{q || statut || nature ? "Résultats" : "Dossiers les plus récents"}</h2>
          {results.data && <span class="muted small">{num(results.data.total)} dossiers</span>}
        </header>
        {results.error && <p class="err">Recherche indisponible : {results.error}</p>}
        {results.loading && !results.data && <ResultatsSquelette />}
        {results.data && results.data.items.length === 0 && <p class="empty">Aucun dossier ne correspond.</p>}
        {results.data && (
          <ul class="results" aria-busy={results.loading}>
            {results.data.items.map((d) => (
              <ResultRow key={d.dossier_id} d={d} />
            ))}
          </ul>
        )}
        {results.data && (
          <Pager
            page={page}
            pages={Math.ceil(results.data.total / PAR_PAGE)}
            onPage={(n) => naviguer(href({ ...route, num: n }))}
          />
        )}
      </section>

      <Imports />
    </>
  );
}

function SearchForm({ q, onSearch }: { q: string; onSearch: (q: string) => void }) {
  const [value, setValue] = useState(q);
  useEffect(() => setValue(q), [q]);
  return (
    <form
      class="search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        onSearch(value.trim());
      }}
    >
      <input
        type="search"
        value={value}
        onInput={(e) => setValue(e.currentTarget.value)}
        placeholder="Titre, mot-clé, numéro de loi (2025-732), dossier (ppl24-026)…"
        aria-label="Rechercher un dossier"
      />
      <button type="submit">Rechercher</button>
    </form>
  );
}

function ParAnnee({ s }: { s: Stats }) {
  const cols = new Map<number, { cle: string; label: string; valeurs: Record<string, number> }>();
  for (const a of s.amendements_par_annee) {
    const c = cols.get(a.annee) ?? { cle: String(a.annee), label: String(a.annee), valeurs: {} };
    c.valeurs[a.assemblee] = a.n;
    cols.set(a.annee, c);
  }
  const assemblees = [...new Set(s.amendements_par_annee.map((a) => a.assemblee))].sort();
  const adoptes = s.amendements_par_annee.reduce((t, a) => t + a.adoptes, 0);
  const total = s.amendements_par_annee.reduce((t, a) => t + a.n, 0);
  return (
    <section class="card">
      <header>
        <h2>Amendements déposés par année</h2>
        <span class="muted small">
          {num(adoptes)} adoptés sur {num(total)} ({total ? Math.round((100 * adoptes) / total) : 0} %)
        </span>
      </header>
      <Colonnes colonnes={[...cols.values()].sort((a, b) => a.cle.localeCompare(b.cle))} assemblees={assemblees} />
      <Legende assemblees={assemblees} />
    </section>
  );
}

/** Places des KPI, du graphique et des filtres pendant le chargement : la page ne saute pas. */
function StatsSquelette() {
  return (
    <div class="squelette" aria-busy="true" aria-label="Chargement des statistiques">
      <section class="kpis">
        {["Dossiers", "Lois publiées au JO", "Amendements"].map((label) => (
          <div key={label} class="kpi">
            <span class="label">{label}</span>
            <span class="value">
              <span class="os" style={{ width: "6ch" }} />
            </span>
          </div>
        ))}
      </section>
      <section class="card">
        <header>
          <h2>Amendements déposés par année</h2>
        </header>
        <div class="os graphe" />
      </section>
      <nav class="chips">
        {[5, 7, 6, 8, 6].map((w, i) => (
          <span key={i} class="os chip" style={{ width: `${w}em` }} />
        ))}
      </nav>
    </div>
  );
}

function ResultatsSquelette() {
  return (
    <ul class="results squelette" aria-busy="true" aria-label="Chargement des dossiers">
      {[80, 65, 90, 70, 75].map((w, i) => (
        <li key={i}>
          <span class="os ligne" style={{ width: `${w}%` }} />
          <span class="os ligne petite" style={{ width: "35%" }} />
        </li>
      ))}
    </ul>
  );
}

function Kpi({ label, value }: { label: string; value: number }) {
  return (
    <div class="kpi">
      <span class="label">{label}</span>
      <span class="value">{num(value)}</span>
    </div>
  );
}

function ResultRow({ d }: { d: DossierResume }) {
  const quand = d.date_promulgation ?? d.date_derniere_etape ?? d.date_debut;
  return (
    <li>
      <a href={dossierHref(d.dossier_id)}>
        <span class="title">{d.titre ?? d.dossier_id}</span>
        <span class="meta">
          <span class={statutClass(d.statut)}>{d.statut}</span>
          {d.loi_numero && <span>Loi n° {d.loi_numero}</span>}
          {d.type && <span>{d.type}</span>}
          {d.legislature && <span>{d.legislature}e législature</span>}
          {quand && <span>{day(quand)}</span>}
        </span>
      </a>
    </li>
  );
}

function Imports() {
  const imports = useFetch<ImportStatus[]>("/api/imports");
  if (!imports.data || imports.data.length === 0) return null;
  return (
    <details class="card imports">
      <summary>Fraîcheur des sources</summary>
      <table>
        <thead>
          <tr>
            <th>Source</th>
            <th>Dernier import réussi</th>
            <th>Échecs</th>
          </tr>
        </thead>
        <tbody>
          {imports.data.map((i) => (
            <tr key={i.source}>
              <td class="mono">{i.source}</td>
              <td>{dateTime(i.last_success_at)}</td>
              <td>{i.failed_runs}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

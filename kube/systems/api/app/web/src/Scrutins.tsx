import { useState } from "preact/hooks";
import { sortClass } from "./AmendementPage";
import { url, useFetch } from "./api";
import { day, num } from "./format";
import { Pager, ParPage, TAILLES } from "./Pager";
import { scrutinHref } from "./route";
import type { CompteScrutins, ObjetScrutin, Page, ScrutinResume } from "./types";

const OBJETS: { cle: ObjetScrutin | ""; lib: string }[] = [
  { cle: "", lib: "Tous" },
  { cle: "ensemble", lib: "Ensemble du texte" },
  { cle: "article", lib: "Articles" },
  { cle: "amendement", lib: "Amendements" },
  { cle: "motion", lib: "Motions" },
  { cle: "autre", lib: "Autres" },
];

/** Scrutins publics d'un dossier, filtrables par assemblée et par objet, paginés côté API (un
 *  dossier en compte parfois des milliers). Les votes à main levée n'en ont pas. */
export function Scrutins({ id, comptes }: { id: string; comptes: CompteScrutins[] }) {
  const [assemblee, setAssemblee] = useState("");
  const [objet, setObjet] = useState<ObjetScrutin | "">("");
  const [page, setPage] = useState(1);
  const [par, setPar] = useState(TAILLES[0]);
  const total = comptes.reduce((t, c) => t + c.n, 0);
  const dans = comptes.filter((c) => !assemblee || c.assemblee === assemblee);
  const assemblees = [...new Set(comptes.map((c) => c.assemblee))];
  const presents = OBJETS.filter((o) => o.cle === "" || dans.some((c) => c.objet_type === o.cle));
  const n = (cle: ObjetScrutin | "") => dans.filter((c) => !cle || c.objet_type === cle).reduce((t, c) => t + c.n, 0);
  const list = useFetch<Page<ScrutinResume>>(
    url(`/api/dossiers/${encodeURIComponent(id)}/scrutins`, {
      assemblee,
      objet,
      limit: par,
      offset: (page - 1) * par,
    }),
  );
  const pages = Math.ceil((list.data?.total ?? n(objet)) / par);
  return (
    <section class="card" id="scrutins">
      <header>
        <h2>Scrutins publics</h2>
        <span class="muted small">{num(total)}</span>
      </header>
      {assemblees.length > 1 && (
        <div class="seg" role="group" aria-label="Assemblée">
          {["", ...assemblees].map((a) => (
            <button
              key={a}
              aria-pressed={assemblee === a}
              onClick={() => {
                setAssemblee(a);
                setObjet("");
                setPage(1);
              }}
            >
              {a || "Les deux assemblées"}
            </button>
          ))}
        </div>
      )}
      {presents.length > 2 && (
        <div class="seg" role="group" aria-label="Objet">
          {presents.map((o) => (
            <button
              key={o.cle}
              aria-pressed={objet === o.cle}
              onClick={() => {
                setObjet(o.cle);
                setPage(1);
              }}
            >
              {o.lib} <span class="muted">{num(n(o.cle))}</span>
            </button>
          ))}
        </div>
      )}
      {total > TAILLES[0] && (
        <form class="filtres" onSubmit={(e) => e.preventDefault()}>
          <ParPage
            par={par}
            onPar={(n) => {
              setPar(n);
              setPage(1);
            }}
          />
        </form>
      )}
      {list.error && <p class="err">Scrutins indisponibles : {list.error}</p>}
      {list.data && <TableScrutins items={list.data.items} />}
      <Pager
        page={page}
        pages={pages}
        onPage={(p) => {
          setPage(p);
          document.getElementById("scrutins")?.scrollIntoView({ block: "start" });
        }}
      />
      <p class="muted small note">
        Seuls les votes par scrutin public donnent le vote de chaque élu ; un vote à main levée n'en laisse aucune
        trace, et les commissions ne publient pas leurs votes.
      </p>
    </section>
  );
}

export function TableScrutins({ items }: { items: ScrutinResume[] }) {
  return (
    <table class="amendements scrutins">
      <thead>
        <tr>
          <th>Date</th>
          <th>Assemblée</th>
          <th>Objet</th>
          <th>Pour</th>
          <th>Contre</th>
          <th>Sort</th>
        </tr>
      </thead>
      <tbody>
        {items.map((s) => (
          <tr key={s.scrutin_id}>
            <td class="nowrap">{day(s.date_scrutin)}</td>
            <td>{s.assemblee}</td>
            <td>
              <a href={scrutinHref(s.scrutin_id)}>{s.titre ?? `Scrutin n° ${s.numero}`}</a>
            </td>
            <td class="nombre">{s.pour ?? "—"}</td>
            <td class="nombre">{s.contre ?? "—"}</td>
            <td>
              <span class={sortClass(s.sort)}>{s.sort ?? "—"}</span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

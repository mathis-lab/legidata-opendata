import { useState } from "preact/hooks";
import { sortClass, TableAmendements } from "./AmendementPage";
import { useFetch } from "./api";
import { Hemicycle } from "./Hemicycle";
import { day, num } from "./format";
import { dossierHref } from "./route";
import type { Scrutin, Vote } from "./types";

const POSITIONS = ["pour", "contre", "abstention", "non-votant"] as const;

export function ScrutinPage({ id }: { id: string }) {
  const { data: s, error, loading } = useFetch<Scrutin>(`/api/scrutins/${encodeURIComponent(id)}`);
  if (error) return <p class="err">Scrutin introuvable : {error}</p>;
  if (loading || !s) return <p class="muted">Chargement…</p>;

  return (
    <>
      <nav class="fil small">
        {s.dossier ? (
          <a href={dossierHref(s.dossier.dossier_id)}>← {s.dossier.titre ?? s.dossier.dossier_id}</a>
        ) : (
          <a href="/">← Accueil</a>
        )}
      </nav>

      <section class="card">
        <h1>
          Scrutin n° {s.numero ?? "—"} <span class="muted">· {s.assemblee}</span>
        </h1>
        {s.titre && <p>{s.titre}</p>}
        <p class="meta">
          <span class={sortClass(s.sort)}>{s.sort ?? "sort inconnu"}</span>
          {s.type_vote && <span>{s.type_vote}</span>}
          <span>le {day(s.date_scrutin)}</span>
          {s.legislature && <span>{s.legislature}e législature</span>}
          {s.session_annee && (
            <span>
              session {s.session_annee}-{s.session_annee + 1}
            </span>
          )}
        </p>
        <dl class="ids">
          <dt>Pour</dt>
          <dd>{s.pour != null ? num(s.pour) : "—"}</dd>
          <dt>Contre</dt>
          <dd>{s.contre != null ? num(s.contre) : "—"}</dd>
          {s.abstentions != null && (
            <>
              <dt>Abstentions</dt>
              <dd>{num(s.abstentions)}</dd>
            </>
          )}
          {s.votants != null && (
            <>
              <dt>Votants</dt>
              <dd>
                {num(s.votants)}
                {s.exprimes != null && <span class="muted"> ({num(s.exprimes)} suffrages exprimés)</span>}
              </dd>
            </>
          )}
        </dl>
        {s.url && (
          <p class="links">
            <a href={s.url}>Sur {s.assemblee === "Sénat" ? "senat.fr" : "assemblee-nationale.fr"}</a>
          </p>
        )}
      </section>

      {s.amendements.length > 0 && (
        <section class="card">
          <header>
            <h2>Amendement{s.amendements.length > 1 ? "s" : ""} mis aux voix</h2>
          </header>
          <TableAmendements items={s.amendements} />
        </section>
      )}

      {s.groupes.length > 0 && (
        <Hemicycle
          key={s.scrutin_id}
          groupes={s.groupes}
          votes={s.votes}
          dissidents={s.mode === "dissidents"}
          pour={s.pour}
          contre={s.contre}
        />
      )}

      {s.groupes.length > 0 && (
        <section class="card">
          <header>
            <h2>Par groupe</h2>
          </header>
          <table class="scrutins">
            <thead>
              <tr>
                <th>Groupe</th>
                {POSITIONS.map((p) => (
                  <th key={p} class="nombre">
                    {p}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {s.groupes.map((g) => (
                <tr key={g.groupe ?? "—"}>
                  <td>{g.groupe ?? "—"}</td>
                  <td class="nombre">{g.pour || ""}</td>
                  <td class="nombre">{g.contre || ""}</td>
                  <td class="nombre">{g.abstention || ""}</td>
                  <td class="nombre">{g.non_votant || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {s.assemblee === "Sénat" && (
            <p class="muted small note">Groupe actuel du sénateur : la source ne date pas les appartenances.</p>
          )}
        </section>
      )}

      {s.votes.length > 0 && <Votes key={s.scrutin_id} votes={s.votes} dissidents={s.mode === "dissidents"} />}
    </>
  );
}

function Votes({ votes, dissidents }: { votes: Vote[]; dissidents: boolean }) {
  const [position, setPosition] = useState<string>("");
  const rows = votes.filter((v) => !position || (v.position ?? "").startsWith(position));
  return (
    <section class="card">
      <header>
        <h2>Vote de chaque élu</h2>
        <span class="muted small">{num(votes.length)}</span>
      </header>
      <div class="seg">
        <button aria-pressed={position === ""} onClick={() => setPosition("")}>
          Tous
        </button>
        {POSITIONS.filter((p) => votes.some((v) => (v.position ?? "").startsWith(p))).map((p) => (
          <button key={p} aria-pressed={position === p} onClick={() => setPosition(p)}>
            {p}
          </button>
        ))}
      </div>
      <table class="scrutins">
        <thead>
          <tr>
            <th>Élu</th>
            <th>Groupe</th>
            <th>Position</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((v) => (
            <tr key={v.elu_id}>
              <td>{v.elu ?? v.elu_id}</td>
              <td>{v.groupe ?? ""}</td>
              <td>{v.position ?? "—"}</td>
              <td class="muted small">
                {[v.par_delegation ? "par délégation" : null, v.mention].filter(Boolean).join(" · ")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {dissidents && (
        <p class="muted small note">
          Pour ce scrutin, l'Assemblée ne nomme que les députés qui ont voté autrement que leur groupe.
        </p>
      )}
    </section>
  );
}

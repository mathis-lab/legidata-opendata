import { useFetch } from "./api";
import { ArticleDiff, Diff } from "./Diff";
import { day } from "./format";
import { htmlSur, texte } from "./html";
import { amendementHref, dossierHref } from "./route";
import { TableScrutins } from "./Scrutins";
import type { Amendement, AmendementDetail } from "./types";

export const sortClass = (s: string | null) => {
  const v = (s ?? "").toLowerCase();
  const cle = v.startsWith("adopt") ? "adopte" : v.startsWith("rejet") ? "rejete" : v.startsWith("retir") ? "retire" : v.startsWith("tomb") || v.startsWith("non soutenu") ? "caduc" : "inconnu";
  return `statut statut-${cle}`;
};

export function AmendementPage({ id }: { id: string }) {
  const { data: a, error, loading } = useFetch<AmendementDetail>(`/api/amendements/${encodeURIComponent(id)}`);
  if (error) return <p class="err">Amendement introuvable : {error}</p>;
  if (loading || !a) return <p class="muted">Chargement…</p>;

  const ou = [a.position && a.division ? `${a.position} ${a.division}` : a.division, a.alinea ? `alinéa ${a.alinea}` : null]
    .filter(Boolean)
    .join(", ");
  return (
    <>
      <nav class="fil small">
        {a.dossier ? (
          <a href={dossierHref(a.dossier.dossier_id, { assemblee: a.assemblee })}>← {a.dossier.titre ?? a.dossier.dossier_id}</a>
        ) : (
          <a href="/">← Accueil</a>
        )}
        <span class="voisins">
          {a.precedent && <a href={amendementHref(a.precedent)}>← précédent</a>}
          {a.suivant && <a href={amendementHref(a.suivant)}>suivant →</a>}
        </span>
      </nav>

      <section class="card">
        <h1>
          Amendement n° {a.numero ?? "—"} <span class="muted">· {a.assemblee}</span>
        </h1>
        <p class="meta">
          <span class={sortClass(a.sort)}>{a.sort ?? "sort inconnu"}</span>
          {ou && <span>{ou}</span>}
          {a.organe_examen && <span>{a.organe_examen}</span>}
          <span>déposé le {day(a.date_depot)}</span>
          {a.date_sort && <span>sort le {day(a.date_sort)}</span>}
        </p>
        <dl class="ids">
          <dt>Auteur</dt>
          <dd>
            {a.auteur ?? (texte(a.signataires) || "—")}
            {(a.groupe_libelle ?? a.groupe) && <span class="muted"> ({a.groupe_libelle ?? a.groupe})</span>}
          </dd>
          {a.signataires && texte(a.signataires) !== a.auteur && (
            <>
              <dt>Signataires</dt>
              <dd>{texte(a.signataires)}</dd>
            </>
          )}
          {a.avis_commission && (
            <>
              <dt>Avis de la commission</dt>
              <dd>{a.avis_commission}</dd>
            </>
          )}
          {a.avis_gouvernement && (
            <>
              <dt>Avis du Gouvernement</dt>
              <dd>{a.avis_gouvernement}</dd>
            </>
          )}
          {a.parent && (
            <>
              <dt>Sous-amendement de</dt>
              <dd>
                <a href={amendementHref(a.parent.amendement_id)}>n° {a.parent.numero}</a> <span class="muted">{a.parent.auteur}</span>
              </dd>
            </>
          )}
        </dl>
        {a.url && (
          <p class="links">
            <a href={a.url}>Sur senat.fr</a>
          </p>
        )}
      </section>

      {a.scrutins.length > 0 && (
        <section class="card">
          <header>
            <h2>Scrutin public</h2>
            <span class="muted small">vote de chaque élu</span>
          </header>
          <TableScrutins items={a.scrutins} />
        </section>
      )}

      {a.texte && (
        <section class="card">
          <header>
            <h2>{a.texte.article}, avant et après</h2>
            {a.texte.url && (
              <a class="small" href={a.texte.url}>
                texte amendé
              </a>
            )}
          </header>
          <ArticleDiff lignes={a.texte.lignes} />
          <p class="muted small note">
            Texte publié par {a.assemblee === "Sénat" ? "le Sénat" : "l'Assemblée"}, numéroté par alinéa comme le cite
            l'amendement ; l'après est calculé en appliquant le dispositif.
            {a.texte.non_appliquees > 0 &&
              ` ${a.texte.non_appliquees} modification${a.texte.non_appliquees > 1 ? "s" : ""} non retrouvée${a.texte.non_appliquees > 1 ? "s" : ""} dans ce texte : voir ci-dessous.`}
          </p>
        </section>
      )}

      <section class="card">
        <header>
          <h2>Modifications</h2>
          <span class="muted small">lues dans le dispositif</span>
        </header>
        <Diff operations={a.operations} division={a.division} />
        {!a.texte && (
          <p class="muted small note">
            Le texte de l'article visé n'est pas disponible pour cet amendement : la vue montre ce que l'amendement
            retire et ajoute, à l'endroit qu'il vise.
          </p>
        )}
      </section>

      {a.dispositif && (
        <section class="card">
          <header>
            <h2>Dispositif</h2>
          </header>
          <div class="prose" dangerouslySetInnerHTML={{ __html: htmlSur(a.dispositif) }} />
        </section>
      )}

      {a.expose && (
        <section class="card">
          <header>
            <h2>{a.assemblee === "Sénat" ? "Objet" : "Exposé sommaire"}</h2>
          </header>
          <div class="prose" dangerouslySetInnerHTML={{ __html: htmlSur(a.expose) }} />
        </section>
      )}

      {a.sous_amendements.length > 0 && (
        <section class="card">
          <header>
            <h2>Sous-amendements</h2>
            <span class="muted small">{a.sous_amendements.length}</span>
          </header>
          <TableAmendements items={a.sous_amendements} />
        </section>
      )}
    </>
  );
}

export function TableAmendements({ items }: { items: Amendement[] }) {
  return (
    <table class="amendements">
      <thead>
        <tr>
          <th>N°</th>
          <th>Article</th>
          <th>Auteur</th>
          <th>Dépôt</th>
          <th>Sort</th>
        </tr>
      </thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.amendement_id}>
            <td class="nowrap">
              <a href={amendementHref(a.amendement_id)}>{a.numero ?? "—"}</a>
              {a.parent_id && <span class="muted small" title="Sous-amendement"> ↳</span>}
            </td>
            <td>{a.division ?? ""}</td>
            <td>
              {a.auteur ?? ""} {a.groupe && <span class="muted">({a.groupe})</span>}
            </td>
            <td class="nowrap">{day(a.date_depot)}</td>
            <td>
              <span class={sortClass(a.sort)}>{a.sort ?? "—"}</span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

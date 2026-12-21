import { Fragment } from "preact";
import { useState } from "preact/hooks";
import { Amendements } from "./Amendements";
import { useFetch } from "./api";
import { day, legifranceJorf, legifranceLoda, senatDossier, statutClass } from "./format";
import { choisirEtapes, Frise } from "./Frise";
import type { FiltresAmendements } from "./route";
import { Scrutins } from "./Scrutins";
import type { Acte, Dossier, Etape, Intervenant } from "./types";
import { Versions } from "./Versions";

export function DossierPage({ id, f }: { id: string; f: FiltresAmendements }) {
  const { data: d, error, loading } = useFetch<Dossier>(`/api/dossiers/${encodeURIComponent(id)}`);
  if (error) return <p class="err">Dossier introuvable : {error}</p>;
  if (loading || !d) return <p class="muted">Chargement…</p>;

  const frise = choisirEtapes(d.etapes);
  return (
    <>
      <p class="small">
        <a href="/">← Accueil</a>
      </p>
      <section class="card">
        <h1 class="dossier-title">{d.titre ?? d.dossier_id}</h1>
        {d.intitule && d.intitule !== d.titre && <p class="muted">{d.intitule}</p>}
        <p class="meta">
          <span class={statutClass(d.statut)}>{d.statut}</span>
          {d.type && <span>{d.type}</span>}
          {d.procedure_an && !memeType(d.procedure_an, d.type) && <span>{d.procedure_an}</span>}
          {d.legislature && <span>{d.legislature}e législature</span>}
          {d.date_debut && (
            <span>
              {day(d.date_debut)} → {day(d.date_promulgation ?? d.date_derniere_etape)}
            </span>
          )}
          {d.date_prevue && <span>prochaine séance prévue le {day(d.date_prevue)}</span>}
        </p>
        <Nature d={d} />
        <Origine d={d} />
        <dl class="ids">
          {d.dossier_an_uid && (
            <>
              <dt>Assemblée</dt>
              <dd>
                {d.an_url ? <a href={d.an_url}>{d.dossier_an_uid}</a> : <span class="mono">{d.dossier_an_uid}</span>}
              </dd>
            </>
          )}
          {d.senat_signet && (
            <>
              <dt>Sénat</dt>
              <dd>
                <a href={d.senat_url ?? senatDossier(d.senat_signet)}>{d.senat_signet}</a>
              </dd>
            </>
          )}
          {d.lien_an_senat && (
            <>
              <dt>Lien AN ↔ Sénat</dt>
              <dd class="muted">confirmé par {d.lien_an_senat === "an+senat" ? "les deux chambres" : d.lien_an_senat === "an" ? "l'AN" : "le Sénat"}</dd>
            </>
          )}
        </dl>
      </section>

      {(d.loi || d.loi_numero) && <LoiCard d={d} />}

      <section class="card">
        <header>
          <h2>{d.nature === "loi" ? "Navette" : "Parcours"}</h2>
          <span class="muted small">
            {frise.length} étape{frise.length > 1 ? "s" : ""} datée{frise.length > 1 ? "s" : ""}
          </span>
        </header>
        <Frise etapes={frise} fin={d.date_promulgation} />
        <Etapes key={d.dossier_id} etapes={d.etapes} actes={d.actes} />
      </section>

      {d.nature === "loi" && <Versions key={d.dossier_id} id={d.dossier_id} />}

      {d.scrutins.length > 0 && <Scrutins key={d.dossier_id} id={d.dossier_id} comptes={d.scrutins} />}

      <Amendements key={d.dossier_id} id={d.dossier_id} total={d.amendements.reduce((t, a) => t + a.n, 0)} f={f} />
    </>
  );
}

function LoiCard({ d }: { d: Dossier }) {
  const loi = d.loi;
  return (
    <section class="card loi">
      <header>
        <h2>Loi</h2>
      </header>
      <p class="loi-titre">{loi?.titre ?? `Loi n° ${d.loi_numero}`}</p>
      <p class="meta">
        {loi?.date_publication && <span>JO du {day(loi.date_publication)}</span>}
        {(loi?.nor ?? d.loi_nor) && <span class="mono">NOR {loi?.nor ?? d.loi_nor}</span>}
        {loi?.etat_consolide && <span>version consolidée : {loi.etat_consolide.toLowerCase().replace(/_/g, " ")}</span>}
      </p>
      <p class="links">
        {loi && <a href={legifranceJorf(loi.jorftext_id)}>Texte publié au JO</a>}
        {loi?.legitext_id && <a href={legifranceLoda(loi.legitext_id)}>Version consolidée</a>}
      </p>
      {!loi && <p class="muted small">Texte du JO non retrouvé dans la DILA.</p>}
    </section>
  );
}

// Ce que le dossier peut devenir : seule une loi fait la navette et finit promulguée. Une
// résolution n'engage qu'une assemblée (Constitution, art. 34-1 et 88-4 ; Règlements) ; le
// reste relève du contrôle (rapports, missions, motions de censure…).
function Nature({ d }: { d: Dossier }) {
  if (d.nature === "loi") return null;
  if (d.nature === "autre") {
    return (
      <p class="note muted small">
        Ce dossier n'est pas un texte de loi : il relève du contrôle ou d'une procédure particulière
        (rapport, mission d'information, motion…). Il n'a ni navette ni promulgation.
      </p>
    );
  }
  const type = `${d.type ?? ""} ${d.procedure_an ?? ""}`;
  const statuts = [...d.etapes.map((e) => e.statut), ...d.actes.map((a) => a.statut)];
  const sansSeance = statuts.find((s) => s && /considérée comme définitive/i.test(s));
  const article = sansSeance?.match(/article (\d+(?:-\d+)?)/)?.[1];
  const europeenne = /européenne/i.test(type) || statuts.some((s) => s && /article 151-[5-9]/.test(s));
  const genre = europeenne
    ? "Résolution européenne (art. 88-4 de la Constitution) : position de l'assemblée sur un texte de l'Union européenne, transmise au Gouvernement, qui n'est pas tenu de la suivre."
    : /34-1/.test(type)
      ? "Résolution de l'article 34-1 de la Constitution : avis de l'assemblée sur une question déterminée, sans portée contraignante."
      : /r[eéè]glement/i.test(type)
        ? "Résolution modifiant le Règlement de l'assemblée, soumise au Conseil constitutionnel avant d'entrer en vigueur."
        : /commission d'enquête/i.test(type)
          ? "Résolution créant une commission d'enquête."
          : "Résolution : texte voté par une seule assemblée.";
  return (
    <p class="note muted small">
      {genre} Une résolution n'est pas une loi : elle ne passe pas devant l'autre chambre et n'est jamais
      promulguée.
      {d.statut === "adopté" && sansSeance && (
        <>
          {" "}
          Adoptée sans débat en séance : personne n'a demandé son inscription à l'ordre du jour dans le
          délai prévu, et le texte de la commission est devenu définitif
          {article ? ` (art. ${article} du Règlement de l'Assemblée)` : ""}.
        </>
      )}
    </p>
  );
}

// Qui porte le texte : initiative, assemblée et date du dépôt, auteurs, rapporteurs.
function Origine({ d }: { d: Dossier }) {
  const auteurs = d.intervenants.filter((i) => i.role === "auteur");
  const cosignataires = d.intervenants.filter((i) => i.role === "cosignataire").length;
  const rapporteurs = d.intervenants.filter((i) => i.role.startsWith("rapporteur"));
  const depot = d.actes.find((a) => /^(AN|SN)1-DEPOT$/.test(a.code ?? ""));
  if (!d.initiative && auteurs.length === 0 && rapporteurs.length === 0) return null;
  return (
    <dl class="ids origine">
      {(d.initiative || d.assemblee_depot) && (
        <>
          <dt>Origine</dt>
          <dd>
            {d.initiative === "gouvernement"
              ? "Projet du Gouvernement"
              : d.initiative === "parlementaire"
                ? "Proposition de parlementaires"
                : d.nature === "résolution"
                  ? "Proposition de résolution"
                  : "Texte"}
            {d.assemblee_depot && <>, déposé {d.assemblee_depot === "Sénat" ? "au Sénat" : "à l'Assemblée"}</>}
            {depot?.date_acte && <> le {day(depot.date_acte)}</>}
            {d.date_procedure_acceleree && <span class="muted"> · procédure accélérée engagée par le Gouvernement le {day(d.date_procedure_acceleree)}</span>}
          </dd>
        </>
      )}
      {auteurs.length > 0 && (
        <>
          <dt>{auteurs.length > 1 ? "Auteurs" : "Auteur"}</dt>
          <dd>
            {auteurs.map(personne).join(", ")}
            {cosignataires > 0 && <span class="muted"> et {cosignataires} cosignataire{cosignataires > 1 ? "s" : ""}</span>}
          </dd>
        </>
      )}
      {rapporteurs.length > 0 && (
        <>
          <dt>Rapporteurs</dt>
          <dd>
            {rapporteurs.map((r) => `${personne(r)} (${[r.assemblee, r.role === "rapporteur pour avis" ? "pour avis" : null, r.document].filter(Boolean).join(", ")})`).join(" ; ")}
          </dd>
        </>
      )}
    </dl>
  );
}

function personne(i: Intervenant): string {
  const nom = [i.civilite, i.nom].filter(Boolean).join(" ");
  return i.fonction ? `${nom}, ${i.fonction}` : nom;
}

function Etapes({ etapes, actes }: { etapes: Etape[]; actes: Acte[] }) {
  const [source, setSource] = useState<"an" | "senat">(etapes.some((e) => e.source === "an") ? "an" : "senat");
  const both = etapes.some((e) => e.source === "an") && etapes.some((e) => e.source === "senat");
  const rows = etapes.filter((e) => e.source === source);
  return (
    <details class="etapes">
      <summary>Détail des étapes</summary>
      {both && (
        <div class="seg">
          <button aria-pressed={source === "an"} onClick={() => setSource("an")}>
            Vue de l'Assemblée
          </button>
          <button aria-pressed={source === "senat"} onClick={() => setSource("senat")}>
            Vue du Sénat
          </button>
        </div>
      )}
      <table>
        <thead>
          <tr>
            <th>Début</th>
            <th>Fin</th>
            <th>Assemblée</th>
            <th>Étape</th>
            <th>Issue</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <Fragment key={e.etape_id}>
              <tr>
                <td class="nowrap">{day(e.date_debut)}</td>
                <td class="nowrap">{e.date_fin && e.date_fin !== e.date_debut ? day(e.date_fin) : ""}</td>
                <td>{e.assemblee ?? "—"}</td>
                <td>
                  {e.libelle ?? e.code} <span class="muted mono">{e.code}</span>
                </td>
                <td>{e.statut ?? (e.date_prevue ? `prévu le ${day(e.date_prevue)}` : "")}</td>
              </tr>
              {actes
                .filter((a) => a.etape_id === e.etape_id)
                .map((a) => (
                  <tr key={a.acte_id} class="acte">
                    <td class="nowrap">{day(a.date_acte)}</td>
                    <td />
                    <td />
                    <td>
                      {a.libelle ?? a.code}
                      {a.texte_numero && <> n° {a.texte_numero}</>}
                      {a.rapporteurs && <> : {a.rapporteurs}</>}
                      {a.organe && <span class="muted"> · {a.organe}</span>}
                    </td>
                    <td>{a.statut ?? ""}</td>
                  </tr>
                ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// « proposition de loi » (Sénat) et « Proposition de loi ordinaire » (AN) disent la même chose.
function memeType(procedure: string, type: string | null): boolean {
  if (!type) return false;
  const p = procedure.toLowerCase();
  const t = type.toLowerCase();
  return p === t || p.startsWith(t) || t.startsWith(p);
}

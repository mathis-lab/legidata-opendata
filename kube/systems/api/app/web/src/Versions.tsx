import { useFetch } from "./api";
import { day, legifranceJorf } from "./format";
import type { TexteVersion } from "./types";

// Versions officielles du texte, de haut en bas comme un `git log --graph` : un couloir par
// assemblée (CMP à part), un point par texte publié, un trait vers la version qui le suit.
// Les amendements adoptés sur un texte sont ce qui mène à la version suivante.

const COULOIRS = ["Sénat", "AN", "CMP", "JO"] as const;
type Couloir = (typeof COULOIRS)[number];
const couloir = (v: TexteVersion): Couloir => (v.lecture === "CMP" ? "CMP" : v.assemblee);

const COL = 18;
const ROW = 46;
const PAD = 10;

const NATURE: Record<TexteVersion["nature"], string> = {
  déposé: "Texte déposé",
  transmis: "Texte transmis",
  commission: "Texte de la commission",
  adopté: "Texte adopté",
  promulgué: "Loi publiée au JO",
};

function lien(v: TexteVersion): string | null {
  if (v.assemblee === "JO") return legifranceJorf(v.texte_uid);
  if (v.url) return v.url;
  if (v.assemblee === "Sénat" && v.texte_cle) return `https://www.senat.fr/leg/${v.texte_cle}.html`;
  return null;
}

export function Versions({ id }: { id: string }) {
  const { data, error } = useFetch<TexteVersion[]>(`/api/dossiers/${encodeURIComponent(id)}/versions`);
  if (error) return null;
  if (!data || data.length === 0) return null;

  const couloirs = COULOIRS.filter((c) => data.some((v) => couloir(v) === c));
  const x = (v: TexteVersion) => PAD + couloirs.indexOf(couloir(v)) * COL;
  const y = (i: number) => ROW / 2 + i * ROW;
  const rang = new Map(data.map((v, i) => [v.version_id, i]));
  const largeur = PAD * 2 + (couloirs.length - 1) * COL;

  return (
    <section class="card versions">
      <header>
        <h2>Versions du texte</h2>
        <span class="muted small">
          {data.length} version{data.length > 1 ? "s" : ""} · {couloirs.join(" · ")}
        </span>
      </header>
      <div class="versions-graphe">
        <svg width={largeur} height={data.length * ROW} aria-hidden="true">
          {couloirs.map((c, i) => (
            <text key={c} class="couloir" x={PAD + i * COL} y={9} text-anchor="middle">
              {c === "Sénat" ? "S" : c === "AN" ? "A" : c === "CMP" ? "C" : "J"}
            </text>
          ))}
          {data.map((v, i) => {
            const p = v.parent_version_id ? rang.get(v.parent_version_id) : undefined;
            if (p === undefined) return null;
            const x0 = x(data[p]);
            const x1 = x(v);
            const y0 = y(p);
            const y1 = y(i);
            const d = x0 === x1 ? `M${x0} ${y0}V${y1}` : `M${x0} ${y0}V${y1 - ROW / 2}H${x1}V${y1}`;
            return <path key={`l-${v.version_id}`} d={d} class={`trait c-${COULOIRS.indexOf(couloir(v))}`} />;
          })}
          {data.map((v, i) => (
            <circle
              key={v.version_id}
              cx={x(v)}
              cy={y(i)}
              r={v.nature === "promulgué" ? 6 : 4.5}
              class={`point c-${COULOIRS.indexOf(couloir(v))}${v.archive ? "" : " vide"}`}
            />
          ))}
        </svg>
        <ol>
          {data.map((v) => {
            const href = lien(v);
            return (
              <li key={v.version_id} style={{ height: `${ROW}px` }}>
                <div>
                  <strong>{href ? <a href={href}>{NATURE[v.nature]}</a> : NATURE[v.nature]}</strong>{" "}
                  <span class="muted small">
                    {couloir(v) === "JO" ? "" : v.assemblee}
                    {v.lecture && v.lecture !== "PROM" ? ` · ${v.lecture}` : ""}
                    {v.date_version ? ` · ${day(v.date_version)}` : ""}
                  </span>
                </div>
                <div class="muted small">
                  <span class="mono">{v.texte_cle ?? v.texte_uid}</span>
                  {v.statut && v.nature !== "promulgué" ? ` · ${v.statut}` : ""}
                  {v.amendements > 0 &&
                    ` · ${v.adoptes} amendement${v.adoptes > 1 ? "s" : ""} adopté${v.adoptes > 1 ? "s" : ""} sur ${v.amendements}`}
                  {!v.archive && v.nature !== "promulgué" ? " · texte pas encore archivé" : ""}
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}

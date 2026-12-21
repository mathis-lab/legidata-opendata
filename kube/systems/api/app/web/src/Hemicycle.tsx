import { useState } from "preact/hooks";
import { num } from "./format";
import type { GroupeVote, Vote } from "./types";

// Hémicycle d'un scrutin : un siège par membre de l'assemblée, les groupes rangés de gauche
// à droite, chaque siège coloré par la position de l'élu (ou par son groupe). Les absents
// (effectif publié moins votants) restent des sièges vides ; pour un scrutin « dissidents »
// (14e législature), les non-nommés prennent la position majoritaire de leur groupe.

export const POSITIONS = ["pour", "abstention", "contre", "non-votant"] as const;
type Position = (typeof POSITIONS)[number] | "absent";

const COULEUR_POSITION: Record<Position, string> = {
  pour: "var(--plus)",
  contre: "var(--moins)",
  abstention: "var(--warn)",
  "non-votant": "var(--c6)",
  absent: "var(--track)",
};

// Familles politiques, de gauche à droite, reconnues au nom ou au sigle du groupe (AN :
// sigles, Sénat : libellés). Couleurs usuelles de la presse ; un groupe inconnu va au centre.
const FAMILLES: { motif: RegExp; couleur: string }[] = [
  { motif: /\b(lfi|fi)\b|insoumis/, couleur: "#c9184a" },
  { motif: /\bgdr\b|crce|communiste|gauche democrate/, couleur: "#e4002b" },
  { motif: /\becos?\b|ecolo|\bgest\b/, couleur: "#22a447" },
  { motif: /^(soc|ser|ng|src)\b|socialiste|nouvelle gauche/, couleur: "#f472b6" },
  { motif: /\bliot\b|rdse|\blt\b|radica|\brrdp\b/, couleur: "#e0a800" },
  { motif: /\b(epr|re|larem|lrem|rem)\b|renaissance|ensemble pour la republique|rdpi|progressistes/, couleur: "#f5c518" },
  { motif: /\b(dem|modem)\b|democrate/, couleur: "#f08c00" },
  { motif: /\b(hor|agir)\b|horizons|independants - republique/, couleur: "#38bdf8" },
  { motif: /\b(uc|udi|lc)\b|union centriste|centriste|constructifs/, couleur: "#0ea5e9" },
  { motif: /\b(dr|lr|ump)\b|republicains|droite republicaine/, couleur: "#2563eb" },
  { motif: /\budr\b|union des droites|ciotti/, couleur: "#7c83db" },
  { motif: /\b(rn|fn)\b|rassemblement national/, couleur: "#3949ab" },
  { motif: /\bni\b|non[- ]inscrits/, couleur: "#9ca3af" },
];

const plier = (s: string) =>
  s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "");

export function famille(groupe: string | null): { ordre: number; couleur: string } {
  const g = plier(groupe ?? "");
  // « groupe Socialiste, Écologiste et Républicain » (Sénat) est le groupe socialiste.
  const i = /socialiste/.test(g) ? FAMILLES.findIndex((f) => f.motif.test("soc")) : FAMILLES.findIndex((f) => f.motif.test(g));
  return i < 0 ? { ordre: 5.5, couleur: "var(--c6)" } : { ordre: i, couleur: FAMILLES[i].couleur };
}

type Siege = { x: number; y: number; angle: number };

/** n sièges sur des rangs en demi-cercle, plus de sièges sur les rangs extérieurs, triés de
 *  gauche à droite pour que chaque groupe forme une part. */
function places(n: number): { sieges: Siege[]; rayon: number } {
  const rangs = Math.max(2, Math.round(Math.sqrt(n / 3.6)));
  const r0 = 0.46;
  const rayons = Array.from({ length: rangs }, (_, i) => r0 + ((1 - r0) * i) / (rangs - 1));
  const somme = rayons.reduce((t, r) => t + r, 0);
  const parRang = rayons.map((r) => Math.floor((n * r) / somme));
  for (let i = rangs - 1, reste = n - parRang.reduce((t, k) => t + k, 0); reste > 0; reste--, i = (i - 1 + rangs) % rangs)
    parRang[i]++;
  const sieges: Siege[] = [];
  rayons.forEach((r, i) => {
    const k = parRang[i];
    for (let j = 0; j < k; j++) {
      const angle = k === 1 ? Math.PI / 2 : Math.PI * (1 - j / (k - 1));
      sieges.push({ x: r * Math.cos(angle), y: -r * Math.sin(angle), angle });
    }
  });
  sieges.sort((a, b) => b.angle - a.angle || a.x * a.x + a.y * a.y - (b.x * b.x + b.y * b.y));
  return { sieges, rayon: Math.min(((1 - r0) / (rangs - 1)) * 0.42, 0.03) };
}

type Occupant = { groupe: string | null; position: Position; elu?: string; deduit?: boolean };

function occupants(groupes: GroupeVote[], votes: Vote[], dissidents: boolean): Occupant[] {
  const parGroupe = new Map<string, Vote[]>();
  for (const v of votes) {
    const k = v.groupe ?? "";
    parGroupe.set(k, [...(parGroupe.get(k) ?? []), v]);
  }
  const rang = (p: Position) => (p === "absent" ? 9 : POSITIONS.indexOf(p as never));
  return [...groupes]
    .sort((a, b) => famille(a.groupe).ordre - famille(b.groupe).ordre || (b.membres ?? 0) - (a.membres ?? 0))
    .flatMap((g) => {
      const nommes: Occupant[] = (parGroupe.get(g.groupe ?? "") ?? []).map((v) => ({
        groupe: g.groupe,
        position: (v.position?.startsWith("non-votant") ? "non-votant" : (v.position as Position)) ?? "absent",
        elu: v.elu ?? v.elu_id,
      }));
      const manquants = Math.max(0, (g.membres ?? 0) - nommes.length);
      const position: Position =
        dissidents && g.position_majoritaire && (POSITIONS as readonly string[]).includes(g.position_majoritaire)
          ? (g.position_majoritaire as Position)
          : "absent";
      const autres = Array.from({ length: manquants }, () => ({ groupe: g.groupe, position, deduit: position !== "absent" }));
      return [...nommes, ...autres].sort((a, b) => rang(a.position) - rang(b.position));
    });
}

export function Hemicycle({
  groupes,
  votes,
  dissidents,
  pour,
  contre,
}: {
  groupes: GroupeVote[];
  votes: Vote[];
  dissidents: boolean;
  pour: number | null;
  contre: number | null;
}) {
  const [vue, setVue] = useState<"vote" | "groupe">("vote");
  const qui = occupants(groupes, votes, dissidents);
  if (qui.length === 0) return null;
  const { sieges, rayon } = places(qui.length);

  const parPosition = (["pour", "abstention", "contre", "non-votant", "absent"] as Position[])
    .map((p) => ({ p, n: qui.filter((o) => o.position === p).length }))
    .filter((x) => x.n > 0);
  const legendeGroupes = [...new Map(qui.map((o) => [o.groupe ?? "—", o.groupe])).values()].map((g) => ({
    g,
    n: qui.filter((o) => o.groupe === g).length,
  }));

  return (
    <section class="card">
      <header>
        <h2>Hémicycle</h2>
        <span class="muted small">{num(qui.length)} sièges</span>
      </header>
      <div class="seg">
        <button aria-pressed={vue === "vote"} onClick={() => setVue("vote")}>
          Par vote
        </button>
        <button aria-pressed={vue === "groupe"} onClick={() => setVue("groupe")}>
          Par groupe
        </button>
      </div>
      <svg class="hemicycle" viewBox="-1.04 -1.04 2.08 1.1" role="img" aria-label="Répartition des votes dans l'hémicycle">
        {sieges.map((s, i) => {
          const o = qui[i];
          const fill = vue === "vote" ? COULEUR_POSITION[o.position] : famille(o.groupe).couleur;
          return (
            <circle key={i} cx={s.x} cy={s.y} r={rayon} fill={fill} opacity={o.deduit || (vue === "groupe" && o.position === "absent") ? 0.45 : 1}>
              <title>
                {[o.elu ?? (o.position === "absent" ? "absent" : "non nommé"), o.groupe, o.deduit ? `${o.position} (position du groupe)` : o.position !== "absent" ? o.position : null]
                  .filter(Boolean)
                  .join(" · ")}
              </title>
            </circle>
          );
        })}
        {pour != null && contre != null && (
          <text class="resultat" x="0" y="-0.03" text-anchor="middle">
            <tspan fill="var(--plus)">{num(pour)}</tspan>
            <tspan class="sep"> – </tspan>
            <tspan fill="var(--moins)">{num(contre)}</tspan>
          </text>
        )}
      </svg>
      <p class="legende small">
        {vue === "vote"
          ? parPosition.map(({ p, n }) => (
              <span key={p}>
                <i class="pastille" style={{ background: COULEUR_POSITION[p] }} /> {p} {num(n)}
              </span>
            ))
          : legendeGroupes.map(({ g, n }) => (
              <span key={g ?? "—"}>
                <i class="pastille" style={{ background: famille(g).couleur }} /> {g ?? "sans groupe"} {num(n)}
              </span>
            ))}
      </p>
      <p class="muted small note">
        Un point par élu, groupes rangés de gauche à droite ; survoler un point donne le nom.
        {dissidents && " Pour ce scrutin, l'Assemblée ne nomme que les dissidents : les autres membres sont placés à la position de leur groupe (points pâles)."}
      </p>
    </section>
  );
}

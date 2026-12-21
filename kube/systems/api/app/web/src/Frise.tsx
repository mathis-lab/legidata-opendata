import { useEffect, useRef, useState } from "preact/hooks";
import { day, parseDay } from "./format";
import type { Etape } from "./types";

// Frise de la navette : une ligne par assemblée, une barre par étape (de sa première à sa
// dernière date). Les étapes AN et Sénat décrivent le même parcours vu de chaque chambre :
// on garde celles de l'AN quand elles sont datées, sinon celles du Sénat.

const LANES = ["AN", "Sénat", "CMP", "Autres"] as const;
type Lane = (typeof LANES)[number];
const laneOf = (e: Etape): Lane => (e.assemblee === "AN" || e.assemblee === "Sénat" || e.assemblee === "CMP" ? e.assemblee : "Autres");

const LANE_H = 34;
const TOP = 22;
const LEFT = 64;
const RIGHT = 16;
const DAY = 86_400_000;

export function choisirEtapes(etapes: Etape[]): Etape[] {
  const datees = etapes.filter((e) => e.date_debut);
  const an = datees.filter((e) => e.source === "an");
  return an.length > 0 ? an : datees;
}

export function Frise({ etapes, fin }: { etapes: Etape[]; fin?: string | null }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(800);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(320, entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  if (etapes.length === 0) return <p class="empty">Aucune étape datée.</p>;

  const lanes = LANES.filter((l) => etapes.some((e) => laneOf(e) === l));
  const debuts = etapes.map((e) => parseDay(e.date_debut!).getTime());
  const fins = etapes.map((e) => parseDay(e.date_fin ?? e.date_debut!).getTime());
  if (fin) fins.push(parseDay(fin).getTime());
  const t0 = Math.min(...debuts);
  const t1 = Math.max(...fins, t0 + 30 * DAY);
  const pad = (t1 - t0) * 0.02;
  const x = (t: number) => LEFT + ((t - (t0 - pad)) / (t1 - t0 + 2 * pad)) * (width - LEFT - RIGHT);
  const height = TOP + lanes.length * LANE_H + 8;

  return (
    <div class="frise" ref={ref}>
      <svg width={width} height={height} role="img" aria-label="Frise de la navette parlementaire">
        {ticks(t0 - pad, t1 + pad).map((t) => (
          <g key={t.t} class="tick">
            <line x1={x(t.t)} x2={x(t.t)} y1={TOP - 4} y2={height - 8} />
            <text x={x(t.t) + 3} y={12}>
              {t.label}
            </text>
          </g>
        ))}
        {lanes.map((l, i) => (
          <g key={l}>
            <text class="lane" x={0} y={TOP + i * LANE_H + LANE_H / 2 + 4}>
              {l}
            </text>
            <line class="track" x1={LEFT} x2={width - RIGHT} y1={TOP + i * LANE_H + LANE_H / 2} y2={TOP + i * LANE_H + LANE_H / 2} />
          </g>
        ))}
        {etapes.map((e) => {
          const i = lanes.indexOf(laneOf(e));
          const a = x(parseDay(e.date_debut!).getTime());
          const b = Math.max(a + 6, x(parseDay(e.date_fin ?? e.date_debut!).getTime()));
          const y = TOP + i * LANE_H + 7;
          return (
            <g key={e.etape_id} class={`bar lane-${LANES.indexOf(laneOf(e))}`}>
              <title>
                {e.libelle ?? e.code} — {day(e.date_debut)}
                {e.date_fin && e.date_fin !== e.date_debut ? ` → ${day(e.date_fin)}` : ""}
                {e.statut ? ` (${e.statut})` : ""}
              </title>
              <rect x={a} y={y} width={b - a} height={LANE_H - 14} rx={4} />
              {b - a > 34 && (
                <text x={a + 5} y={y + LANE_H / 2 - 3}>
                  {e.code}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// Graduations : années, ou mois si le parcours tient en moins de deux ans.
function ticks(t0: number, t1: number): { t: number; label: string }[] {
  const out: { t: number; label: string }[] = [];
  const d = new Date(t0);
  const mois = t1 - t0 < 730 * DAY;
  const fmt = new Intl.DateTimeFormat("fr-FR", { month: "short", year: "2-digit", timeZone: "UTC" });
  let cur = mois ? Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1) : Date.UTC(d.getUTCFullYear() + 1, 0, 1);
  const pas = mois ? Math.max(1, Math.ceil((t1 - t0) / (30 * DAY) / 8)) : Math.max(1, Math.ceil((t1 - t0) / (365 * DAY) / 10));
  while (cur < t1) {
    const c = new Date(cur);
    out.push({ t: cur, label: mois ? fmt.format(c) : String(c.getUTCFullYear()) });
    cur = mois ? Date.UTC(c.getUTCFullYear(), c.getUTCMonth() + pas, 1) : Date.UTC(c.getUTCFullYear() + pas, 0, 1);
  }
  return out;
}

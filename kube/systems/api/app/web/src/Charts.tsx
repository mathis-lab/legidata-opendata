import { useEffect, useRef, useState } from "preact/hooks";
import { num } from "./format";

// Graphiques des amendements. Une couleur par assemblée (--an, --senat), jamais par rang ;
// la part adoptée est la même teinte, pleine, sur le total en teinte claire.

export const ASSEMBLEES = ["AN", "Sénat"] as const;
export const classeAssemblee = (a: string) => (a === "Sénat" ? "senat" : a === "AN" ? "an" : "neutre");

export function Legende({ assemblees, adoptes }: { assemblees: string[]; adoptes?: boolean }) {
  return (
    <p class="legende small">
      {assemblees.map((a) => (
        <span key={a}>
          <i class={`sw ${classeAssemblee(a)}`} /> {a}
        </span>
      ))}
      {adoptes && (
        <span>
          <i class="sw an pale" /> déposés · <i class="sw an" /> dont adoptés
        </span>
      )}
    </p>
  );
}

export type Barre = { cle: string; label: string; n: number; adoptes: number; assemblee: string; detail?: string };

/** Barres horizontales triées par l'appelant ; un clic filtre la liste si onChoisir est donné. */
export function Barres({ items, onChoisir, actif }: { items: Barre[]; onChoisir?: (b: Barre) => void; actif?: string }) {
  const max = Math.max(1, ...items.map((b) => b.n));
  return (
    <ul class="barres">
      {items.map((b) => {
        const pct = b.n ? Math.round((100 * b.adoptes) / b.n) : 0;
        const corps = (
          <>
            <span class="lib" title={b.label}>
              {b.label}
              {b.detail && <span class="muted"> {b.detail}</span>}
            </span>
            <span class="piste" aria-hidden="true">
              <span class={`total ${classeAssemblee(b.assemblee)}`} style={{ width: `${(100 * b.n) / max}%` }}>
                <span class="adopte" style={{ width: `${b.n ? (100 * b.adoptes) / b.n : 0}%` }} />
              </span>
            </span>
            <span class="val">
              {num(b.n)} <span class="muted">· {pct} %</span>
            </span>
          </>
        );
        const titre = `${b.label} : ${num(b.n)} amendements, ${num(b.adoptes)} adoptés (${pct} %)`;
        return (
          <li key={b.cle} title={titre}>
            {onChoisir ? (
              <button aria-pressed={actif === b.cle} onClick={() => onChoisir(b)}>
                {corps}
              </button>
            ) : (
              <div>{corps}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export type Colonne = { cle: string; label: string; valeurs: Record<string, number> };

const H = 150;
const BAS = 20;
const HAUT = 10;
const GAUCHE = 40;

/** Colonnes empilées par assemblée sur une suite de périodes (semaines, années), avec
 *  info-bulle au survol. */
export function Colonnes({ colonnes, assemblees }: { colonnes: Colonne[]; assemblees: string[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [largeur, setLargeur] = useState(600);
  const [survol, setSurvol] = useState<number | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setLargeur(Math.max(280, e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  if (colonnes.length === 0) return <p class="empty">Aucune date de dépôt.</p>;

  const total = (c: Colonne) => assemblees.reduce((s, a) => s + (c.valeurs[a] ?? 0), 0);
  const max = Math.max(1, ...colonnes.map(total));
  const pas = (largeur - GAUCHE) / colonnes.length;
  const bar = Math.min(28, Math.max(1, pas - 2)); // 2 px d'écart entre colonnes
  const dx = (pas - bar) / 2;
  const y = (v: number) => HAUT + (H - BAS - HAUT) * (1 - v / max);
  const graduations = [0, Math.round(max / 2), max];
  const chaque = Math.ceil(colonnes.length / Math.max(1, Math.floor((largeur - GAUCHE) / 64)));
  const c = survol != null ? colonnes[survol] : null;

  return (
    <div class="colonnes" ref={ref} onMouseLeave={() => setSurvol(null)}>
      <svg width={largeur} height={H} role="img" aria-label="Amendements déposés par période">
        {graduations.map((g) => (
          <g key={g} class="grille">
            <line x1={GAUCHE} x2={largeur} y1={y(g)} y2={y(g)} />
            <text x={GAUCHE - 6} y={y(g) + 4} text-anchor="end">
              {num(g)}
            </text>
          </g>
        ))}
        {colonnes.map((col, i) => {
          let base = 0;
          return (
            <g key={col.cle} opacity={survol == null || survol === i ? 1 : 0.45}>
              {assemblees.map((a) => {
                const v = col.valeurs[a] ?? 0;
                if (!v) return null;
                const haut = y(base + v);
                const r = <rect key={a} class={classeAssemblee(a)} x={GAUCHE + i * pas + dx} y={haut} width={bar} height={Math.max(1, y(base) - haut - (base ? 1 : 0))} rx={Math.min(2, bar / 2)} />;
                base += v;
                return r;
              })}
              {i % chaque === 0 && (
                <text class="axe" x={GAUCHE + i * pas + pas / 2} y={H - 4} text-anchor="middle">
                  {col.label}
                </text>
              )}
              <rect class="cible" x={GAUCHE + i * pas} y={0} width={pas} height={H - BAS} onMouseEnter={() => setSurvol(i)} />
            </g>
          );
        })}
      </svg>
      {c && survol != null && (
        <div class="bulle" style={{ left: `${Math.min(largeur - 160, GAUCHE + survol * pas + pas / 2 + 8)}px` }}>
          <strong>{c.label}</strong>
          {assemblees.map((a) => (
            <span key={a}>
              <i class={`sw ${classeAssemblee(a)}`} /> {a} : {num(c.valeurs[a] ?? 0)}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

import { useState } from "preact/hooks";
import { num } from "./format";

// Pages numérotées autour de la page courante (1 … 4 5 [6] 7 8 … 120), avec saut direct :
// les listes de milliers d'amendements se parcourent sans cliquer cent fois.

function numeros(page: number, pages: number): (number | "…")[] {
  const garde = new Set([1, pages, page - 2, page - 1, page, page + 1, page + 2]);
  const out: (number | "…")[] = [];
  for (let n = 1; n <= pages; n++) {
    if (garde.has(n)) out.push(n);
    else if (out[out.length - 1] !== "…") out.push("…");
  }
  return out;
}

/** Tailles de page proposées pour les listes (amendements, scrutins) ; la première par défaut. */
export const TAILLES = [20, 50, 100, 200];

export function ParPage({ par, onPar }: { par: number; onPar: (n: number) => void }) {
  return (
    <select aria-label="Par page" value={String(par)} onChange={(e) => onPar(Number(e.currentTarget.value))}>
      {TAILLES.map((n) => (
        <option key={n} value={n}>
          {n} par page
        </option>
      ))}
    </select>
  );
}

export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (n: number) => void }) {
  const [saisie, setSaisie] = useState("");
  if (pages <= 1) return null;
  const aller = (n: number) => onPage(Math.min(pages, Math.max(1, n)));
  return (
    <nav class="pager" aria-label="Pages">
      <button disabled={page <= 1} onClick={() => aller(page - 1)} aria-label="Page précédente">
        ←
      </button>
      <span class="pages">
        {numeros(page, pages).map((n, i) =>
          n === "…" ? (
            <span key={`e${i}`} class="muted">
              …
            </span>
          ) : (
            <button key={n} aria-current={n === page ? "page" : undefined} onClick={() => aller(n)}>
              {num(n)}
            </button>
          ),
        )}
      </span>
      <button disabled={page >= pages} onClick={() => aller(page + 1)} aria-label="Page suivante">
        →
      </button>
      {pages > 7 && (
        <form
          class="saut"
          onSubmit={(e) => {
            e.preventDefault();
            const n = Number(saisie);
            if (n) aller(n);
            setSaisie("");
          }}
        >
          <input
            inputMode="numeric"
            value={saisie}
            onInput={(e) => setSaisie(e.currentTarget.value.replace(/\D/g, ""))}
            placeholder="page"
            aria-label={`Aller à la page (1 à ${pages})`}
          />
        </form>
      )}
    </nav>
  );
}

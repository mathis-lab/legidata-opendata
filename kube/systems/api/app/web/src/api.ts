import { useEffect, useState } from "preact/hooks";

export type Params = Record<string, string | number | null | undefined>;

export function url(path: string, params: Params = {}): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v != null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `${path}?${s}` : path;
}

export type Fetched<T> = { data: T | null; error: string | null; loading: boolean };

/** GET JSON, relancé quand l'URL change ; la réponse d'une URL périmée est ignorée. */
export function useFetch<T>(target: string | null): Fetched<T> {
  const [state, setState] = useState<Fetched<T>>({ data: null, error: null, loading: !!target });
  useEffect(() => {
    if (!target) return;
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    fetch(target)
      .then(async (r) => {
        if (r.ok) return r.json() as Promise<T>;
        const body = await r.json().catch(() => null);
        throw new Error(body?.detail ?? `HTTP ${r.status}`);
      })
      .then((data) => live && setState({ data, error: null, loading: false }))
      .catch((e: Error) => live && setState({ data: null, error: e.message, loading: false }));
    return () => {
      live = false;
    };
  }, [target]);
  return state;
}

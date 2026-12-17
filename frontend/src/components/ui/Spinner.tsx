export function Spinner() {
  return (
    <div role="status" aria-label="Cargando" aria-live="polite" className="inline-block w-5 h-5 border-2 border-slate-300 border-t-brand-600 rounded-full animate-spin"><span className="sr-only">Cargando…</span></div>
  );
}

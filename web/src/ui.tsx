import { useEffect, useId, useRef, useState } from "react";
import { LuArrowUpRight, LuHeadphones, LuX } from "react-icons/lu";
import { Series, StoreLink } from "./api";

const BADGES: Record<string, [string, string]> = {
  owned: ["Owned", "--ok"], preorder: ["Pre-order", "--info"], missing: ["Missing", "--warn"], wishlist: ["Wishlist", "--muted"],
  completed: ["Completed", "--ok"], ongoing: ["Ongoing", "--accent"], hiatus: ["Hiatus", "--warn"], dropped: ["Dropped", "--bad"],
};
export function Badge({ kind }: { kind: string }) {
  const [label, color] = BADGES[kind];
  return <span className="pill" style={{ "--c": `var(${color})` }}>{label}</span>;
}

const HUES = [252, 212, 188, 162, 8, 344, 288, 26, 318, 230];
export function Cover({ src, title, number, audio }: { audio?: boolean; src: string | null; title: string; number?: string }) {
  const [broken, setBroken] = useState("");
  let h = 0;
  for (const c of title) h = (h * 33 + c.charCodeAt(0)) >>> 0;
  return (
    <div className="cover" data-audio={audio || undefined}>
      {audio && <span className="audio-mark" role="img" aria-label="Audiobook"><LuHeadphones size="1em" /></span>}
      {src && broken !== src ? <img src={src} alt="" loading="lazy" onError={() => setBroken(src)} />
        : <div className="cover-art" style={{ "--h": HUES[h % HUES.length] }} aria-hidden="true">
            <svg viewBox="0 0 120 90" className="cover-motif">
              <circle cx={h % 2 ? 81 : 43} cy="39" r="24" fill="currentColor" opacity=".56" />
              {Array.from({ length: 9 }, (_, i) => <path key={i} fill="none" stroke="currentColor" strokeWidth="1.3"
                d={`M-5 ${45+i*5} Q${20+h%50} ${82+i*4} 72 ${48+i*5} T130 ${44+i*5}`} />)}
            </svg>
            <b>{title}</b>{number && <i>{number}</i>}</div>}
    </div>
  );
}

export function StoreLinks({ links, limit }: { links: StoreLink[]; limit?: number }) {
  if (!links.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {links.slice(0, limit).map((l) => (
        <a key={l.key} className="store" href={l.url} target="_blank" rel="noopener noreferrer"
          title={l.key === "audible-uk" ? l.name : l.kind === "search" ? `Search ${l.name}` : `Open on ${l.name}`}
          onClick={(e) => e.stopPropagation()}>{l.name}<LuArrowUpRight size={12} aria-hidden="true" /></a>
      ))}
    </div>
  );
}

/** One spine per expected volume, so gaps are visible at a glance. */
export function Spines({ series }: { series: Series }) {
  const { target, owned } = series.progress;
  if (!target) return null;
  if (target > 60)
    return <div className="h-1.5 rounded-full bg-raised overflow-hidden"><div className="h-full rounded-full bg-accent" style={{ width: `${(100 * owned) / target}%` }} /></div>;
  const state = new Map<number, string>();
  for (const v of series.volumes) {
    if (v.side_story) continue;
    if (v.status === "owned" || (v.status === "preorder" && state.get(v.number_milli) !== "owned")) state.set(v.number_milli, v.status);
  }
  const skipped = new Set(series.progress.side_slots);
  const slots: number[] = [];
  for (let n = 1000; slots.length < target; n += 1000) {
    if (!skipped.has(n)) slots.push(n);
  }
  for (const [number, status] of Object.entries(series.progress.split ?? {})) state.set(Number(number), status);
  const gaps = new Set(series.gaps.map((g) => g.number_milli));
  return (
    <div className="spines" aria-hidden="true">
      {slots.map((n) => <span key={n} className={gaps.has(n) ? "gap" : state.get(n) ?? ""} />)}
    </div>
  );
}

export function Progress({ series }: { series: Series }) {
  const p = series.progress;
  return <>{p.owned}{p.target ? ` / ${p.target}` : ""} owned{p.extras ? ` + ${p.extras} side` : ""}</>;
}

export function Drawer({ title, onClose, children, quiet = false }: { title: string; onClose: () => void; children: any; quiet?: boolean }) {
  const ref = useRef<HTMLDialogElement>();
  const dirty = useRef(false);
  const close = () => { if (!dirty.current || confirm("Discard your changes?")) onClose(); };
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    el.querySelector<HTMLElement>("[data-focus]")?.focus();
    document.documentElement.style.overflow = "hidden";
    return () => { document.documentElement.style.overflow = ""; if (el.open) el.close(); };
  }, []);
  return (
    <dialog ref={ref} className="drawer" aria-label={title} onCancel={(e) => { e.preventDefault(); close(); }}
      onInput={() => { dirty.current = !quiet; }} onMouseDown={(e) => e.target === ref.current && close()}>
      <div className="h-full flex flex-col">
        <header className="flex items-center justify-between gap-3 px-5 h-14 border-b border-line shrink-0">
          <h2 className="font-semibold truncate">{title}</h2>
          <button type="button" className="btn btn-sm btn-icon border-transparent" aria-label="Close" onClick={close}><LuX size={18} /></button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

export function Field({ label, error, hint, children, className = "" }: { label: string; error?: string; hint?: any; children: (p: any) => any; className?: string }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-sm font-medium mb-1">{label}</label>
      {children({ id, "aria-invalid": !!error || undefined, "aria-describedby": error || hint ? `${id}-h` : undefined })}
      {(error || hint) && <p id={`${id}-h`} className={`text-xs mt-1 ${error ? "text-bad" : "text-muted"}`}>{error || hint}</p>}
    </div>
  );
}

export function Seg({ value, options, onChange, label }: { value: string; options: [string, any][]; onChange: (v: any) => void; label: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([v, text]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{text}</button>)}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: any }) {
  return <div className="panel px-6 py-12 text-center"><h2 className="font-semibold mb-1">{title}</h2><div className="text-muted max-w-md mx-auto">{children}</div></div>;
}

export function PageHead({ title, sub, children }: { title: string; sub?: any; children?: any }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3 mb-5">
      <div><h1 className="page-title">{title}</h1>{sub && <p className="text-muted mt-0.5">{sub}</p>}</div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading">
      <div className="skeleton h-8 w-48 mb-6" />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-28" />)}</div>
      <div className="skeleton h-72" />
    </div>
  );
}

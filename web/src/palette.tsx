import { useEffect, useMemo, useRef, useState } from "react";
import { LuSearch } from "react-icons/lu";
import { MEDIA, ranges, Series, Volume } from "./api";
import { useApp, useData } from "./state";
import { Badge, Cover } from "./ui";

type Hit = { key: string; series: Series; volume?: Volume; number?: string };
export const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f'’]/g, "").toLowerCase();

function search(all: Series[], q: string): Hit[] {
  const text = fold(q).trim();
  if (!text) return all.slice(0, 8).map((s) => ({ key: `s${s.id}`, series: s }));
  const digits = q.replace(/[\s-]/g, "").toUpperCase();
  if (/^(\d{9}[\dX]|\d{13})$/.test(digits))
    return all.flatMap((s) => s.volumes.filter((v) => v.isbn13 === digits || v.isbn10 === digits).map((v) => ({ key: `v${v.id}`, series: s, volume: v })));
  const words = text.split(/\s+/).filter((w) => !["vol", "vol.", "volume", "v"].includes(w));
  const matches = (ws: string[]) => all.filter((s) => { const hay = fold(`${s.title} ${s.author} ${s.publisher}`); return ws.every((w) => hay.includes(w)); });
  const last = words.at(-1) ?? "", m = /^(?:v|vol\.?)?(\d{1,4}(?:\.\d+)?)$/.exec(last), out: Hit[] = [];
  if (m && words.length > 1)
    for (const s of matches(words.slice(0, -1))) {
      const vols = s.volumes.filter((v) => Number(v.number) === Number(m[1]));
      if (vols.length) out.push(...vols.map((v) => ({ key: `v${v.id}`, series: s, volume: v })));
      else out.push({ key: `n${s.id}`, series: s, number: m[1] });
    }
  out.push(...matches(words).map((s) => ({ key: `s${s.id}`, series: s })));
  return out.slice(0, 12);
}

export function Palette({ onClose }: { onClose: () => void }) {
  const { go, open } = useApp();
  const { series } = useData();
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const ref = useRef<HTMLDialogElement>();
  const hits = useMemo(() => search(series, q), [series, q]);
  useEffect(() => { const el = ref.current; el.showModal(); el.querySelector<HTMLElement>("[data-focus]")?.focus(); return () => { if (el.open) el.close(); }; }, []);
  useEffect(() => { ref.current.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [at]);
  const choose = (h?: Hit) => {
    if (!h) return;
    onClose();
    go(`/series/${h.series.id}`);
    if (h.volume) open({ kind: "volume", volume: h.volume, series: h.series });
  };
  const keys = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(hits.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
    if (e.key === "Enter") { e.preventDefault(); choose(hits[at]); }
  };
  return (
    <dialog ref={ref} className="palette" aria-label="Search" onCancel={(e) => { e.preventDefault(); onClose(); }} onMouseDown={(e) => e.target === ref.current && onClose()}>
      <div className="flex items-center gap-3 px-4 border-b border-line">
        <LuSearch className="text-muted shrink-0" size={18} />
        <input className="w-full h-13 bg-transparent outline-none text-base" placeholder="Title, author, “frieren 7”, or an ISBN" aria-label="Search" data-focus autoComplete="off"
          role="combobox" aria-expanded="true" aria-controls="hits" aria-activedescendant={hits[at] ? `hit-${at}` : undefined} value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }} onKeyDown={keys} />
        <button className="btn btn-sm border-transparent text-muted sm:hidden" onClick={onClose}>Close</button>
      </div>
      <ul id="hits" role="listbox" className="max-h-[60vh] overflow-y-auto p-2">
        {hits.map((h, i) => {
          const own = h.series.volumes.filter((v) => v.status === "owned").map((v) => v.number_milli);
          return (
            <li key={h.key} id={`hit-${i}`} role="option" aria-selected={i === at} className="flex items-center gap-3 p-2 rounded-lg cursor-pointer aria-selected:bg-raised" onMouseMove={() => setAt(i)} onClick={() => choose(h)}>
              <span className="w-8 shrink-0"><Cover audio={h.series.media_type === "audiobook"} src={h.volume?.cover ?? h.series.cover} title={h.series.title} /></span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium truncate">{h.series.title}</span>
                <span className="block text-sm text-muted truncate">{(h.volume || h.number) && !h.series.single && <span className="text-ink font-medium">Vol. {h.volume?.number ?? h.number} · </span>}{h.series.single ? [h.series.author, MEDIA[h.series.media_type]].filter(Boolean).join(" · ") : own.length ? `you own ${ranges(own)}` : "none owned"}{!!h.series.gaps.length && ` · missing ${ranges(h.series.gaps.map((g) => g.number_milli))}`}</span>
              </span>
              {h.volume || h.series.single && h.series.volumes[0] ? <Badge kind={(h.volume ?? h.series.volumes[0]).status} /> : h.number ? <span className="pill" style={{ "--c": "var(--warn)" }}>Not owned</span> : <span className="text-xs text-muted hidden sm:block">{MEDIA[h.series.media_type]}</span>}
            </li>
          );
        })}
        {!hits.length && <li className="p-6 text-center text-muted">{series.length ? "Nothing on your shelf matches." : "Your shelf is empty."}</li>}
      </ul>
    </dialog>
  );
}

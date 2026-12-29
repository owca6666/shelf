import { useState } from "react";
import { LuChevronDown, LuChevronUp, LuX } from "react-icons/lu";
import { api, MEDIA, Media, plural, Series } from "./api";
import { useApp, useData } from "./state";
import { Cover, Field } from "./ui";

/** One book on its own (perhaps in two formats), so it can become part of a series. */
export const isOneBook = (s: Series) => s.volumes.length > 0 && new Set(s.volumes.map((v) => v.number_milli)).size === 1;

/** "Harry Potter i…", "Harry Potter i…" -> "Harry Potter" */
function commonName(titles: string[]): string {
  if (titles.length < 2) return "";
  const words = titles.map((t) => t.split(/\s+/)), out: string[] = [];
  for (let i = 0; words.every((w) => w[i] && w[i].toLowerCase() === words[0][i].toLowerCase()); i++) out.push(words[0][i]);
  while (out.length && (out.at(-1)!.length < 3 || /^(and|the|oraz)$/i.test(out.at(-1)!))) out.pop();
  const name = out.join(" ").replace(/[\s.,:;–-]+$/, "");
  return name.length >= 4 ? name : "";
}

export function GroupForm({ books, onDone }: { books: Series[]; onDone?: () => void }) {
  const { open, reload, toast, go } = useApp(), { series } = useData();
  const ids = new Set(books.map((b) => b.id));
  const targets = series.filter((s) => !ids.has(s.id) && !s.single);
  const [target, setTarget] = useState(books.length === 1 && targets.length ? String(targets[0].id) : "");
  const nextFor = (id: string) => { const t = series.find((s) => String(s.id) === id); return t ? t.progress.next_number_milli / 1000 : 1; };
  const number = (list: Series[], from: number) => list.map((book, i) => ({ book, n: String(from + i) }));
  const [rows, setRows] = useState(() => number([...books].sort((a, b) => (a.volumes[0].release_date ?? "9").localeCompare(b.volumes[0].release_date ?? "9") || a.id - b.id), nextFor(target)));
  const [f, setF] = useState(() => ({ title: commonName(books.map((b) => b.title)), media_type: books[0].media_type as Media, status: "ongoing" }));
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const set = (k: string) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  // Moving a book swaps places but leaves the numbers in order.
  const move = (i: number, by: number) => setRows((r) => { const x = [...r], a = x[i].book; x[i] = { ...x[i], book: x[i + by].book }; x[i + by] = { ...x[i + by], book: a }; return x; });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const s: Series = await api("series/group", "POST", { items: rows.map((r) => ({ series_id: r.book.id, number: r.n })), ...(target ? { target_id: Number(target) } : f) });
      await reload();
      open(null);
      onDone?.();
      go(`/series/${s.id}`);
      toast(target ? `Added to ${s.title}` : `Created ${s.title}`);
    } catch (x) { setError((x as Error).message); setBusy(false); }
  };
  return (
    <form className="flex-1 min-h-0 flex flex-col" onSubmit={submit}>
      <div className="flex-1 overflow-y-auto overscroll-contain px-5 py-5 space-y-4">
        {!!targets.length && (
          <Field label="Put them in">
            {(p) => <select {...p} className="field" value={target} onChange={(e) => { setTarget(e.target.value); setRows((r) => number(r.map((x) => x.book), nextFor(e.target.value))); }}><option value="">A new series</option>{targets.map((t) => <option key={t.id} value={t.id}>{t.title} · {MEDIA[t.media_type]}</option>)}</select>}
          </Field>
        )}
        {!target && (
          <>
            <Field label="Series name">{(p) => <input {...p} className="field" required data-focus value={f.title} onChange={set("title")} />}</Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Type">{(p) => <select {...p} className="field" value={f.media_type} onChange={set("media_type")}>{Object.entries(MEDIA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
              <Field label="Status" hint={f.status === "completed" ? "Its length is set from the highest number" : undefined}>{(p) => <select {...p} className="field" value={f.status} onChange={set("status")}><option value="ongoing">Ongoing</option><option value="completed">Completed</option><option value="hiatus">Hiatus</option></select>}</Field>
            </div>
          </>
        )}
        <div>
          <p className="text-sm font-medium">Order</p>
          <p className="text-xs text-muted mb-2">Use the arrows, or type a number. Decimals such as 2.5 work for side stories.</p>
          <ol className="border border-line rounded-lg divide-y divide-line">
            {rows.map((r, i) => (
              <li key={r.book.id} className="flex items-center gap-2.5 p-2.5">
                <input className="field w-16 text-center shrink-0" required inputMode="decimal" aria-label={`Number of ${r.book.title}`} value={r.n} onChange={(e) => setRows((x) => x.map((y, j) => (j === i ? { ...y, n: e.target.value } : y)))} />
                <span className="w-8 shrink-0"><Cover audio={r.book.media_type === "audiobook"} src={r.book.cover} title={r.book.title} /></span>
                <span className="min-w-0 flex-1"><span className="block font-medium truncate">{r.book.title}</span><span className="block text-sm text-muted truncate">{r.book.author}</span></span>
                {rows.length > 1 && <>
                  <button type="button" className="btn btn-sm btn-icon" aria-label={`Move ${r.book.title} up`} disabled={!i} onClick={() => move(i, -1)}><LuChevronUp size={16} /></button>
                  <button type="button" className="btn btn-sm btn-icon" aria-label={`Move ${r.book.title} down`} disabled={i === rows.length - 1} onClick={() => move(i, 1)}><LuChevronDown size={16} /></button>
                </>}
              </li>
            ))}
          </ol>
        </div>
        <p className="text-sm text-muted">Prices, dates, covers and notes stay with each book. You can take a book out again later.</p>
      </div>
      <footer className="border-t border-line px-5 py-3 shrink-0">
        {error && <p role="alert" className="text-sm text-bad mb-2">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : target ? "Add to series" : "Create series"}</button>
      </footer>
    </form>
  );
}

/** Appears while choosing books in the library. */
export function SelectBar({ chosen, onClear }: { chosen: Series[]; onClear: () => void }) {
  const { open } = useApp();
  return (
    <div className="fixed z-20 inset-x-3 bottom-20 md:bottom-6 flex justify-center pointer-events-none">
      <div className="panel pointer-events-auto flex items-center gap-3 p-2.5 pl-4" style={{ boxShadow: "var(--shadow)" }} role="region" aria-label="Chosen books">
        <span className="text-sm font-medium" aria-live="polite">{chosen.length ? `${plural(chosen.length, "book")} chosen` : "Choose books"}</span>
        <button className="btn btn-sm btn-primary" disabled={!chosen.length} onClick={() => open({ kind: "group", books: chosen, onDone: onClear })}>Make a series</button>
        <button className="btn btn-sm btn-icon" aria-label="Stop choosing" onClick={onClear}><LuX size={16} /></button>
      </div>
    </div>
  );
}

import { useEffect, useState } from "react";
import { LuSearch } from "react-icons/lu";
import { api, MEDIA, plural, ranges, Series } from "./api";
import { useApp } from "./state";

export interface Candidate { index: number; name: string; media: "light_novel" | "manga" | null; part: number; best: boolean; provider: string; edition: string; page: string; numbers: number[]; upcoming: number }
interface Found { status: string; candidates: Candidate[]; problems: string[] }

export function summary(r: { added: number; isbns: number; dates: number; moved: number }): string {
  const parts = [r.added && plural(r.added, "volume") + " added", r.isbns && plural(r.isbns, "ISBN") + " filled in", r.dates && plural(r.dates, "date") + " filled in", r.moved && plural(r.moved, "date") + " changed"].filter(Boolean);
  return parts.length ? parts.join(", ") : "Everything was already up to date";
}

/** Covers and some dates arrive a little later, from a background job. Show them when they do. */
export async function follow(app: any) {
  let job: any;
  for (let i = 0; i < 60; i++) {
    await new Promise((r) => setTimeout(r, 2000));
    try { job = await api("lookup/refresh"); if (!job.running) break; } catch { return; }
  }
  await app.reload();
  return job;
}

/** Runs after a series is added: fills it in if one list clearly matches, otherwise asks. */
export async function autoFind(app: any, series: Series) {
  app.toast("Finding volumes and release dates…");
  try {
    const r = await api(`series/${series.id}/find`, "POST", { auto: true });
    if (r.status === "applied") { await app.reload(); app.toast(summary(r.report)); follow(app); }
    else if (r.status === "choose") app.open({ kind: "find", series, found: r });
    else app.toast(r.problems[0] ? `No volumes found. ${r.problems[0]}.` : "No volume list found for this title. Add volumes by hand.", true);
  } catch (e) { app.toast((e as Error).message, true); }
}

export function FindForm({ series, found }: { series: Series; found?: Found }) {
  const app = useApp(), { open, reload, toast } = app;
  const [title, setTitle] = useState(series.title), [res, setRes] = useState<Found | null>(found ?? null), [busy, setBusy] = useState(""), [error, setError] = useState("");
  const run = async (what: string, work: () => Promise<void>) => { setBusy(what); setError(""); try { await work(); } catch (e) { setError((e as Error).message); } setBusy(""); };
  const search = () => run("search", async () => setRes(await api(`series/${series.id}/find`, "POST", { title })));
  const use = (c: Candidate) => run(`use${c.index}`, async () => { const r = await api(`series/${series.id}/source`, "POST", { index: c.index }); await reload(); open(null); toast(summary(r.report)); follow(app); });
  useEffect(() => { if (!found) search(); }, []);
  return (
    <div className="flex-1 overflow-y-auto overscroll-contain px-5 py-5 space-y-4">
      <p className="text-sm text-muted">Pick the list that matches your books. Shelf adds the volumes you don't have to your wishlist and fills in blank ISBNs and dates. Anything you entered stays as it is.</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); search(); }}>
        <input className="field" aria-label="Title to search for" value={title} onChange={(e) => setTitle(e.target.value)} />
        <button className="btn" disabled={!!busy || !title.trim()}><LuSearch size={15} />{busy === "search" ? "Searching…" : "Search"}</button>
      </form>
      {error && <p role="alert" className="text-sm text-bad">{error}</p>}
      {busy === "search" && <div className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-20" />)}</div>}
      {busy !== "search" && res && (
        <ul className="space-y-2">
          {res.candidates.map((c) => (
            <li key={c.index} className={`panel p-3.5 flex items-center gap-3 ${c.best ? "border-accent" : ""}`}>
              <div className="min-w-0 flex-1">
                <p className="font-medium">{c.name}{c.part > 0 && ` (list ${c.part + 1})`}</p>
                <p className="text-sm text-muted">{c.edition} edition · {c.media ? `${MEDIA[c.media]} · ` : ""}{c.numbers.length === 1 ? "Volume" : "Volumes"} {ranges(c.numbers)}{c.upcoming > 0 && <span className="text-info"> · {c.upcoming} upcoming</span>}</p>
                <p className="text-xs text-muted mt-0.5">{c.provider}{c.page && `: ${c.page}`}</p>
              </div>
              <button className={`btn btn-sm ${c.best ? "btn-primary" : ""}`} disabled={!!busy} onClick={() => use(c)}>{busy === `use${c.index}` ? "Adding…" : "Use this"}</button>
            </li>
          ))}
        </ul>
      )}
      {busy !== "search" && res && !res.candidates.length && <p className="text-muted">{res.problems[0] ? `${res.problems[0]}. ` : "Nothing found. "}Try a shorter title, or the title printed on the cover.</p>}
    </div>
  );
}

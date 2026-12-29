import { useEffect, useState } from "react";
import { LuSearch, LuHeadphones, LuArrowUpRight } from "react-icons/lu";
import { api, plural, Series, shortDate } from "./api";
import { Link, useApp, useData } from "./state";
import { BuySeries } from "./BuySeries";
import { follow } from "./find";
import { Cover, Drawer, Field } from "./ui";

interface Match {
  id: string; name: string; language?: string; ordering?: string; count?: number; via?: string;
}
interface Subscription {
  name: string; url: string | null; latest: string; next: string; date: string | null; ended: boolean;
}

function WatchRow({ s, refreshing }: { s: Series; refreshing: boolean }) {
  const { upcoming } = useData(), { toast, reload } = useApp();
  const [busy, setBusy] = useState(false);
  const dated = s.volumes.filter((v) => v.release_date).sort((a, b) => a.release_date!.localeCompare(b.release_date!));
  const latest = dated.filter((v) => v.release_date! < upcoming.today).at(-1);
  const next = dated.find((v) => v.release_date! >= upcoming.today && v.status !== "owned" && !s.hidden.includes(v.number)
    && (v.status === "preorder" || (s.status !== "completed" && s.status !== "dropped")));
  const refresh = async () => {
    setBusy(true);
    try {
      const report = await api("audio/series", "POST", { refresh: s.id });
      await reload();
      void follow({ reload });
      toast(report.added || report.dates ? report.added + " new, " + report.dates + " dates updated" : "No release changes");
    } catch (e) { toast((e as Error).message, true); }
    finally { setBusy(false); }
  };
  return <li className="flex flex-wrap justify-between gap-3 py-3 items-center">
    <Link to={"/series/" + s.id} className="w-16 shrink-0" data-media="audiobook" aria-label={s.title}>
      <Cover audio src={s.cover} title={s.title} />
    </Link>
    <div className="min-w-0 flex-1">
      <Link className="font-semibold hover:text-accent" to={"/series/" + s.id}>{s.title}</Link>
      <p className="text-sm text-muted">{s.status === "completed" ? "Ended" : !s.auto_update || s.status === "dropped" ? "Paused" : "Following"} &middot; Checked {shortDate(s.source?.checked)}</p>
      {latest && <p className="text-sm text-muted">Latest &middot; {latest.title || "Vol. " + latest.number} &middot; {shortDate(latest.release_date)}</p>}
      <p className="text-sm text-accent">{next ? "Next release - " + (next.title || "Vol. " + next.number) + " / " + shortDate(next.release_date) : "No upcoming date listed"}</p>
      {!!s.source?.changes?.length && <details className="text-sm mt-1"><summary>Recent changes</summary>
        {s.source.changes.map((line, i) => <p key={i}>{line}</p>)}</details>}
    </div>
    <div className="flex flex-wrap gap-2">
      <BuySeries series={s} compact />
      <a className="btn btn-sm" target="_blank" rel="noopener noreferrer" href={s.source?.audible || "https://www.audible.co.uk/search?keywords=" + encodeURIComponent(s.title)}>Audible <LuArrowUpRight size={13} /></a>
      <button className="btn btn-sm" disabled={busy || refreshing} onClick={refresh}>{busy ? "Checking..." : "Refresh"}</button>
    </div>
  </li>;
}

interface Version {
  id: string; narrator: string; edition?: string; release_date: string | null;
}
interface Guide {
  token: string; name: string; author: string; skipped: number;
  rows: { number: string; title: string; versions: Version[] }[];
}

export function AudioSearch() {
  const { series, upcoming } = useData(), { go, reload, toast } = useApp();
  const [job, setJob] = useState<{ running: boolean; total: number; done: number; message: string } | null>(null);
  const refreshing = !!job?.running;
  useEffect(() => {
    let live = true;
    const check = async () => {
      try {
        const status = await api("audio/refresh");
        if (!live) return;
        setJob(status);
        if (refreshing && !status.running) await reload();
      } catch (e) {
        if (live && refreshing) { setJob(null); toast((e as Error).message, true); }
      }
    };
    if (!job) void check();
    const timer = refreshing ? setInterval(check, 2000) : undefined;
    return () => { live = false; clearInterval(timer); };
  }, [refreshing]);
  const refreshAll = async () => {
    setJob({ running: true, total: 0, done: 0, message: "" });
    try { setJob(await api("audio/refresh", "POST")); }
    catch (e) { setJob(null); toast((e as Error).message, true); }
  };
  const [q, setQ] = useState(""), [searched, setSearched] = useState("");
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [target, setTarget] = useState(""), [audible, setAudible] = useState<string | null>(null);
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [guide, setGuide] = useState<Guide | null>(null), [choices, setChoices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try { await work(); } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  const search = (text: string, link: string | null = null) => {
    if (busy || text.length < 2) return;
    const pasted = /^(https?:\/\/|www\.)/i.test(text);
    const term = pasted ? text.split(/[?#]/)[0] : text;
    setQ(term);
    setMatches(null);
    setAudible(link || (pasted ? term : null));
    setSearched(term);
    run(async () => setMatches(await api<Match[]>("audio/series?q=" + encodeURIComponent(term))));
  };
  const preview = (id: string) => run(async () => {
    setChoices({});
    setTarget("");
    setGuide(await api<Guide>("audio/series?id=" + encodeURIComponent(id)));
  });
  const track = () => guide && run(async () => {
    const saved = await api<Series>("audio/series", "POST", { token: guide.token, choices, audible, target: target ? Number(target) : null });
    await reload();
    setGuide(null);
    if (!subscriptions.length) go("/series/" + saved.id);
    else { setMatches(null); setSearched(""); setQ(""); }
    void follow({ reload });
    toast("Tracking " + saved.title);
  });
  const unlinked = series.filter((s) => !s.source && !s.single && s.media_type === "audiobook");
  const linked = series.filter((s) => s.source?.slug && s.media_type === "audiobook");
  const active = linked.filter((s) => s.auto_update && s.status !== "dropped").length;
  return (
    <section className="panel p-4 sm:p-5 mb-5">
      <form onSubmit={(e) => { e.preventDefault(); search(q.trim()); }}>
        <Field label="Find an audiobook series" hint="Search AudioSilo Meta by series or book title. You can also paste an Audible UK or US series link to search its title.">
          {(p) => <div className="flex gap-2">
            <input {...p} type="search" className="field min-w-0" placeholder="e.g. Dungeon Crawler Carl"
              disabled={busy} value={q} maxLength={1000} onChange={(e) => { setQ(e.target.value); setMatches(null); setSearched(""); setError(""); }} />
            <button className="btn btn-primary" disabled={busy || q.trim().length < 2}><LuSearch size={16} />{busy && !guide ? "Searching..." : "Search"}</button>
          </div>}
        </Field>
      </form>
      <details className="text-sm mt-3">
        <summary className="text-accent">Review subscriptions from Audiobook Series Tracker</summary>
        <p className="text-muted my-2">Choose audiobook-subscriptions.csv, then search and confirm each match. The file lists titles and dates, not volume numbers.</p>
        <input type="file" className="max-w-full" accept=".csv" disabled={busy} aria-label="Subscriptions CSV" onChange={(e) => {
          const file = e.target.files[0];
          if (file) run(async () => {
            setSubscriptions([]);
            if (file.size > 1000000) throw new Error("Choose a CSV under 1 MB");
            setSubscriptions(await api<Subscription[]>("audio/series", "POST", { csv: await file.text() }));
          });
        }} />
        {!!subscriptions.length && <div className="mt-3">
          <button className="btn btn-sm" onClick={() => setSubscriptions([])}>Close list</button>
          <ul className="max-h-60 overflow-y-auto divide-y divide-line">{subscriptions.map((sub, i) => {
            const saved = linked.find((s) => sub.url ? sub.url === s.source?.audible : sub.name === s.title);
            return <li key={i} className="flex justify-between items-center gap-2 py-2">
              <div><strong>{sub.name}</strong>{sub.ended && " (ended)"}
                {sub.latest && <p>Latest - {sub.latest}</p>}
                {sub.next && <p>Next - {sub.next} {shortDate(sub.date)}</p>}</div>
              {saved ? <Link className="text-accent" to={"/series/" + saved.id}>Tracked</Link> :
                <button className="btn btn-sm" disabled={busy} onClick={() => search(sub.name, sub.url)}>Search</button>}
            </li>;
          })}</ul>
        </div>}
      </details>
      {error && !guide && <p role="alert" className="text-bad mt-3">{error}</p>}
      {matches && <div aria-live="polite" className="mt-4">
        <p className="text-sm text-muted">{matches.length ? plural(matches.length, "match", "matches") : "No matches. Try another spelling or use Track audiobook to add it manually."}</p>
        <ul className="divide-y divide-line max-h-96 overflow-y-auto">
          {matches.map((m) => {
            const saved = linked.find((s) => s.source?.slug === m.id);
            return <li key={m.id} className="flex gap-3 items-center justify-between py-3">
              <div className="min-w-0"><strong>{m.name}</strong>
                <p className="text-sm text-muted">{[m.language?.toUpperCase(), m.ordering, m.count == null ? m.via : plural(m.count, "title")].filter(Boolean).join(" / ")}</p>
              </div>
              {saved ? <Link className="btn btn-sm" to={"/series/" + saved.id}>Open series</Link>
                : <button className="btn btn-sm" disabled={busy} onClick={() => preview(m.id)}>Preview</button>}
            </li>;
          })}
        </ul>
      </div>}
      {searched && !/^(https?:\/\/|www\.)/i.test(searched) && <a href={"https://www.audible.co.uk/search?keywords=" + encodeURIComponent(searched)}
        className="inline-flex gap-1 items-center mt-3 text-accent text-sm" target="_blank" rel="noopener noreferrer">Check Audible UK <LuArrowUpRight size={15} /></a>}
      {!searched && !!linked.length && <details className="mt-3 border-t border-line pt-1">
        <summary className="py-2 font-semibold hover:text-accent">Tracked series ({linked.length})</summary>
        <div className="flex flex-wrap gap-3 items-center py-2">
          <button className="btn btn-sm" disabled={!active || refreshing} onClick={refreshAll}>
            {refreshing ? "Refreshing..." : "Refresh all"}
          </button>
          <span role="status" className="text-sm text-muted">
            {refreshing ? (job?.total ? job.done + " of " + job.total + " checked" : "Starting...") : job?.message || (active + " active series")}
            {active < linked.length && " / " + (linked.length - active) + " paused or dropped"}
          </span>
        </div>
        <ul className="divide-y divide-line max-h-96 overflow-y-auto">{linked.map((s) => <WatchRow key={s.id} s={s} refreshing={refreshing} />)}</ul>
      </details>}
      {guide && <Drawer title="Preview audiobook series" onClose={() => { if (!busy) { setGuide(null); setError(""); } }}>
        <div className="flex-1 overflow-y-auto p-5">
          <h2 className="text-xl font-semibold">{guide.name}</h2>
          <p className="text-muted">{guide.author}</p>
          {!!unlinked.length && <Field label="Save to" hint="Linking preserves your existing volumes and only adds missing numbers.">
            {(p) => <select {...p} className="field" value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">New audiobook series</option>
              {unlinked.map((s) => <option key={s.id} value={s.id}>Link to {s.title}</option>)}
            </select>}
          </Field>}
          <p className="mt-3 text-sm">Add these recordings to your wishlist. Shelf checks for new volumes during automatic updates. Dates may vary by country.</p>
          {!!guide.skipped && <p className="mt-2 text-warn text-sm">{guide.skipped} skipped due to missing recordings, duplicate numbers or unsupported numbering.</p>}
          {!guide.rows.length && <p className="mt-4">No numbered recordings are available yet.</p>}
          <ol className="divide-y divide-line mt-4">{guide.rows.map((row) => {
            const v = row.versions.find((x) => x.id === choices[row.number]) ?? row.versions[0];
            return <li className="py-3" key={row.number}>
              <p className="font-medium">{row.number}. {row.title}</p>
              {row.versions.length > 1 ? <select className="field mt-1" aria-label={"Recording for " + row.title} value={v.id}
                onChange={(e) => setChoices({ ...choices, [row.number]: e.target.value })}>
                {row.versions.map((x) => <option key={x.id} value={x.id}>{[x.narrator || x.id, x.edition, shortDate(x.release_date)].filter(Boolean).join(" / ")}</option>)}
              </select> : <p className="text-sm text-muted">{[v.narrator, v.edition].filter(Boolean).join(" / ")}</p>}
              <p className={v.release_date && v.release_date >= upcoming.today ? "text-accent text-sm" : "text-muted text-sm"}>{shortDate(v.release_date) || "Date unknown"}</p>
            </li>;
          })}</ol>
        </div>
        <footer className="border-t border-line p-5">
          {error && <p role="alert" className="text-bad mb-2">{error}</p>}
          <button className="btn btn-primary" disabled={busy || !guide.rows.length} onClick={track}><LuHeadphones size={16} />{busy ? "Adding..." : "Track series (" + guide.rows.length + ")"}</button>
        </footer>
      </Drawer>}
    </section>
  );
}

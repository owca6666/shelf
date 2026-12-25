import { useEffect, useRef, useState } from "react";
import { LuChevronDown, LuChevronUp, LuDownload, LuPlus, LuTrash2, LuUpload } from "react-icons/lu";
import { api, ApiError, plural, Store } from "../api";
import { Link, useApp, useData } from "../state";
import { Field, PageHead } from "../ui";

export async function loadSample({ reload, toast }: any) {
  try { await api("sample", "POST"); await reload(); toast("Sample data added"); } catch (e) { toast((e as Error).message, true); }
}
const Section = ({ title, note, children }: { title: string; note?: any; children: any }) => (
  <section className="panel p-4 sm:p-5 mb-3"><h2 className="font-semibold">{title}</h2>{note && <p className="text-sm text-muted mt-0.5">{note}</p>}<div className="mt-4">{children}</div></section>
);

const PRICE_HINT: Record<string, string> = {
  PL: "Świat Książki, in złoty.",
  GB: "The cheaper of Travelling Man and Books2Door, in pounds. They don't sell Polish editions.",
  both: "Polish editions from Świat Książki, everything else from the UK shops.",
};

function General() {
  const { reload, toast } = useApp(), { settings } = useData();
  const [currency, setCurrency] = useState(settings.currency);
  const [domains, setDomains] = useState<string[]>([settings.amazon_domain]), [regions, setRegions] = useState<Record<string, string>>({});
  useEffect(() => { api("settings").then((r) => { setDomains(r.amazon_domains); setRegions(r.regions); }).catch(() => {}); }, []);
  const save = async (s) => { try { await api("settings", "PUT", { settings: s }); await reload(); toast("Settings saved"); } catch (e) { toast((e as Error).message, true); setCurrency(settings.currency); } };
  return (
    <Section title="General">
      <div className="grid sm:grid-cols-2 gap-4 max-w-xl">
        <Field label="Where you buy" hint="Sets the shops, currency and which editions Shelf looks for.">{(p) => <select {...p} className="field" value={settings.region} onChange={(e) => confirm(`Switch to ${regions[e.target.value]}? This replaces your list of bookshops and your main currency. Your books and prices stay as they are.`) && save({ region: e.target.value })}>{Object.entries(regions).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}</Field>
        <Field label="Shop prices from" hint={PRICE_HINT[settings.prices_from]}>{(p) => <select {...p} className="field" value={settings.prices_from} onChange={(e) => save({ prices_from: e.target.value })}><option value="PL">Poland</option><option value="GB">United Kingdom</option><option value="both">Both</option></select>}</Field>
        <Field label="Main currency" hint="Totals cover this currency. Others are listed separately and never converted.">{(p) => <input {...p} className="field uppercase" maxLength={3} value={currency} onChange={(e) => setCurrency(e.target.value)} onBlur={() => currency.toUpperCase() !== settings.currency && save({ currency })} />}</Field>
        <Field label="Amazon region">{(p) => <select {...p} className="field" value={settings.amazon_domain} onChange={(e) => save({ amazon_domain: e.target.value })}>{domains.map((d) => <option key={d}>{d}</option>)}</select>}</Field>
      </div>
    </Section>
  );
}

function Stores() {
  const { reload, toast } = useApp(), { stores } = useData();
  const [list, setList] = useState<Store[]>(stores), [editing, setEditing] = useState(-1), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const changed = JSON.stringify(list) !== JSON.stringify(stores);
  const edit = (i: number, patch: Partial<Store>) => setList((l) => l.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  const move = (i: number, by: number) => { setEditing(-1); setList((l) => { const n = [...l]; [n[i], n[i + by]] = [n[i + by], n[i]]; return n; }); };
  const save = async () => {
    setBusy(true); setError("");
    try { const r = await api("settings", "PUT", { stores: list }); await reload(); setList(r.stores); setEditing(-1); toast("Bookshops saved"); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  return (
    <Section title="Bookshops" note="Enabled shops appear as buttons, in this order.">
      <ul className="border border-line rounded-lg divide-y divide-line">
        {list.map((s, i) => (
          <li key={s.key ?? `new${i}`} className="p-3">
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-2.5 font-medium flex-1 min-w-0"><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" checked={s.enabled} onChange={(e) => edit(i, { enabled: e.target.checked })} /><span className="truncate">{s.name || "New bookshop"}</span></label>
              <button className="btn btn-sm btn-icon" aria-label={`Move ${s.name} up`} disabled={!i} onClick={() => move(i, -1)}><LuChevronUp size={16} /></button>
              <button className="btn btn-sm btn-icon" aria-label={`Move ${s.name} down`} disabled={i === list.length - 1} onClick={() => move(i, 1)}><LuChevronDown size={16} /></button>
              <button className="btn btn-sm" aria-expanded={editing === i} onClick={() => setEditing(editing === i ? -1 : i)}>Edit</button>
            </div>
            {editing === i && (
              <div className="space-y-3 mt-3">
                <Field label="Name">{(p) => <input {...p} className="field" value={s.name} onChange={(e) => edit(i, { name: e.target.value })} />}</Field>
                <Field label="Search link">{(p) => <input {...p} className="field font-mono text-xs" value={s.search_template} onChange={(e) => edit(i, { search_template: e.target.value })} />}</Field>
                <Field label="Product link (optional)" hint="Used instead of search when the volume has everything the link needs.">{(p) => <input {...p} className="field font-mono text-xs" value={s.product_template} onChange={(e) => edit(i, { product_template: e.target.value })} />}</Field>
                <button className="btn btn-sm btn-danger" onClick={() => { setEditing(-1); setList((l) => l.filter((_, j) => j !== i)); }}><LuTrash2 size={14} />Remove</button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted mt-3">Placeholders: <code>{"{query}"}</code> is the ISBN, or the title and volume when there isn't one. <code>{"{title_query}"}</code> is always the title and volume. <code>{"{series}"}</code> is the title alone. Also <code>{"{isbn13}"}</code>, <code>{"{isbn10}"}</code>, <code>{"{asin}"}</code> and <code>{"{amazon}"}</code> (your region).</p>
      {error && <p role="alert" className="text-sm text-bad mt-3">{error}</p>}
      <div className="flex flex-wrap gap-2 mt-4">
        <button className="btn btn-primary" disabled={!changed || busy} onClick={save}>Save bookshops</button>
        <button className="btn" onClick={() => { setList((l) => [...l, { name: "", enabled: true, search_template: "https://", product_template: "" }]); setEditing(list.length); }}><LuPlus size={15} />Add bookshop</button>
        <button className="btn" onClick={async () => { try { setList(await api("stores/defaults")); setEditing(-1); } catch (e) { setError((e as Error).message); } }}>Restore defaults</button>
      </div>
    </Section>
  );
}

function Lookups() {
  const { reload, toast } = useApp(), { settings } = useData();
  const [job, setJob] = useState<any>(null);
  const off = useData().series.filter((x) => !x.auto_update);
  const running = !!job?.running;
  useEffect(() => { api("lookup/refresh").then(setJob).catch(() => {}); }, []);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(async () => { try { const j = await api("lookup/refresh"); setJob(j); if (!j.running) reload(); } catch { /* next tick */ } }, 1500);
    return () => clearInterval(t);
  }, [running]);
  const auto = async (e) => { try { await api("settings", "PUT", { settings: { auto_lookup: e.target.checked } }); await reload(); } catch (x) { toast((x as Error).message, true); } };
  const start = (path: string) => async () => { try { setJob(await api(path, "POST")); } catch (e) { toast((e as Error).message, true); } };
  return (
    <Section title="Updates" note="Finds new volumes, ISBNs, release dates and missing covers. Dates you typed yourself are never changed. Prices are only checked when you ask.">
      <label className="flex items-center gap-2.5 text-sm font-medium"><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" checked={settings.auto_lookup} onChange={auto} />Look for new volumes, dates and covers once a day</label>
      <p className="text-sm text-muted mt-2">{off.length ? <>Left out: {off.map((x, i) => <span key={x.id}>{i > 0 && ", "}<Link to={`/series/${x.id}`} className="text-accent">{x.title}</Link></span>)}.</> : "To leave a series out, open it and choose Edit."}</p>
      <div className="flex flex-wrap items-center gap-3 mt-4"><button className="btn" disabled={running} onClick={start("lookup/refresh")}>Update all series</button><button className="btn" disabled={running} onClick={start("prices")}>Check all prices</button><span className="text-sm text-muted" role="status">{running ? (job.total ? `${job.phase}: ${job.done} of ${job.total}` : "Working…") : job?.message}</span></div>
    </Section>
  );
}

function GoogleKey({ session }: { session: any }) {
  const { toast } = useApp();
  const [saved, setSaved] = useState<boolean>(session.google_key), [key, setKey] = useState("");
  const send = async (k: string) => { try { const r = await api("google-key", "PUT", { key: k }); setSaved(r.google_key); setKey(""); toast(r.google_key ? "Key saved on this computer" : "Key removed"); } catch (e) { toast((e as Error).message, true); } };
  if (session.google_key_fixed) return null;
  return (
    <Section title="Google Books key" note="Optional. Finds more covers. The key stays on this computer and is left out of CSV, JSON and backup files.">
      {saved ? <div className="flex items-center gap-3"><span className="text-sm">A key is saved.</span><button className="btn btn-sm btn-danger" onClick={() => send("")}>Remove key</button></div>
        : <form className="flex gap-2 max-w-xl" onSubmit={(e) => { e.preventDefault(); send(key); }}><input className="field" type="password" autoComplete="off" aria-label="Google Books key" value={key} onChange={(e) => setKey(e.target.value)} /><button className="btn" disabled={!key.trim()}>Save</button></form>}
    </Section>
  );
}

function Transfer() {
  const { reload, toast } = useApp(), input = useRef<HTMLInputElement>();
  const [file, setFile] = useState<File | null>(null), [report, setReport] = useState<any>(null), [errors, setErrors] = useState<string[]>([]), [withSettings, setWith] = useState(false), [busy, setBusy] = useState(false);
  const reset = () => { setFile(null); setReport(null); setErrors([]); setWith(false); if (input.current) input.current.value = ""; };
  const send = async (f: File, dry: boolean, s: boolean) => {
    setBusy(true); setErrors([]);
    try {
      const r = await api(`import?filename=${encodeURIComponent(f.name)}&dry_run=${dry ? 1 : 0}&settings=${s ? 1 : 0}`, "POST", f);
      if (dry) setReport(r); else { await reload(); reset(); toast(`Imported ${plural(r.volumes_added, "new volume")}, updated ${r.volumes_updated}`); }
    } catch (e) { setReport(null); setErrors([(e as Error).message, ...((e as ApiError).errors ?? [])]); }
    setBusy(false);
  };
  return (
    <Section title="Import and export" note="CSV opens in any spreadsheet. JSON also carries your settings. The full backup adds cover images.">
      <div className="flex flex-wrap gap-2">
        {[["csv", "CSV"], ["json", "JSON"], ["backup.zip", "Full backup"]].map(([k, n]) => <a key={k} className="btn" href={`/api/export/${k}`} download><LuDownload size={15} />{n}</a>)}
        <label className="btn focus-within:outline-2 focus-within:outline-accent"><LuUpload size={15} />Import a file<input ref={input} type="file" accept=".csv,.json" className="sr-only" onChange={(e) => { const f = e.target.files[0]; if (f) { setFile(f); setReport(null); send(f, true, false); } }} /></label>
      </div>
      {file && report && (
        <div className="mt-4 p-4 rounded-lg bg-raised">
          <p className="font-medium">{file.name}</p>
          <p className="text-sm text-muted mt-1">Adds {plural(report.series_added, "series", "series")} and {plural(report.volumes_added, "volume")}. Updates {plural(report.series_updated, "series", "series")} and {plural(report.volumes_updated, "volume")} you already have. Nothing is deleted.</p>
          {file.name.toLowerCase().endsWith(".json") && <label className="flex items-center gap-2 text-sm mt-3"><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" checked={withSettings} onChange={(e) => setWith(e.target.checked)} />Also replace my settings and bookshops</label>}
          <div className="flex gap-2 mt-3"><button className="btn btn-primary" disabled={busy} onClick={() => send(file, false, withSettings)}>Import</button><button className="btn" onClick={reset}>Cancel</button></div>
        </div>
      )}
      {!!errors.length && <div role="alert" className="mt-4 text-sm"><p className="font-medium text-bad">{errors[0]}</p><ul className="list-disc pl-5 mt-1 text-muted">{errors.slice(1, 12).map((e) => <li key={e}>{e}</li>)}</ul>{errors.length > 12 && <p className="text-muted mt-1">and {errors.length - 12} more</p>}</div>}
    </Section>
  );
}

export function Settings({ session, signOut }: { session: any; signOut: () => void }) {
  const app = useApp(), { series } = useData(), hasSample = series.some((s) => s.is_sample);
  const removeSample = async () => { if (!confirm("Delete the sample series, including any edits you made to them?")) return; try { await api("sample", "DELETE"); await app.reload(); app.toast("Sample data removed"); } catch (e) { app.toast((e as Error).message, true); } };
  return (
    <div className="max-w-3xl">
      <PageHead title="Settings" />
      <General key={`g${app.data!.settings.region}`} /><Stores key={app.data!.settings.region} /><Lookups /><GoogleKey session={session} /><Transfer />
      <Section title="Sample data" note="Three real series with invented purchase dates and prices.">{hasSample ? <button className="btn btn-danger" onClick={removeSample}>Remove sample data</button> : <button className="btn" onClick={() => loadSample(app)}>Add sample data</button>}</Section>
      <p className="text-sm text-muted flex items-center gap-3 mt-5">Shelf {session.version}{session.auth_required ? <button className="btn btn-sm" onClick={signOut}>Sign out</button> : session.desktop ? <span>Closing the window closes Shelf.</span> : <span>No password is set. Add APP_PASSWORD to the stack to require one.</span>}</p>
    </div>
  );
}

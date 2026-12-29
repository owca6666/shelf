import { useState } from "react";
import { LuHeadphones, LuCalendarPlus, LuCheck, LuEye, LuEyeOff } from "react-icons/lu";
import { api, bookName, countdown, MEDIA, money, monthName, Release, shortDate } from "../api";
import { follow } from "../find";
import { AudioSearch } from "../AudioSearch";
import { ShopPrice } from "../authors";
import { Link, releaseTarget, useApp, useData, useStored } from "../state";
import { Badge, Cover, Drawer, Empty, Field, PageHead, Seg, StoreLinks } from "../ui";

function Row({ r, off }: { r: Release; off?: boolean }) {
  const { open, reload, toast } = useApp(), { series } = useData();
  const [busy, setBusy] = useState(false);
  const edit = () => {
    const s = series.find((x) => x.id === r.series_id)!, v = s.volumes.find((x) => x.id === r.volume_id);
    open(v ? { kind: "volume", volume: v, series: s } : { kind: "add", tab: "volume", seriesId: s.id, number: r.number });
  };
  const hide = async () => {
    setBusy(true);
    try {
      await api(`series/${r.series_id}/hide`, "POST", { number: r.number, hidden: !off });
      await reload();
      toast(off ? "Back in your list" : "Hidden. To bring it back, use Show hidden at the bottom of the page");
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  const cost = r.price_paid ?? r.rrp;
  return (
    <li className="release-row flex gap-4 p-4" data-media={r.media_type}>
      {r.release_date && <time className="date-tile" dateTime={r.release_date}>
        <strong>{Number(r.release_date.slice(8))}</strong>
        {new Date(r.release_date + "T12:00:00").toLocaleDateString("en-GB", { month: "short" })}
      </time>}
      <div className="w-14 shrink-0"><Cover audio={r.media_type === "audiobook"} src={r.cover} title={r.series_title} /></div>
      <div className="min-w-0 flex-1 flex flex-col lg:flex-row lg:items-center gap-x-6 gap-y-2.5">
        <div className="min-w-0 flex-1">
          <Link to={`/series/${r.series_id}`} className="font-semibold hover:text-accent">{bookName(r.series_title, r.number, r.single)}</Link>
          <p className="text-sm text-muted mt-0.5">{r.release_date ? <span className="text-ink font-medium">{shortDate(r.release_date)}{r.days != null && ` · ${countdown(r.days)}`}</span> : "No release date saved"} · {MEDIA[r.media_type]}{r.format === "digital" && ", digital"}{cost != null && !r.shop && ` · ${money(cost, r.currency!)}`}</p>
          {r.media_type === "audiobook" && r.title && r.title !== r.series_title && <p className="text-sm">{r.title}</p>}
          {r.narrator && <p className="text-sm text-muted">Read by {r.narrator}</p>}
          {r.shop && <p className="mt-0.5"><ShopPrice shop={r.shop} rrp={r.rrp} /></p>}
          {r.status && <div className="mt-1.5"><Badge kind={r.status} /></div>}
        </div>
        {!!r.links.length && (r.media_type === "audiobook"
          ? <div className="shop-options"><StoreLinks links={r.links} /></div>
          : <details className="shop-options"><summary>Shop links</summary><StoreLinks links={r.links} /></details>)}
        <div className="flex flex-wrap gap-2"><button className="btn btn-sm" onClick={() => open({ kind: "purchase", target: releaseTarget(r) })}><LuCheck size={14} />Mark as purchased</button><button className="btn btn-sm" onClick={edit}><LuCalendarPlus size={14} />{r.release_date ? "Edit" : "Set date"}</button><button className="btn btn-sm" disabled={busy} onClick={hide}>{off ? <LuEye size={14} /> : <LuEyeOff size={14} />}{off ? "Show again" : "Hide"}</button></div>
      </div>
    </li>
  );
}
const Group = ({ title, note, rows, off }: { title: string; note?: string; rows: Release[]; off?: boolean }) => !rows.length ? null : (
  <section className="mb-7"><h2 className="month-title">{title} <span>{rows.length}</span></h2>{note && <p className="text-sm text-muted">{note}</p>}<ul className="panel divide-y divide-line mt-2.5">{rows.map((r) => <Row key={`${r.series_id}-${r.number}-${r.format}`} r={r} off={off} />)}</ul></section>
);

function AudioForm({ close, saved }: { close: () => void; saved: () => void }) {
  const { reload, toast } = useApp(), { series, upcoming } = useData();
  const [target, setTarget] = useState("single"), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const existing = series.filter((s) => s.media_type === "audiobook" && !s.single && s.status !== "completed" && s.status !== "dropped");
  const submit = async (e) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const title = data.get("title"), author = data.get("author"), number = data.get("number"), status = data.get("status");
    const details = { narrator: data.get("narrator"), release_date: data.get("release_date"),
      format: data.get("format"), asin: data.get("asin"), isbn13: data.get("isbn13") };
    setBusy(true);
    setError("");
    try {
      if (target === "single" || target === "series") {
        const item = target === "single" ? details : { kind: "series", volumes: [{ ...details, number }] };
        await api("books/add", "POST", { item: { ...item, title, author, media: "audiobook", manual_date: true }, status });
      } else {
        await api("volumes", "POST", { ...details, series_id: Number(target), number, status });
      }
      await reload();
      void follow({ reload });
      saved();
      toast("Audiobook added to Upcoming");
    } catch (err) { setError((err as Error).message); setBusy(false); }
  };
  return (
    <Drawer title="Track audiobook" onClose={close}>
      <form onSubmit={submit} className="flex flex-col flex-1 min-h-0">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          <Field label="Add to">{(p) => <select {...p} className="field" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="single">Standalone audiobook</option><option value="series">New audiobook series</option>
            {existing.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
          </select>}</Field>
          {(target === "single" || target === "series") && <>
            <Field label={target === "single" ? "Title" : "Series title"}>{(p) => <input {...p} data-focus required className="field" name="title" maxLength={300} />}</Field>
            <Field label="Author">{(p) => <input {...p} className="field" name="author" maxLength={300} />}</Field>
          </>}
          {target !== "single" && <Field label="Volume number">{(p) => <input {...p} required className="field" inputMode="decimal" name="number" />}</Field>}
          <Field label="Narrator">{(p) => <input {...p} className="field" name="narrator" maxLength={300} />}</Field>
          <Field label="Audio release date" hint="Leave blank if the date has not been announced.">{(p) => <input {...p} className="field" name="release_date" type="date" min={upcoming.today} />}</Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Status">{(p) => <select {...p} className="field" name="status"><option value="wishlist">Wishlist</option><option value="preorder">Pre-order</option></select>}</Field>
            <Field label="Format">{(p) => <select {...p} className="field" name="format"><option value="digital">Digital</option><option value="physical">Physical</option></select>}</Field>
          </div>
          <Field label="Audible ASIN" hint="Optional. Adds a link to this recording on Audible UK.">{(p) => <input {...p} className="field" name="asin" maxLength={10} pattern="[A-Za-z0-9]{10}" />}</Field>
          <Field label="Audiobook ISBN" hint="Optional. Use the ISBN of the recording so Shelf can check for a date and cover.">{(p) => <input {...p} className="field" name="isbn13" />}</Field>
        </div>
        <footer className="border-t border-line p-5">
          {error && <p role="alert" className="text-sm text-bad mb-2">{error}</p>}
          <button disabled={busy} className="btn btn-primary"><LuHeadphones size={16} />{busy ? "Saving..." : "Track release"}</button>
        </footer>
      </form>
    </Drawer>
  );
}

export function Upcoming({ audioOnly = false }: { audioOnly?: boolean }) {
  const { upcoming } = useData(), { go } = useApp();
  const [adding, setAdding] = useState(false);
  const audio = audioOnly;
  const matches = (r: Release) => !audio || r.media_type === "audiobook";
  const u = { dated: upcoming.dated.filter(matches), next: upcoming.next.filter(matches),
    arrived: upcoming.arrived.filter(matches), hidden: upcoming.hidden.filter(matches) };
  const [span, setSpan] = useStored<string>(audio ? "shelf.audio.span" : "shelf.span", "all");
  const [peek, setPeek] = useState(false);
  const pre = (r: Release) => r.status === "preorder";
  const dated = u.dated.filter((r) => span === "all" || (span === "pre" ? pre(r) : r.days! <= Number(span)));
  const months = [...new Set(dated.map((r) => r.release_date!.slice(0, 7)))];
  const next = span === "all" ? u.next : span === "pre" ? u.next.filter(pre) : [];
  const empty = !dated.length && !next.length && !u.arrived.length;
  return (
    <>
      <PageHead title={audio ? "Audiobook releases" : "Upcoming releases"} sub={<>{dated.length} scheduled &middot; {u.arrived.length} out now &middot; {next.length} to follow</>}>
        <button className="btn btn-primary" onClick={() => setAdding(true)}><LuHeadphones size={16} />Track audiobook</button>
      </PageHead>
      {audio && <AudioSearch />}
      {adding && <AudioForm close={() => setAdding(false)} saved={() => { setAdding(false); setSpan("all"); }} />}
      <div className="flex flex-wrap gap-3 justify-between items-center mb-5">
        <Seg label="Release type" value={audio ? "audio" : "all"} onChange={(v) => { if ((v === "audio") !== audio) go(v === "audio" ? "/audiobooks" : "/upcoming"); }} options={[["all", "All types"], ["audio", <><LuHeadphones size={15} />Audiobooks</>]]} />
        <Seg label="Show" value={span} onChange={setSpan} options={[["30", "30 days"], ["90", "90 days"], ["pre", "Pre-orders"], ["all", "All"]]} />
      </div>
      <Group title="Out now" note="Pre-orders past their release date. Mark them as purchased when they arrive." rows={u.arrived} />
      {months.map((m) => <Group key={m} title={monthName(m)} rows={dated.filter((r) => r.release_date!.startsWith(m))} />)}
      <Group title="Next to get" note="The volume after your newest one in each series." rows={next.filter((r) => r.media_type !== "audiobook" || !r.recorded || !!r.release_date)} />
      <Group title="Awaiting an audio release date" rows={next.filter((r) => r.media_type === "audiobook" && r.recorded && !r.release_date)} />
      {empty && <Empty title="Nothing here">{span !== "all" ? <button className="btn" onClick={() => setSpan("all")}>Show all dates</button> : u.hidden.length ? "Everything due is hidden." : audio ? "Use Track audiobook to add a release, even if its date is unknown." : "Open a series and use Find volumes to bring in its release dates."}</Empty>}
      {!!u.hidden.length && <button className="btn mt-2 mb-5" aria-expanded={peek} onClick={() => setPeek(!peek)}>{peek ? <LuEyeOff size={15} /> : <LuEye size={15} />}{peek ? "Close hidden" : `Show hidden (${u.hidden.length})`}</button>}
      {peek && <Group title="Hidden" note="These stay out of Upcoming and the dashboard." rows={u.hidden} off />}
    </>
  );
}

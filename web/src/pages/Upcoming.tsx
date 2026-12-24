import { useState } from "react";
import { LuCalendarPlus, LuCheck, LuEye, LuEyeOff } from "react-icons/lu";
import { api, bookName, countdown, MEDIA, money, monthName, Release, shortDate } from "../api";
import { ShopPrice } from "../authors";
import { Link, releaseTarget, useApp, useData, useStored } from "../state";
import { Badge, Cover, Empty, PageHead, Seg, StoreLinks } from "../ui";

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
    <li className="flex gap-4 p-4">
      <div className="w-14 shrink-0"><Cover src={r.cover} title={r.series_title} /></div>
      <div className="min-w-0 flex-1 flex flex-col lg:flex-row lg:items-center gap-x-6 gap-y-2.5">
        <div className="min-w-0 flex-1">
          <Link to={`/series/${r.series_id}`} className="font-medium hover:text-accent">{bookName(r.series_title, r.number, r.single)}</Link>
          <p className="text-sm text-muted mt-0.5">{r.release_date ? <span className="text-ink font-medium">{shortDate(r.release_date)}{r.days != null && ` · ${countdown(r.days)}`}</span> : "No release date saved"} · {MEDIA[r.media_type]}{r.format === "digital" && ", digital"}{cost != null && !r.shop && ` · ${money(cost, r.currency!)}`}</p>
          {r.shop && <p className="mt-0.5"><ShopPrice shop={r.shop} rrp={r.rrp} /></p>}
          {r.status && <div className="mt-1.5"><Badge kind={r.status} /></div>}
        </div>
        <StoreLinks links={r.links} />
        <div className="flex flex-wrap gap-2"><button className="btn btn-sm" onClick={() => open({ kind: "purchase", target: releaseTarget(r) })}><LuCheck size={14} />Mark as purchased</button><button className="btn btn-sm" onClick={edit}><LuCalendarPlus size={14} />{r.release_date ? "Edit" : "Set date"}</button><button className="btn btn-sm" disabled={busy} onClick={hide}>{off ? <LuEye size={14} /> : <LuEyeOff size={14} />}{off ? "Show again" : "Hide"}</button></div>
      </div>
    </li>
  );
}
const Group = ({ title, note, rows, off }: { title: string; note?: string; rows: Release[]; off?: boolean }) => !rows.length ? null : (
  <section className="mb-7"><h2 className="font-semibold">{title}</h2>{note && <p className="text-sm text-muted">{note}</p>}<ul className="panel divide-y divide-line mt-2.5">{rows.map((r) => <Row key={`${r.series_id}-${r.number}-${r.format}`} r={r} off={off} />)}</ul></section>
);

export function Upcoming() {
  const { upcoming: u } = useData();
  const [span, setSpan] = useStored<string>("shelf.span", "all");
  const [peek, setPeek] = useState(false);
  const pre = (r: Release) => r.status === "preorder";
  const dated = u.dated.filter((r) => span === "all" || (span === "pre" ? pre(r) : r.days! <= Number(span)));
  const months = [...new Set(dated.map((r) => r.release_date!.slice(0, 7)))];
  const next = span === "all" ? u.next : span === "pre" ? u.next.filter(pre) : [];
  const empty = !dated.length && !next.length && !u.arrived.length;
  return (
    <>
      <PageHead title="Upcoming releases"><Seg label="Show" value={span} onChange={setSpan} options={[["30", "30 days"], ["90", "90 days"], ["pre", "Pre-orders"], ["all", "All"]]} /></PageHead>
      <Group title="Out now" note="Pre-orders past their release date. Mark them as purchased when they arrive." rows={u.arrived} />
      {months.map((m) => <Group key={m} title={monthName(m)} rows={dated.filter((r) => r.release_date!.startsWith(m))} />)}
      <Group title="Next to get" note="The volume after your newest one in each series." rows={next} />
      {empty && <Empty title="Nothing here">{u.dated.length ? "Try a longer window." : u.hidden.length ? "Everything due is hidden." : "Open a series and use Find volumes to bring in its release dates."}</Empty>}
      {!!u.hidden.length && <button className="btn mt-2 mb-5" aria-expanded={peek} onClick={() => setPeek(!peek)}>{peek ? <LuEyeOff size={15} /> : <LuEye size={15} />}{peek ? "Close hidden" : `Show hidden (${u.hidden.length})`}</button>}
      {peek && <Group title="Hidden" note="These stay out of Upcoming and the dashboard." rows={u.hidden} off />}
    </>
  );
}

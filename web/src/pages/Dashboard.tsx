import { countdown, Format, MEDIA, Media, money, plural, shortDate } from "../api";
import { SpendChart } from "../chart";
import { Link, useApp, useData } from "../state";
import { Badge, Cover, Empty, PageHead, StoreLinks } from "../ui";
import { loadSample } from "./Settings";

function Kpi({ label, value, sub, to }: { label: string; value: any; sub: any; to: string }) {
  return (
    <Link to={to} className="panel p-4 sm:p-5 block hover:border-line-strong transition-colors">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-2xl sm:text-[1.9rem] leading-tight font-semibold tracking-tight mt-1.5">{value}</p>
      <p className="text-sm text-muted mt-1">{sub}</p>
    </Link>
  );
}

export function Dashboard() {
  const app = useApp(), { stats: s, upcoming, series } = useData(), cur = s.currency;
  if (!series.length)
    return (
      <Empty title="Your shelf is empty">
        <p>Add a series and type the volumes you own, such as 1-6, 8-10. Shelf finds the rest, with ISBNs and release dates.</p>
        <div className="flex flex-wrap justify-center gap-2 mt-5">
          <button className="btn btn-primary" onClick={() => app.open({ kind: "add", tab: "series" })}>Add your first series</button>
          <Link to="/find" className="btn">Find books by author</Link>
          <button className="btn" onClick={() => loadSample(app)}>Try sample data</button>
          <Link to="/settings" className="btn">Import a file</Link>
        </div>
      </Empty>
    );
  const soon = [...upcoming.arrived, ...upcoming.dated].slice(0, 5);
  const gaps = series.filter((x) => x.status !== "dropped").flatMap((x) => x.gaps.map((g) => ({ g, x })));
  const top = s.by_series.filter((r) => r.spent).slice(0, 5), most = top[0]?.spent ?? 1;
  const splits: [string, any][] = [
    ...(Object.keys(MEDIA) as Media[]).filter((k) => s.by_media[k].count).map((k): [string, any] => [MEDIA[k], s.by_media[k]]),
    ...(["physical", "digital"] as Format[]).map((k): [string, any] => [k === "physical" ? "Physical" : "Digital", s.by_format[k]]),
  ];
  return (
    <>
      <PageHead title="Dashboard" />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-3">
        <Kpi to="/library" label="Total spent" value={money(s.spent, cur)} sub={<>{s.preorders.committed ? `plus ${money(s.preorders.committed, cur)} in pre-orders` : `${money(s.average, cur)} per volume`}{s.other_currencies.filter((o) => o.spent).map((o) => <span key={o.currency} className="block">and {money(o.spent, o.currency)}</span>)}</>} />
        <Kpi to="/library" label="Books owned" value={s.owned_count.toLocaleString("en-GB")} sub={`across ${plural(series.length, "title")}`} />
        <Kpi to="/library" label="Series completion" value={`${s.completion.percent}%`} sub={`${s.completion.series_complete} of ${s.completion.series_count} complete`} />
        <Kpi to="/upcoming" label="Upcoming releases" value={s.upcoming_count} sub={upcoming.dated[0] ? `next ${shortDate(upcoming.dated[0].release_date)}` : "nothing dated yet"} />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 items-start">
        <div className="lg:col-span-2 min-w-0 space-y-3">
        <SpendChart stats={s} today={upcoming.today} />
        <section className="panel p-4 sm:p-5">
          <h2 className="font-semibold mb-2">{gaps.length ? `Gaps to fill (${gaps.length})` : "No gaps"}</h2>
          {gaps.length ? (
            <ul className="divide-y divide-line">
              {gaps.slice(0, 6).map(({ g, x }) => (
                <li key={`${x.id}-${g.number}`} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2.5">
                  <Link to={`/series/${x.id}`} className="font-medium min-w-0">{x.title}{x.media_type === "audiobook" && " (audio)"}{!x.single && <>, <span className="text-warn">vol. {g.number}</span></>}</Link>
                  <StoreLinks links={g.links} />
                </li>
              ))}
            </ul>
          ) : <p className="text-muted text-sm">Every series runs unbroken up to the newest volume you hold.</p>}
        </section>
        </div>
        <div className="min-w-0 space-y-3">
        <section className="panel p-4 sm:p-5">
          <div className="flex items-center justify-between mb-2"><h2 className="font-semibold">Release radar</h2><Link to="/upcoming" className="text-sm text-accent font-medium">See all</Link></div>
          {soon.length ? (
            <ul className="divide-y divide-line">
              {soon.map((r) => (
                <li key={r.volume_id} className="flex items-center gap-3 py-2.5">
                  <span className="w-9 shrink-0"><Cover src={r.cover} title={r.series_title} /></span>
                  <Link to={`/series/${r.series_id}`} className="min-w-0 flex-1"><span className="block font-medium truncate">{r.series_title}{!r.single && `, vol. ${r.number}`}</span><span className="block text-sm text-muted">{r.media_type === "audiobook" && "Audiobook · "}{shortDate(r.release_date)} · {r.days == null ? "out now" : countdown(r.days).toLowerCase()}</span></Link>
                  <Badge kind={r.status!} />
                </li>
              ))}
            </ul>
          ) : <p className="text-muted text-sm">Open a series and use Find volumes to bring in its release dates.</p>}
        </section>
        <section className="panel p-4 sm:p-5">
          <h2 className="font-semibold mb-3">Where it went</h2>
          <table className="w-full text-sm tabular-nums mb-4">
            <thead><tr className="text-muted text-left"><th className="font-normal pb-1">Books</th><th className="font-normal text-right pb-1">Spent</th><th className="font-normal text-right pb-1">Each</th></tr></thead>
            <tbody>{splits.map(([name, b]) => <tr key={name}><td className="py-1">{name} <span className="text-muted">{b.count}</span></td><td className="text-right">{money(b.spent, cur)}</td><td className="text-right text-muted">{money(b.average, cur)}</td></tr>)}</tbody>
          </table>
          {!!top.length && <h3 className="text-sm text-muted mb-1.5">By series</h3>}
          <ul className="space-y-2.5 text-sm">
            {top.map((r) => <li key={r.id}><Link to={`/series/${r.id}`} className="flex justify-between gap-3"><span className="truncate">{r.title}{r.media_type === "audiobook" && " (audio)"}</span><span className="tabular-nums">{money(r.spent, cur)}</span></Link><div className="h-1.5 mt-1 rounded-full bg-raised"><div className="h-full rounded-full bg-accent" style={{ width: `${(100 * r.spent) / most}%` }} /></div></li>)}
          </ul>
          {s.unpriced_count > 0 && <p className="text-xs text-muted mt-3">{plural(s.unpriced_count, "owned volume")} {s.unpriced_count === 1 ? "has" : "have"} no price, so the total is lower than you really spent.</p>}
        </section>
        </div>
      </div>
    </>
  );
}

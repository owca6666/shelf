import { LuHeadphones, LuCalendarClock, LuLibrary, LuPlus } from "react-icons/lu";
import { bookName, countdown, Format, MEDIA, Media, money, Part, plural, Release, shortDate } from "../api";
import { SpendChart } from "../chart";
import { Link, useApp, useData } from "../state";
import { Badge, Cover, PageHead, StoreLinks } from "../ui";
import { loadSample } from "./Settings";

function Kpi({ label, value, sub, to }: { label: string; value: any; sub: any; to: string }) {
  return (
    <Link to={to} className="shelf-stat">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-2xl sm:text-[1.9rem] leading-tight font-semibold tracking-tight mt-1.5">{value}</p>
      <p className="text-sm text-muted mt-1">{sub}</p>
    </Link>
  );
}

/** One row of totals. Books and audiobooks each have their own. */
function Totals({ name, part: p, cur, next, to }: { name: string; part: Part; cur: string; next?: Release; to: string }) {
  const sub = p.preorders.committed ? `plus ${money(p.preorders.committed, cur)} in pre-orders` : p.average != null ? `${money(p.average, cur)} per volume` : p.owned_count ? "no prices entered" : "nothing bought yet";
  return (
    <section>
      <h2 className="text-sm font-semibold text-muted">{name}</h2>
      <div className="stat-band">
        <Kpi to="/library" label="Spent" value={money(p.spent, cur)} sub={<>{sub}{p.other_currencies.filter((o) => o.spent).map((o) => <span key={o.currency} className="block">and {money(o.spent, o.currency)}</span>)}</>} />
        <Kpi to="/library" label={`${name} owned`} value={p.owned_count.toLocaleString("en-GB")} sub={`across ${plural(p.titles, "title")}`} />
        <Kpi to="/library" label="Series completion" value={`${p.completion.percent}%`} sub={`${p.completion.series_complete} of ${p.completion.series_count} complete`} />
        <Kpi to={to} label="Upcoming releases" value={p.upcoming_count} sub={next ? `next ${shortDate(next.release_date)}` : "nothing dated yet"} />
      </div>
    </section>
  );
}

export function Dashboard() {
  const app = useApp(), { stats: s, upcoming, series } = useData(), cur = s.currency;
  if (!series.length)
    return (
      <div className="onboarding">
        <section className="spotlight">
          <div className="spot-copy">
            <h1>Welcome to Shelf</h1>
            <p>Start with a book you own or a release you want to follow.</p>
            <Link to="/find" className="spot-link">Find a book</Link>
          </div>
        </section>
        <div className="start-actions">
          <button onClick={() => app.open({ kind: "add", tab: "series" })}><LuPlus />Add a series</button>
          <Link to="/audiobooks"><LuHeadphones />Track audiobooks</Link>
          <Link to="/settings"><LuLibrary />Import a collection</Link>
        </div>
        <button className="btn" onClick={() => loadSample(app)}>Try sample data</button>
      </div>
    );
  const featured = upcoming.dated[0];
  const recent = [...series].sort((a, b) => b.id - a.id).slice(0, 10);
  const soon = [...upcoming.arrived, ...upcoming.dated.slice(1)].slice(0, 5);
  const isAudio = (x: { media_type: Media }) => x.media_type === "audiobook";
  const gaps = series.filter((x) => x.status !== "dropped").flatMap((x) => x.gaps.map((g) => ({ g, x })));
  const gapLists = ([["Books", gaps.filter(({ x }) => !isAudio(x))], ["Audiobooks", gaps.filter(({ x }) => isAudio(x))]] as [string, typeof gaps][]).filter(([, list]) => list.length);
  const unpriced = [s.books.unpriced_count && plural(s.books.unpriced_count, "book"), s.audiobooks.unpriced_count && plural(s.audiobooks.unpriced_count, "audiobook")].filter(Boolean);
  const top = s.by_series.filter((r) => r.spent).slice(0, 5), most = top[0]?.spent ?? 1;
  const splits: [string, any][] = [
    ...(Object.keys(MEDIA) as Media[]).filter((k) => s.by_media[k].count).map((k): [string, any] => [MEDIA[k], s.by_media[k]]),
    ...(["physical", "digital"] as Format[]).map((k): [string, any] => [k === "physical" ? "Physical books" : "Digital books", s.books.by_format[k]]),
  ];
  return (
    <>
      <PageHead title="Dashboard">
        <Link to="/audiobooks" className="btn"><LuHeadphones size={16} />Audiobooks</Link>
      </PageHead>
      <section className="spotlight">
        {featured ? <>
          <Link to={`/series/${featured.series_id}`} className="featured-cover" data-media={featured.media_type} aria-label={featured.series_title}>
            <Cover audio={featured.media_type === "audiobook"} src={featured.cover} title={featured.series_title} number={featured.single ? undefined : featured.number} />
          </Link>
          <div className="spot-copy">
            <span className="eyebrow"><LuCalendarClock size={15} />Next release &middot; {countdown(featured.days ?? 0)}</span>
            <h2>{bookName(featured.series_title, featured.number, featured.single)}</h2>
            <p>{featured.status === "preorder" && <>Pre-order &middot; </>}{shortDate(featured.release_date)} &middot; {MEDIA[featured.media_type]}{featured.narrator && <> &middot; Read by {featured.narrator}</>}</p>
            <Link to={`/series/${featured.series_id}`} className="spot-link">View details <span aria-hidden="true">&rarr;</span></Link>
          </div>
        </> : <div className="spot-copy">
          <span className="eyebrow"><LuCalendarClock size={15} />Release calendar</span>
          <h2>{upcoming.arrived.length ? "Your pre-orders are out" : "Plan your next release"}</h2>
          <p>{upcoming.arrived.length ? "Review released pre-orders and mark your purchases." : "Set a date for a volume or track an audiobook."}</p>
          <Link className="spot-link" to="/upcoming">Open upcoming releases &rarr;</Link>
        </div>}
      </section>
      <div className="totals">
        {(!!s.books.titles || !s.audiobooks.titles) && <Totals name="Books" part={s.books} cur={cur} next={upcoming.dated.find((r) => !isAudio(r))} to="/upcoming" />}
        {!!s.audiobooks.titles && <Totals name="Audiobooks" part={s.audiobooks} cur={cur} next={upcoming.dated.find(isAudio)} to="/audiobooks" />}
      </div>
      <section className="recent">
        <div className="section-heading"><h2>Recently added</h2><Link to="/library">View library &rarr;</Link></div>
        <ul className="cover-strip" aria-label="Recently added titles" tabIndex={0}>
          {recent.map((x) => <li key={x.id} data-media={x.media_type}>
            <Link to={`/series/${x.id}`}>
              <div className="cover-slot"><Cover audio={x.media_type === "audiobook"} src={x.cover} title={x.title} /></div>
              <strong>{x.title}</strong>
              <span>{x.media_type === "audiobook" && <LuHeadphones size={13} />}{MEDIA[x.media_type]}</span>
            </Link>
          </li>)}
        </ul>
      </section>
      <div className="dashboard-lower grid grid-cols-1 lg:grid-cols-3 gap-3 items-start">
        <div className="lg:col-span-2 min-w-0 space-y-3">
        <SpendChart stats={s} today={upcoming.today} />
        <section className="panel p-4 sm:p-5">
          <h2 className="font-semibold mb-2">{gaps.length ? `Gaps to fill (${gaps.length})` : "No gaps"}</h2>
          {gaps.length ? (
            gapLists.map(([name, list]) => <div key={name} className="mt-3 first-of-type:mt-0">
            <h3 className="text-sm text-muted">{name} ({list.length})</h3>
            <ul className="divide-y divide-line">
              {list.slice(0, 6).map(({ g, x }) => (
                <li key={`${x.id}-${g.number}`} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2.5">
                  <Link to={`/series/${x.id}`} className="font-medium min-w-0">{x.title}{!x.single && <>, <span className="text-warn">vol. {g.number}</span></>}</Link>
                  <StoreLinks links={g.links} />
                </li>
              ))}
            </ul></div>)
          ) : <p className="text-muted text-sm">Every series runs unbroken up to the newest volume you hold.</p>}
        </section>
        </div>
        <div className="min-w-0 space-y-3">
        <section className="panel p-4 sm:p-5">
          <div className="flex items-center justify-between mb-2"><h2 className="font-semibold">Other releases</h2><Link to="/upcoming" className="text-sm text-accent font-medium">See all</Link></div>
          {soon.length ? (
            <ul className="divide-y divide-line">
              {soon.map((r) => (
                <li key={r.volume_id} className="flex items-center gap-3 py-2.5">
                  <span className="w-9 shrink-0"><Cover audio={r.media_type === "audiobook"} src={r.cover} title={r.series_title} /></span>
                  <Link to={`/series/${r.series_id}`} className="min-w-0 flex-1"><span className="block font-medium truncate">{r.series_title}{!r.single && `, vol. ${r.number}`}</span><span className="block text-sm text-muted">{r.media_type === "audiobook" && "Audiobook · "}{shortDate(r.release_date)} · {r.days == null ? "out now" : countdown(r.days).toLowerCase()}</span></Link>
                  <Badge kind={r.status!} />
                </li>
              ))}
            </ul>
          ) : <p className="text-muted text-sm">No other dated releases or overdue pre-orders.</p>}
        </section>
        <section className="panel p-4 sm:p-5">
          <h2 className="font-semibold mb-3">Spending breakdown</h2>
          <table className="w-full text-sm tabular-nums mb-4">
            <thead><tr className="text-muted text-left"><th className="font-normal pb-1">Type</th><th className="font-normal text-right pb-1">Spent</th><th className="font-normal text-right pb-1">Each</th></tr></thead>
            <tbody>{splits.map(([name, b]) => <tr key={name}><td className="py-1">{name} <span className="text-muted">{b.count}</span></td><td className="text-right">{money(b.spent, cur)}</td><td className="text-right text-muted">{money(b.average, cur)}</td></tr>)}</tbody>
          </table>
          {!!top.length && <h3 className="text-sm text-muted mb-1.5">By series</h3>}
          <ul className="space-y-2.5 text-sm">
            {top.map((r) => <li key={r.id}><Link to={`/series/${r.id}`} className="flex justify-between gap-3"><span className="truncate">{r.title}{r.media_type === "audiobook" && " (audio)"}</span><span className="tabular-nums">{money(r.spent, cur)}</span></Link><div className="h-1.5 mt-1 rounded-full bg-raised"><div className="h-full rounded-full bg-accent" style={{ width: `${(100 * r.spent) / most}%` }} /></div></li>)}
          </ul>
          {s.unpriced_count > 0 && <p className="text-xs text-muted mt-3">{unpriced.join(" and ")} you own {s.unpriced_count === 1 ? "has" : "have"} no price, so the total is lower than you really spent.</p>}
        </section>
        </div>
      </div>
    </>
  );
}

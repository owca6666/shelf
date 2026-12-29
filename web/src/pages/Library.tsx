import { useMemo, useState } from "react";
import { LuCheck, LuHeadphones, LuLayers, LuLayoutGrid, LuList, LuPlus } from "react-icons/lu";
import { MEDIA, money, plural, ranges, Series } from "../api";
import { AuthorLinks, authorPath, listAuthors } from "../authors";
import { isOneBook, SelectBar } from "../group";
import { fold } from "../palette";
import { Link, useApp, useData, useStored } from "../state";
import { Badge, Cover, Drawer, Empty, PageHead, Progress, Seg, Spines } from "../ui";

export const GapPill = ({ series }: { series: Series }) => series.gaps.length ? <span className="pill" style={{ "--c": "var(--warn)" }}>Missing {ranges(series.gaps.map((g) => g.number_milli))}</span> : null;
export const spent = (s: Series) => s.money.filter((m) => m.spent).map((m) => money(m.spent, m.currency)).join(" + ") || "–";

export function TitleCard({ s }: { s: Series }) {
  return (
    <>
      <Link to={`/series/${s.id}`} className="group block rounded-md">
        <div className="transition-transform duration-150 group-hover:-translate-y-1"><Cover audio={s.media_type === "audiobook"} src={s.cover} title={s.title} /></div>
        <h2 className="font-medium leading-snug mt-2.5 line-clamp-2 group-hover:text-accent">{s.title}</h2>
      </Link>
      <AuthorLinks text={s.author} className="block text-sm mt-0.5" />
      <p className="text-sm text-muted mt-0.5 mb-2">{MEDIA[s.media_type]} · <Progress series={s} /></p>
      <Spines series={s} />
      <div className="flex flex-wrap gap-1.5 mt-2.5"><Badge kind={s.status} /><GapPill series={s} /></div>
    </>
  );
}

function AuthorList({ series }: { series: Series[] }) {
  const authors = listAuthors(series), none = series.filter((s) => !s.author.trim()).length;
  return (
    <>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {authors.map((a) => (
          <li key={a.key}>
            <Link to={authorPath(a.name)} className="panel p-3.5 flex items-center gap-4 h-full hover:border-line-strong">
              <span className="flex shrink-0 w-[5.5rem]">{a.titles.slice(0, 3).map((s, i) => <span key={s.id} className="w-11 shrink-0" style={{ marginLeft: i ? "-1.4rem" : 0, zIndex: 3 - i }}><Cover audio={s.media_type === "audiobook"} src={s.cover} title={s.title} /></span>)}</span>
              <span className="min-w-0"><span className="block font-medium">{a.name}</span><span className="block text-sm text-muted">{plural(a.titles.length, "title")}, {a.owned} owned</span></span>
            </Link>
          </li>
        ))}
      </ul>
      {!authors.length && <Empty title="No authors yet">Authors come in with books you add from Find books.</Empty>}
      {none > 0 && !!authors.length && <p className="text-sm text-muted mt-4">{plural(none, "title")} {none === 1 ? "has" : "have"} no author yet. Add one with Edit on its page.</p>}
    </>
  );
}

function groupEditions(shown: Series[], enabled: boolean) {
  const groups = new Map<string, Series[]>();
  for (const s of shown) {
    const key = (enabled && s.edition_group) || String(s.id);
    const group = groups.get(key);
    if (group) group.push(s);
    else groups.set(key, [s]);
  }
  return Array.from(groups.values());
}

function EditionCard({ items, expand }: { items: Series[]; expand: () => void }) {
  const art = items.find((s) => s.cover && s.media_type !== "audiobook") ?? items.find((s) => s.cover) ?? items[0];
  const title = items[0].group_title!;
  return (
    <>
      <button className="group block w-full text-left" onClick={expand}>
        <div className="relative transition-transform group-hover:-translate-y-1">
          <Cover audio={art.media_type === "audiobook"} src={art.cover} title={title} />
          <span className="edition-count"><LuLayers size={14} />{items.length} editions</span>
        </div>
        <span className="block font-medium leading-snug mt-2.5 line-clamp-2 group-hover:text-accent">{title}</span>
      </button>
      <AuthorLinks text={items.find((s) => s.author)?.author || ""} className="block text-sm mt-0.5" />
      <div className="mt-2 grid gap-1">
        {items.slice(0, 3).map((s) => (
          <Link key={s.id} to={"/series/" + s.id} className="edition-link" title={s.title + " " + s.publisher}>
            {s.media_type === "audiobook" && <LuHeadphones size={14} />}
            <span className="truncate">{MEDIA[s.media_type]} {items.some((other) => other !== s && other.media_type === s.media_type) && s.publisher}</span>
            <span className="ml-auto whitespace-nowrap tabular-nums">{s.progress.owned} owned</span>
          </Link>
        ))}
        {items.length > 3 && <button className="text-sm text-accent text-left" onClick={expand}>View all editions</button>}
      </div>
    </>
  );
}

export function Library() {
  const { open, go } = useApp(), { series, settings } = useData();
  const [view, setView] = useStored<string>("shelf.view", "grid");
  const [sort, setSort] = useStored<string>("shelf.sort", "title");
  const [by, setBy] = useStored<string>("shelf.by", "titles");
  const [picking, setPicking] = useState(false), [picked, setPicked] = useState<number[]>([]);
  const stop = () => { setPicking(false); setPicked([]); };
  const toggle = (s: Series) => isOneBook(s) && setPicked((p) => (p.includes(s.id) ? p.filter((x) => x !== s.id) : [...p, s.id]));
  const [f, setF] = useState({ q: "", type: "", status: "", publisher: "", gaps: false });
  const set = (k: string) => (e) => setF((x) => ({ ...x, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));
  const publishers = [...new Set(series.map((s) => s.publisher).filter(Boolean))].sort();
  const shown = useMemo(() => {
    const words = fold(f.q).split(/\s+/).filter(Boolean);
    const cost = (s: Series) => s.money.find((m) => m.currency === settings.currency)?.spent ?? 0;
    const order: Record<string, (a: Series, b: Series) => number> = {
      title: () => 0, progress: (a, b) => b.progress.percent - a.progress.percent, spent: (a, b) => cost(b) - cost(a), added: (a, b) => b.id - a.id,
    };
    return series.filter((s) => {
      const hay = fold(`${s.title} ${s.author} ${s.publisher} ${s.demographic} ${s.volumes.map((v) => v.narrator).join(" ")}`);
      return words.every((w) => hay.includes(w)) && (!f.type || s.media_type === f.type) && (!f.status || s.status === f.status) && (!f.publisher || s.publisher === f.publisher) && (!f.gaps || s.gaps.length > 0);
    }).sort(order[sort] ?? order.title);
  }, [series, f, sort, settings.currency]);
  const [grouped, setGrouped] = useStored<string>("shelf.editions", "yes");
  const [selected, select] = useState("");
  const groups = groupEditions(shown, grouped === "yes" && !picking && by === "titles");
  const active = selected && groups.find(([s]) => s.edition_group === selected);
  const filtered = f.q || f.type || f.status || f.publisher || f.gaps;

  return (
    <>
      <PageHead title="Library" sub={groups.length < shown.length ? plural(groups.length, "title") + " across " + plural(shown.length, "edition") : filtered ? `${shown.length} of ${plural(series.length, "title")}` : plural(series.length, "title")}>
        <Seg label="Show" value={by} onChange={(v) => { setBy(v); stop(); }} options={[["titles", "Titles"], ["authors", "Authors"]]} />
        {by === "titles" && series.some(isOneBook) && <button className="btn" aria-pressed={picking} onClick={() => (picking ? stop() : setPicking(true))}><LuLayers size={15} />{picking ? "Cancel" : "Make a series"}</button>}
        {by === "titles" && <Seg label="View" value={view} onChange={setView} options={[["grid", <><LuLayoutGrid size={15} />Grid</>], ["table", <><LuList size={15} />Table</>]]} />}
      </PageHead>
      <div className="filter-strip grid grid-cols-2 sm:flex sm:flex-wrap gap-2 mb-5">
        <input className="field col-span-2 sm:w-56" type="search" placeholder="Title, author or narrator" aria-label="Title, author or narrator" value={f.q} onChange={set("q")} />
        <select className="field sm:w-auto" aria-label="Type" value={f.type} onChange={set("type")}><option value="">All types</option>{Object.entries(MEDIA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className="field sm:w-auto" aria-label="Status" value={f.status} onChange={set("status")}><option value="">Any status</option><option value="ongoing">Ongoing</option><option value="completed">Completed</option><option value="hiatus">Hiatus</option><option value="dropped">Dropped</option></select>
        <select className="field sm:w-auto sm:max-w-48" aria-label="Publisher" value={f.publisher} onChange={set("publisher")}><option value="">All publishers</option>{publishers.map((p) => <option key={p}>{p}</option>)}</select>
        <select className="field sm:w-auto" aria-label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)}><option value="title">Title</option><option value="progress">Most complete</option><option value="spent">Most spent</option><option value="added">Newest added</option></select>
        <label className="flex items-center gap-2 px-1 text-sm font-medium"><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" checked={f.gaps} onChange={set("gaps")} />Has gaps</label>
        {by === "titles" && !picking && <label className="flex items-center gap-2 px-1 text-sm font-medium"><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" checked={grouped === "yes"} onChange={(e) => setGrouped(e.target.checked ? "yes" : "no")} />Group editions</label>}
        {filtered && <button className="btn btn-sm self-center" onClick={() => setF({ q: "", type: "", status: "", publisher: "", gaps: false })}>Clear filters</button>}
      </div>
      {!shown.length ? (
        <Empty title={filtered ? "Nothing matches" : "No books yet"}>{filtered ? <button className="btn mt-3" onClick={() => setF({ q: "", type: "", status: "", publisher: "", gaps: false })}>Clear filters</button> : <button className="btn btn-primary mt-3" onClick={() => open({ kind: "add", tab: "series" })}><LuPlus size={16} />Add a series</button>}</Empty>
      ) : by === "authors" ? <AuthorList series={shown} /> : view === "table" ? (
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">Series</th><th className="th">Author</th><th className="th">Type</th><th className="th">Status</th><th className="th">Owned</th><th className="th">Gaps</th><th className="th">Publisher</th><th className="th text-right">Spent</th></tr></thead>
            <tbody>{groups.map(([s, ...rest]) => rest.length ? (
              <tr key={s.id} className="hover:bg-raised cursor-pointer" onClick={() => select(s.edition_group!)}>
                <td className="td font-medium"><button className="flex items-center gap-2 text-left"><LuLayers size={16} />{s.group_title}</button></td>
                <td className="td">{s.author || rest.find((x) => x.author)?.author}</td>
                <td className="td text-muted" colSpan={5}>{Array.from(new Set([s, ...rest].map((x) => MEDIA[x.media_type]))).join(" / ")}</td>
                <td className="td text-right text-accent whitespace-nowrap">{rest.length + 1} editions</td>
              </tr>
            ) : (
              <tr key={s.id} className="hover:bg-raised cursor-pointer" onClick={() => (picking ? toggle(s) : go(`/series/${s.id}`))}>
                <td className="td font-medium min-w-52">{picking ? <label className={`flex items-center gap-2.5 ${isOneBook(s) ? "" : "opacity-50"}`} onClick={(e) => e.stopPropagation()}><input type="checkbox" className="size-4 accent-[var(--accent-fill)]" disabled={!isOneBook(s)} checked={picked.includes(s.id)} onChange={() => toggle(s)} />{s.title}</label> : <Link to={`/series/${s.id}`} onClick={(e) => e.stopPropagation()}>{s.title}</Link>}</td>
                <td className="td min-w-36"><AuthorLinks text={s.author} /></td>
                <td className="td whitespace-nowrap text-muted">{MEDIA[s.media_type]}</td><td className="td"><Badge kind={s.status} /></td>
                <td className="td whitespace-nowrap tabular-nums"><Progress series={s} /></td><td className="td"><GapPill series={s} /></td>
                <td className="td whitespace-nowrap text-muted">{s.publisher}</td><td className="td text-right tabular-nums whitespace-nowrap">{spent(s)}</td>
              </tr>))}</tbody>
          </table>
        </div>
      ) : (
        <ul className="book-grid grid gap-x-4 gap-y-7 grid-cols-2 sm:grid-cols-[repeat(auto-fill,minmax(170px,1fr))]">
          {groups.map(([s, ...rest]) => rest.length ? (
            <li key={s.id}><EditionCard items={[s, ...rest]} expand={() => select(s.edition_group!)} /></li>
          ) : (
            <li key={s.id} data-media={s.media_type}>
              {picking ? (
                <button type="button" className={`group block w-full text-left rounded-md ${isOneBook(s) ? "" : "opacity-40"}`} disabled={!isOneBook(s)} aria-pressed={picked.includes(s.id)} onClick={() => toggle(s)}>
                  <span className={`block relative rounded-md ${picked.includes(s.id) ? "outline-3 outline-accent outline-offset-2" : ""}`}><Cover audio={s.media_type === "audiobook"} src={s.cover} title={s.title} />
                    {isOneBook(s) && <span className={`absolute top-2 right-2 size-6 rounded-full grid place-content-center border ${picked.includes(s.id) ? "bg-accent-fill border-accent-fill text-white" : "bg-surface border-line-strong"}`}>{picked.includes(s.id) && <LuCheck size={15} />}</span>}</span>
                  <span className="block font-medium leading-snug mt-2.5 line-clamp-2">{s.title}</span>
                  <span className="block text-sm text-muted mt-0.5">{isOneBook(s) ? s.author || MEDIA[s.media_type] : "Already a series"}</span>
                </button>
              ) : (
              <TitleCard s={s} />
              )}
            </li>
          ))}
        </ul>
      )}
      {active && <Drawer title={active[0].group_title!} onClose={() => select("")}>
        <div className="grid gap-3">
          {active.map((s) => (
            <Link key={s.id} to={"/series/" + s.id} onClick={() => select("")} className="panel p-3 flex items-center gap-4 hover:border-line-strong">
              <span className="w-16 shrink-0"><Cover audio={s.media_type === "audiobook"} src={s.cover} title={s.title} /></span>
              <span className="min-w-0 grid gap-1 text-sm">
                <strong>{MEDIA[s.media_type]} {s.publisher}</strong>
                <span>{s.title}</span>
                <span className="text-muted"><Progress series={s} /> &middot; {spent(s)}</span>
                <span className="flex flex-wrap gap-1"><Badge kind={s.status} /><GapPill series={s} /></span>
              </span>
            </Link>
          ))}
        </div>
      </Drawer>}
      {picking && <SelectBar chosen={picked.map((id) => series.find((s) => s.id === id)!).filter(Boolean)} onClear={stop} />}
    </>
  );
}

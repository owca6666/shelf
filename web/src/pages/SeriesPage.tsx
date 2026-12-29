import { LuCheck, LuChevronLeft, LuImage, LuLayers, LuLayoutGrid, LuList, LuPencil, LuPlus, LuSearch, LuTag } from "react-icons/lu";
import { useState } from "react";
import { Gap, MEDIA, money, plural, shortDate, Volume } from "../api";
import { api } from "../api";
import { AuthorLinks, ShopPrice } from "../authors";
import { BuySeries } from "../BuySeries";
import { follow } from "../find";
import { isOneBook } from "../group";
import { Link, useApp, useData, useStored, volumeTarget } from "../state";
import { Badge, Cover, Empty, Progress, Seg, Spines, StoreLinks } from "../ui";
import { GapPill, spent } from "./Library";

type Item = { milli: number; number: string; volume?: Volume; gap?: Gap };

export function SeriesPage({ id }: { id: number }) {
  const app = useApp(), { open, reload, toast } = app, { series, upcoming, stats, settings } = useData();
  const [view, setView] = useStored<string>("shelf.volumes", "grid");
  const s = series.find((x) => x.id === id);
  const [checking, setChecking] = useState(false);
  const check = async () => {
    setChecking(true);
    try { const r = await api(`series/${s!.id}/prices`, "POST"); await reload(); toast(r.asked ? `Found prices for ${r.found} of ${plural(r.asked, "book")}` : "Add an ISBN first, so the shop can be asked"); }
    catch (e) { toast((e as Error).message, true); }
    setChecking(false);
  };
  const [looking, setLooking] = useState(false);
  const bare = s ? s.volumes.filter((v) => !v.cover || v.cover_fallback).length : 0;
  const pictures = async () => {
    setLooking(true);
    try {
      await api(`series/${s!.id}/covers`, "POST");
      const job = await follow(app), left = (await api(`series/${s!.id}`)).volumes.filter((v: Volume) => !v.cover || v.cover_fallback).length;
      if (!job?.running && left && s?.media_type === "audiobook" && job?.message) {
        toast(job.message);
        return;
      }
      toast(job?.running ? "Still looking. Covers will appear as they are found." : `${left < bare ? `Found ${plural(bare - left, "cover")}` : "No new covers found"}${left ? `. ${left} still missing: open a volume to add your own picture` : ""}`);
    } catch (e) { toast((e as Error).message, true); }
    finally { setLooking(false); }
  };
  const wanted = s ? s.volumes.filter((v) => v.status === "wishlist" || v.status === "missing") : [];
  const priced = wanted.filter((v) => v.shop?.currency === settings.currency), toBuy = priced.reduce((n, v) => n + v.shop!.price, 0);
  if (!s) return <Empty title="That series isn't here"><Link to="/library" className="btn mt-3">Back to library</Link></Empty>;
  const flagged = new Set(s.gaps.map((g) => g.number_milli));
  const items: Item[] = [
    ...s.volumes.map((v) => ({ milli: v.number_milli, number: v.number, volume: v })),
    ...s.gaps.filter((g) => !g.volume_id).map((g) => ({ milli: g.number_milli, number: g.number, gap: g })),
  ].sort((a, b) => a.milli - b.milli);
  const next = [...upcoming.next, ...upcoming.hidden, ...upcoming.finished].find((r) => r.series_id === s.id && !r.recorded);
  const avg = stats.by_series.find((r) => r.id === s.id)?.average;
  const buy = (n: string) => open({ kind: "purchase", target: { volume_id: null, series_id: s.id, series_title: s.title, single: s.single, number: n, price: null, currency: null, format: s.media_type === "audiobook" ? "digital" : "physical", recorded: false } });
  const status = (i: Item) => <>{i.volume?.side_story && <span className="pill text-muted">Side story</span>}{i.volume && !(flagged.has(i.milli) && i.volume.status === "missing") && <Badge kind={i.volume.status} />}{flagged.has(i.milli) && (!i.volume || i.volume.status !== "owned") && <span className="pill" style={{ "--c": "var(--warn)" }}>{i.volume && i.volume.status !== "missing" ? "Gap" : "Missing"}</span>}</>;
  const price = (v?: Volume) => !v ? "" : v.status === "owned" || v.price_paid != null ? money(v.price_paid, v.currency) : v.shop ? "" : v.rrp != null ? money(v.rrp, v.currency) : "";

  return (
    <>
      <Link to="/library" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink mb-4"><LuChevronLeft size={16} />Library</Link>
      <header className="flex gap-4 sm:gap-7 mb-8">
        <div className="w-28 sm:w-44 shrink-0"><Cover audio={s.media_type === "audiobook"} src={s.cover} title={s.title} /></div>
        <div className="min-w-0 flex-1 max-w-2xl">
          <h1 className="text-xl sm:text-3xl font-semibold tracking-tight">{s.title}</h1>
          <p className="text-muted mt-1">{s.author && <><AuthorLinks text={s.author} className="text-ink font-medium" /> · </>}{[MEDIA[s.media_type], s.publisher, s.demographic].filter(Boolean).join(" · ")}</p>
          <div className="flex flex-wrap gap-1.5 mt-3"><Badge kind={s.status} /><GapPill series={s} />{!s.auto_update && <span className="pill" style={{ "--c": "var(--muted)" }}>Not updated automatically</span>}</div>
          <div className="mt-5 max-w-md"><p className="text-sm font-medium mb-1.5"><Progress series={s} />{!s.progress.target_known && s.progress.target > 0 && <span className="text-muted font-normal"> so far</span>}</p><Spines series={s} /></div>
          <p className="mt-4 text-sm"><span className="font-semibold text-base">{spent(s) === "–" ? money(0, settings.currency) : spent(s)}</span> <span className="text-muted">spent{avg != null && `, ${money(avg, stats.currency)} per volume`}{s.money.filter((m) => m.committed).map((m) => `, ${money(m.committed, m.currency)} pre-ordered`)}</span></p>
          {!!priced.length && <p className="text-sm mt-1"><span className="font-semibold">{money(toBuy, settings.currency)}</span> <span className="text-muted">to buy {priced.length === wanted.length ? (priced.length === 1 ? "the one you want" : `all ${priced.length} you want`) : `${priced.length} of the ${wanted.length} you want`}, at today's shop prices</span></p>}
        </div>
      </header>
      {s.notes && <p className="text-muted whitespace-pre-line mb-6 max-w-2xl">{s.notes}</p>}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <Seg label="View" value={view} onChange={setView} options={[["grid", <><LuLayoutGrid size={15} />Grid</>], ["table", <><LuList size={15} />Table</>]]} />
        <div className="flex flex-wrap gap-2">
          <BuySeries series={s} />
          {isOneBook(s) && <button className="btn" onClick={() => open({ kind: "group", books: [s] })}><LuLayers size={15} />Add to a series</button>}
          {s.media_type === "audiobook" && <a className="btn" target="_blank" rel="noopener noreferrer" href={s.source?.audible || "https://www.audible.co.uk/search?keywords=" + encodeURIComponent(s.title)}>Audible</a>}
          {!s.single && s.media_type !== "audiobook" && <button className="btn" onClick={() => open({ kind: "find", series: s })}><LuSearch size={15} />Find volumes</button>}
          {bare > 0 && <button className="btn" disabled={looking} onClick={pictures}><LuImage size={15} />{looking ? "Looking…" : `Find covers (${bare})`}</button>}
          {(s.media_type !== "audiobook" || s.volumes.some((v) => v.format === "physical" && v.isbn13)) &&
            <button className="btn" disabled={checking} onClick={check}><LuTag size={15} />{checking ? "Checking…" : "Check prices"}</button>}
          <button className="btn" onClick={() => open({ kind: "series", series: s })}><LuPencil size={15} />Edit</button>
          <button className="btn btn-primary" onClick={() => open({ kind: "add", tab: "volume", seriesId: s.id })}><LuPlus size={16} />Add volumes</button>
        </div>
      </div>
      {!items.length && <Empty title="No volumes yet">{s.media_type === "audiobook" ? "Choose Add volumes to enter the audio release date or audiobook ISBN." : "Use Find volumes to fill in the whole series, or Add volumes to enter them yourself."}</Empty>}
      {view === "table" && !!items.length ? (
        <div className="panel overflow-x-auto"><table className="w-full text-sm">
          <thead><tr><th className="th">Vol.</th><th className="th">Status</th><th className="th">Released</th><th className="th">Bought</th><th className="th text-right">Price</th><th className="th">Check or buy</th></tr></thead>
          <tbody>{items.map((i) => (
            <tr key={i.volume?.id ?? `g${i.milli}`} className="hover:bg-raised">
              <td className="td font-medium whitespace-nowrap">{i.volume ? <button className="hover:text-accent font-medium" onClick={() => open({ kind: "volume", volume: i.volume!, series: s })}>{i.number}{i.volume.title && ` · ${i.volume.title}`}{i.volume.narrator && <span className="block text-sm text-muted">Read by {i.volume.narrator}</span>}{i.volume.format === "digital" && <span className="text-muted font-normal"> digital</span>}</button> : i.number}</td>
              <td className="td"><span className="flex gap-1">{status(i)}</span></td><td className="td whitespace-nowrap text-muted">{shortDate(i.volume?.release_date)}</td>
              <td className="td whitespace-nowrap text-muted">{shortDate(i.volume?.purchase_date)}</td><td className="td text-right tabular-nums whitespace-nowrap">{i.volume?.shop && i.volume.status !== "owned" && i.volume.price_paid == null ? <ShopPrice shop={i.volume.shop} /> : price(i.volume)}</td>
              <td className="td min-w-72"><StoreLinks links={i.volume?.links ?? i.gap!.links} /></td>
            </tr>))}</tbody></table></div>
      ) : (
        <ul className="grid gap-x-4 gap-y-7 grid-cols-2 sm:grid-cols-[repeat(auto-fill,minmax(165px,1fr))]">
          {items.map((i) => {
            const v = i.volume, want = v?.status !== "owned";
            return (
              <li key={v?.id ?? `g${i.milli}`} className="flex flex-col">
                {v ? (
                  <button className="group text-left rounded-md" aria-label={`Volume ${i.number}, open details`} onClick={() => open({ kind: "volume", volume: v, series: s })}>
                    <div className={`transition-transform duration-150 group-hover:-translate-y-1 ${want ? "opacity-55 group-hover:opacity-90" : ""}`}><Cover audio={s.media_type === "audiobook"} src={v.cover} title={v.title || s.title} number={s.single ? undefined : i.number} /></div>
                  </button>
                ) : (
                  <div className="aspect-[2/3] rounded-md border-2 border-dashed border-warn/60 grid place-content-center text-center"><span className="font-title text-5xl text-warn">{i.number}</span></div>
                )}
                <div className="flex items-baseline justify-between gap-2 mt-2.5"><span className="font-medium">{s.single ? (want ? "This book" : "Your copy") : `Vol. ${i.number}`}{v?.format === "digital" && <span className="text-muted font-normal text-sm"> digital</span>}</span><span className="text-sm text-muted tabular-nums">{price(v)}</span></div>
                {v?.narrator && <p className="text-sm text-muted">Read by {v.narrator}</p>}
                {v?.title && <p className="text-sm text-muted line-clamp-2">{v.title}</p>}
                {want && v?.shop && <p className="mt-0.5"><ShopPrice shop={v.shop} rrp={v.rrp} /></p>}
                <div className="flex flex-wrap items-center gap-1.5 mt-1.5">{status(i)}{want && v?.release_date && <span className="text-xs text-muted">{shortDate(v.release_date)}</span>}</div>
                {want && <div className="mt-2.5 space-y-2"><StoreLinks links={v?.links ?? i.gap!.links} /><button className="btn btn-sm w-full" onClick={() => v ? open({ kind: "purchase", target: volumeTarget(v, s) }) : buy(i.number)}><LuCheck size={14} />Bought it</button></div>}
              </li>
            );
          })}
        </ul>
      )}
      {s.source && (
        <p className="text-xs text-muted mt-7">Volumes from {s.source.provider}{s.source.page && <>, <a className="underline hover:text-ink" target="_blank" rel="noopener noreferrer" href={`https://en.wikipedia.org/wiki/${encodeURIComponent(s.source.page.replaceAll(" ", "_"))}`}>{s.source.page}</a></>}, checked {shortDate(s.source.checked)}. {s.source.slug ? "New recordings appear on your wishlist." : "Shops can have different dates."}{" "}
          <button className="underline hover:text-ink" onClick={async () => { try { await api(`series/${s.id}/source`, "DELETE"); await reload(); toast("This list is no longer followed"); } catch (e) { toast((e as Error).message, true); } }}>Unlink</button></p>
      )}
      {next && (
        <div className="panel p-4 mt-7 flex flex-wrap items-center justify-between gap-3">
          <p><span className="font-medium">Next: volume {next.number}.</span> <span className="text-muted">{next.unannounced ? "This is past the total you set for the series." : "Not recorded yet."}</span></p>
          <div className="flex flex-wrap items-center gap-2"><StoreLinks links={next.links} /><button className="btn btn-sm" onClick={() => open({ kind: "add", tab: "volume", seriesId: s.id, number: next.number })}>Add it</button></div>
        </div>
      )}
    </>
  );
}

import { useEffect, useState } from "react";
import { LuCheck, LuPlus, LuSearch } from "react-icons/lu";
import { api, MEDIA, Media, money, plural, Series, shortDate } from "../api";
import { AuthorLinks, ShopPrice } from "../authors";
import { fold } from "../palette";
import { Link, useApp, useData } from "../state";
import { Badge, Cover, Empty, Field, PageHead, Seg } from "../ui";

interface Item {
  kind: "book" | "series"; title: string; author: string; media: Media; publisher: string; year: number | null; isbn13: string | null;
  rrp: number | null; currency: string | null; release_date: string | null; cover_url: string | null;
  volumes: { number: string }[]; source: string; have: { series_id: number; status: string | null } | null;
}
interface Found { results: Item[]; problems: string[]; more: boolean }

interface Offer { price: number; rrp: number | null; currency: string; shop: string; url: string; in_stock: boolean; cover_url: string | null }

// Kept while the app is open, so coming back from a book returns to the same results.
const last: { q: string; by: string; lang: string; res: Found | null; offers: Record<string, Offer | null>; go: boolean } = { q: "", by: "author", lang: "", res: null, offers: {}, go: false };

/** Opens Find books with this author already searched for. */
export const searchAuthor = (name: string) => { Object.assign(last, { q: name, by: "author", res: null, go: true }); };

function Row({ item, offer, onAdded }: { item: Item; offer?: Offer | null; onAdded: (s: Series, status: string) => void }) {
  const { reload, toast } = useApp();
  const [busy, setBusy] = useState(""), [media, setMedia] = useState<Media>(item.media);
  const add = async (status: string) => {
    setBusy(status);
    try {
      const s: Series = await api("books/add", "POST", { item: { ...item, media, cover_url: item.cover_url ?? offer?.cover_url ?? null, rrp: item.rrp ?? offer?.rrp ?? null, currency: item.currency ?? offer?.currency ?? null }, status });
      await reload();
      onAdded(s, status);
      toast(status === "owned" ? `${s.title} is on your shelf` : `${s.title} is on your wishlist`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy("");
  };
  const series = item.kind === "series";
  return (
    <li className="flex gap-4 p-4">
      <div className="w-14 shrink-0"><Cover audio={media === "audiobook"} src={item.cover_url ?? offer?.cover_url ?? null} title={item.title} /></div>
      <div className="min-w-0 flex-1 flex flex-col md:flex-row md:items-center gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{item.title}</p>
          <p className="text-sm text-muted mt-0.5">{item.author && <><AuthorLinks text={item.author} />{(item.publisher || item.year) && " · "}</>}{[item.publisher, item.release_date ? shortDate(item.release_date) : item.year].filter(Boolean).join(" · ")}</p>
          <p className="text-sm text-muted mt-0.5">{series ? <span className="text-ink">{plural(item.volumes.length, "volume")}</span> : [!offer && item.rrp != null && item.currency && `Cover price ${money(item.rrp, item.currency)}`, item.isbn13 && `ISBN ${item.isbn13}`].filter(Boolean).join(" · ")}</p>
          {offer && <p className="mt-0.5"><ShopPrice shop={{ price: offer.price, currency: offer.currency, name: offer.shop, url: offer.url, stock: offer.in_stock, checked: null }} rrp={offer.rrp ?? item.rrp} /></p>}
        </div>
        {item.have ? (
          <div className="flex items-center gap-2">{item.have.status && <Badge kind={item.have.status} />}<Link to={`/series/${item.have.series_id}`} className="btn btn-sm">Open</Link></div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <select className="field w-auto text-sm" aria-label={`Type of ${item.title}`} value={media} onChange={(e) => setMedia(e.target.value)}>{Object.entries(MEDIA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            {media === "audiobook" && <p className="w-full text-sm text-muted">Check that this is the audio edition. For a different ISBN or release date, use Track audiobook in Upcoming.</p>}
            <button className="btn btn-sm" disabled={!!busy} onClick={() => add("wishlist")}><LuPlus size={14} />{busy === "wishlist" ? "Adding…" : series ? "Add series" : "Wishlist"}</button>
            {!series && <button className="btn btn-sm" disabled={!!busy} onClick={() => add("owned")}><LuCheck size={14} />{busy === "owned" ? "Adding…" : "I own it"}</button>}
          </div>
        )}
      </div>
    </li>
  );
}

export function FindBooks() {
  const { settings } = useData(), { toast } = useApp();
  const [q, setQ] = useState(last.q), [by, setBy] = useState(last.by), [lang, setLang] = useState(last.lang || (settings.region === "PL" ? "pl" : "en"));
  const [res, setRes] = useState<Found | null>(last.res), [busy, setBusy] = useState(false), [error, setError] = useState(""), [filter, setFilter] = useState(""), [type, setType] = useState("");
  useEffect(() => { Object.assign(last, { q, by, lang, res }); }, [q, by, lang, res]);
  const [offers, setOffers] = useState(last.offers), [asking, setAsking] = useState(false), [limit, setLimit] = useState(30);
  useEffect(() => { last.offers = offers; }, [offers]);
  useEffect(() => { if (last.go) { last.go = false; run(); } }, []);
  const run = async (b = by, l = lang) => {
    if (q.trim().length < 2) return;
    setBusy(true); setError(""); setFilter(""); setType(""); setLimit(30);
    try { setRes(await api(`books?q=${encodeURIComponent(q)}&by=${b}&lang=${l}`)); } catch (e) { setError((e as Error).message); setRes(null); }
    setBusy(false);
  };
  const added = (item: Item) => (s: Series, status: string) =>
    setRes((r) => r && { ...r, results: r.results.map((x) => (x === item ? { ...x, have: { series_id: s.id, status: item.kind === "book" ? status : null } } : x)) });
  const shown = (res?.results ?? []).filter((r) => fold(`${r.title} ${r.author}`).includes(fold(filter)) && (!type || r.media === type));
  const unpriced = shown.slice(0, limit).filter((r) => r.kind === "book" && r.isbn13 && !(r.isbn13 in offers));
  const pricing = async () => {
    setAsking(true);
    for (let i = 0; i < unpriced.length; i += 10) { // a few at a time, so they appear as they are found
      const part = unpriced.slice(i, i + 10);
      try {
        const r = await api("books/prices", "POST", { books: part.map((b) => ({ isbn13: b.isbn13, title: b.title })) });
        if (r.problem && !Object.keys(r.offers).length) { toast(`${r.problem}. Try again in a few minutes.`, true); break; }
        setOffers((o) => ({ ...o, ...Object.fromEntries(part.map((b) => [b.isbn13, r.offers[b.isbn13!] ?? null])) }));
      } catch (e) { toast((e as Error).message, true); break; }
    }
    setAsking(false);
  };
  const types = [...new Set((res?.results ?? []).map((r) => r.media))];

  return (
    <>
      <PageHead title="Find books" sub="Search by title, author or ISBN."><Link className="btn" to="/audiobooks">Find audiobook series</Link></PageHead>
      <form className="panel p-4 sm:p-5 mb-5" onSubmit={(e) => { e.preventDefault(); run(); }}>
        <Field label={by === "author" ? "Author" : "Title"} hint="An ISBN works here too">
          {(p) => (
            <div className="flex gap-2">
              <input {...p} className="field" type="search" autoFocus autoComplete="off" placeholder={by === "author" ? "Stephen King" : lang === "pl" ? "Lśnienie" : "The Shining"} value={q} onChange={(e) => setQ(e.target.value)} />
              <button className="btn btn-primary" disabled={busy || q.trim().length < 2}><LuSearch size={16} />{busy ? "Searching…" : "Search"}</button>
            </div>
          )}
        </Field>
        <div className="flex flex-wrap gap-2 mt-4">
          <Seg label="Search by" value={by} onChange={(v) => { setBy(v); if (res) run(v); }} options={[["author", "Author"], ["title", "Title"]]} />
          <Seg label="Editions" value={lang} onChange={(v) => { setLang(v); if (res) run(by, v); }} options={[["pl", "Polish editions"], ["en", "English editions"]]} />
        </div>
      </form>
      {error && <p role="alert" className="text-bad mb-4">{error}</p>}
      {busy && <div aria-busy="true" className="space-y-2">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-24" />)}</div>}
      {!busy && res && (res.results.length ? (
        <>
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <p className="text-muted mr-auto">{shown.length === res.results.length ? `${plural(res.results.length, "result")}${res.more ? ", newest first. Add a word to narrow it down" : ""}` : `${shown.length} of ${res.results.length}`}</p>
            {(asking || unpriced.length > 0) && <button className="btn btn-sm" disabled={asking} onClick={pricing}>{asking ? "Checking prices…" : "Show prices"}</button>}
            {types.length > 1 && <select className="field w-auto" aria-label="Type" value={type} onChange={(e) => setType(e.target.value)}><option value="">All types</option>{types.map((t) => <option key={t} value={t}>{MEDIA[t]}</option>)}</select>}
            {res.results.length > 8 && <input className="field sm:w-56" type="search" aria-label="Filter results" placeholder="Filter results" value={filter} onChange={(e) => setFilter(e.target.value)} />}
          </div>
          <ul className="panel divide-y divide-line">{shown.slice(0, limit).map((r) => <Row key={`${r.kind}-${r.isbn13}-${r.title}-${r.media}`} item={r} offer={r.isbn13 ? offers[r.isbn13] : null} onAdded={added(r)} />)}</ul>
          {shown.length > limit && <button className="btn w-full mt-3" onClick={() => setLimit(limit + 30)}>Show more</button>}
        </>
      ) : <Empty title="Nothing found">{res.problems[0] ? `${res.problems[0]}. Try again in a few minutes.` : `Check the spelling, or switch to ${lang === "pl" ? "English" : "Polish"} editions.`}</Empty>)}
      {!busy && !!res?.results.length && !!res.problems.length && <p className="text-sm text-muted mt-3">{res.problems.join(". ")}, so some books may be missing.</p>}
    </>
  );
}

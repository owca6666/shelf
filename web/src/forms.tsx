import { useState } from "react";
import { LuCheck, LuSearch, LuTrash2 } from "react-icons/lu";
import { api, ApiError, bookName, MEDIA, moneyText, parseMoney, Series, shortDate, Volume } from "./api";
import { ShopPrice } from "./authors";
import { autoFind, FindForm, follow } from "./find";
import { GroupForm } from "./group";
import { IsbnList, volumesIn } from "./isbns";
import { DrawerState, Target, useApp, useData, volumeTarget } from "./state";
import { Badge, Cover, Drawer, Field, Seg, StoreLinks } from "./ui";

type Pending = { file?: File; url?: string; remove?: boolean };

/** Runs a save, turning server field errors into inline messages. */
function useSave() {
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setErrors({});
    try {
      await work();
    } catch (e) {
      const fields = (e as ApiError).fields ?? {};
      setErrors({ ...fields, "": (e as Error).message });
      setBusy(false);
    }
  };
  return { busy, errors, setErrors, run };
}

async function saveCover(kind: "series" | "volumes", id: number, p: Pending, warn: (t: string, bad: boolean) => void) {
  try {
    if (p.file) await api(`${kind}/${id}/cover`, "POST", p.file);
    else if (p.url) await api(`${kind}/${id}/cover`, "POST", { url: p.url });
    else if (p.remove) await api(`${kind}/${id}/cover`, "DELETE");
  } catch (e) {
    warn(`Saved, but the cover wasn't: ${(e as Error).message}`, true);
  }
}

function CoverField({ current, value, onChange }: { current: string | null; value: Pending; onChange: (p: Pending) => void }) {
  return (
    <div>
      <Field label="Cover image" hint={value.file ? value.file.name : "Paste an image link, or upload a file"}>
        {(p) => <input {...p} className="field" type="url" inputMode="url" placeholder="https://…" value={value.url ?? ""} onChange={(e) => onChange({ url: e.target.value })} />}
      </Field>
      <div className="flex flex-wrap items-center gap-2 mt-2">
        <label className="btn btn-sm focus-within:outline-2 focus-within:outline-accent">Upload
          <input type="file" className="sr-only" accept="image/jpeg,image/png,image/webp,image/gif" onChange={(e) => e.target.files[0] && onChange({ file: e.target.files[0] })} />
        </label>
        {current && <button type="button" className="btn btn-sm" onClick={() => onChange(value.remove ? {} : { remove: true })}>{value.remove ? "Keep cover" : "Remove cover"}</button>}
      </div>
    </div>
  );
}

function Footer({ busy, error, label, children }: { busy: boolean; error?: string; label: string; children?: any }) {
  return (
    <footer className="border-t border-line px-5 py-3 shrink-0" style={{ paddingBottom: "max(.75rem, env(safe-area-inset-bottom))" }}>
      {error && <p role="alert" className="text-sm text-bad mb-2">{error}</p>}
      <div className="flex items-center gap-2">
        <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : label}</button>
        {children}
      </div>
    </footer>
  );
}
const Body = ({ children }) => <div className="flex-1 overflow-y-auto overscroll-contain px-5 py-5 space-y-4">{children}</div>;

// --- series ---------------------------------------------------------------
function SeriesForm({ series, tabs }: { series?: Series; tabs?: any }) {
  const app = useApp(), { open, reload, toast, go } = app;
  const { series: all } = useData();
  const { busy, errors, setErrors, run } = useSave();
  const [f, setF] = useState(() => ({
    title: series?.title ?? "", media_type: series?.media_type ?? "manga", status: series?.status ?? "ongoing",
    total_volumes: series?.total_volumes?.toString() ?? "", publisher: series?.publisher ?? "", author: series?.author ?? "",
    demographic: series?.demographic ?? "", notes: series?.notes ?? "", range: "", auto_update: series?.auto_update ?? true,
  }));
  const [cover, setCover] = useState<Pending>({});
  const [found, setFound] = useState<{ results: any[]; problems: string[] } | null>(null);
  const [looking, setLooking] = useState(false), [auto, setAuto] = useState(true);
  const set = (k: string) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const publishers = [...new Set(all.map((s) => s.publisher).filter(Boolean))].sort();

  const lookup = async () => {
    setLooking(true);
    try { setFound(await api(`lookup/series?q=${encodeURIComponent(f.title)}`)); }
    catch (e) { setErrors({ title: (e as Error).message }); }
    setLooking(false);
  };
  const pick = (r) => {
    setF((x) => ({ ...x, title: r.title, media_type: r.media_type, status: r.status, author: x.author || r.author, total_volumes: x.total_volumes || (r.total_volumes?.toString() ?? "") }));
    if (r.cover_url) setCover({ url: r.cover_url });
    setFound(null);
  };
  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      const { range, ...rest } = f;
      const s: Series = await api(series ? `series/${series.id}` : "series", series ? "PATCH" : "POST", series ? rest : f);
      await saveCover("series", s.id, cover, toast);
      await reload();
      open(null);
      toast(series ? "Series saved" : `Added ${s.title}`);
      if (!series) { go(`/series/${s.id}`); if (auto && s.media_type !== "audiobook") autoFind(app, s); }
    });
  };
  const remove = () => {
    if (!confirm(`Delete "${series!.title}" and its ${series!.volumes.length} volumes? This can't be undone.`)) return;
    run(async () => { await api(`series/${series!.id}`, "DELETE"); open(null); go("/library"); await reload(); toast("Series deleted"); });
  };

  return (
    <form className="flex-1 min-h-0 flex flex-col" onSubmit={submit}>
      <Body>
        {tabs}
        {!series && <p className="text-sm text-muted">Looking for a single book, or everything by an author? <button type="button" className="text-accent font-medium" onClick={() => { open(null); go("/find"); }}>Use Find books</button></p>}
        <Field label="Title" error={errors.title}>
          {(p) => (
            <div className="flex gap-2">
              <input {...p} className="field" required data-focus={(!series) || undefined} value={f.title} onChange={set("title")} />
              {f.media_type !== "other" && f.media_type !== "audiobook" && <button type="button" className="btn" disabled={looking || f.title.trim().length < 2} onClick={lookup}><LuSearch size={15} />{looking ? "Looking…" : "Look up"}</button>}
            </div>
          )}
        </Field>
        {found && f.media_type !== "audiobook" && (
          <div className="panel divide-y divide-line overflow-hidden">
            {found.results.map((r, i) => (
              <button key={i} type="button" className="flex w-full items-center gap-3 p-2.5 text-left hover:bg-raised" onClick={() => pick(r)}>
                <span className="w-9 shrink-0"><Cover src={r.cover_url} title={r.title} /></span>
                <span className="min-w-0"><span className="block font-medium truncate">{r.title}</span>
                  <span className="block text-sm text-muted">{MEDIA[r.media_type]}{r.total_volumes ? `, ${r.total_volumes} volumes in Japan` : ""} · {r.source}</span></span>
              </button>
            ))}
            {!found.results.length && <p className="p-3 text-sm text-muted">{found.problems[0] ? `${found.problems[0]}. ` : "No match. "}You can fill everything in by hand.</p>}
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">{(p) => <select {...p} className="field" value={f.media_type} onChange={set("media_type")}>{Object.entries(MEDIA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
          <Field label="Status">{(p) => <select {...p} className="field" value={f.status} onChange={set("status")}><option value="ongoing">Ongoing</option><option value="completed">Completed</option><option value="hiatus">Hiatus</option><option value="dropped">Dropped</option></select>}</Field>
          <Field label="Total volumes" error={errors.total_volumes} hint="Leave blank if unknown">{(p) => <input {...p} className="field" inputMode="numeric" value={f.total_volumes} onChange={set("total_volumes")} />}</Field>
          <Field label="Publisher">{(p) => <><input {...p} className="field" list="publishers" value={f.publisher} onChange={set("publisher")} /><datalist id="publishers">{publishers.map((x) => <option key={x} value={x} />)}</datalist></>}</Field>
        </div>
        {!series && <Field label="Volumes you already own" hint="For example 1-6, 8-10, 14.5. You can add prices later.">{(p) => <input {...p} className="field" value={f.range} onChange={set("range")} />}</Field>}
        {f.media_type === "audiobook" && <p className="text-sm text-muted">To follow a series automatically, search in Audiobooks. You can also add volumes by hand.</p>}
        {!series && f.media_type !== "audiobook" && (
          <label className="flex items-start gap-2.5 text-sm"><input type="checkbox" className="size-4 mt-0.5 accent-[var(--accent-fill)]" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
            <span><span className="font-medium">Find the volumes for me</span><span className="block text-muted">Adds every published volume with its ISBN and release date. Ones you don't own go on your wishlist.</span></span></label>
        )}
        {series && (
          <label className="flex items-start gap-2.5 text-sm"><input type="checkbox" className="size-4 mt-0.5 accent-[var(--accent-fill)]" checked={f.auto_update} onChange={(e) => setF((x) => ({ ...x, auto_update: e.target.checked }))} />
            <span><span className="font-medium">Update automatically</span><span className="block text-muted">{f.media_type === "audiobook" ? "Check linked series for new recordings and audiobook ISBNs for dates and covers." : <>Untick to leave this {series.single ? "book" : "series"} out when Shelf looks for new volumes, dates and covers.</>}</span></span></label>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Author">{(p) => <input {...p} className="field" value={f.author} onChange={set("author")} />}</Field>
          <Field label="Demographic">{(p) => <input {...p} className="field" placeholder="Shonen, Seinen…" value={f.demographic} onChange={set("demographic")} />}</Field>
        </div>
        <CoverField current={series?.cover_fallback ? null : series?.cover ?? null} value={cover} onChange={setCover} />
        <Field label="Notes">{(p) => <textarea {...p} className="field" rows={3} value={f.notes} onChange={set("notes")} />}</Field>
      </Body>
      <Footer busy={busy} error={errors[""]} label={series ? "Save series" : "Add series"}>
        {series && <button type="button" className="btn btn-danger ml-auto" onClick={remove} disabled={busy}><LuTrash2 size={15} />Delete</button>}
      </Footer>
    </form>
  );
}

// --- volume ---------------------------------------------------------------
function VolumeForm({ volume, series, seriesId, number, tabs }: { volume?: Volume; series?: Series; seriesId?: number; number?: string; tabs?: any }) {
  const { open, reload, toast, go } = useApp();
  const { series: all, settings, stores, upcoming } = useData();
  const { busy, errors, setErrors, run } = useSave();
  const [bulk, setBulk] = useState(false), [isbns, setIsbns] = useState<Record<string, string>>({});
  const [f, setF] = useState(() => {
    const audio = all.find((s) => s.id === seriesId)?.media_type === "audiobook";
    const cur = volume?.currency ?? settings.currency;
    return {
      series_id: String(volume?.series_id ?? seriesId ?? ""), number: volume?.number ?? number ?? "", title: volume?.title ?? "",
      narrator: volume?.narrator ?? "", side_story: volume?.side_story ?? false,
      format: volume?.format ?? (audio ? "digital" : "physical"), status: volume?.status ?? (audio ? "wishlist" : "owned"), isbn13: volume?.isbn13 ?? "", asin: volume?.asin ?? "",
      release_date: volume?.release_date ?? "", purchase_date: volume?.purchase_date ?? "", price_paid: moneyText(volume?.price_paid ?? null, cur),
      rrp: moneyText(volume?.rrp ?? null, cur), currency: cur, purchased_from: volume?.purchased_from ?? "", notes: volume?.notes ?? "",
      store_urls: { ...(volume?.store_urls ?? {}) } as Record<string, string>,
    };
  });
  const [cover, setCover] = useState<Pending>({});
  const [note, setNote] = useState("");
  const [looking, setLooking] = useState(false);
  const set = (k: string) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const audio = all.find((s) => s.id === Number(f.series_id))?.media_type === "audiobook";
  const owned = f.status === "owned";

  const lookup = async () => {
    setLooking(true);
    setNote("");
    try {
      const r = await api(`lookup/isbn/${encodeURIComponent(f.isbn13)}`);
      if (r.found) {
        setF((x) => ({ ...x, release_date: x.release_date || r.result.release_date || "" }));
        if (r.result.cover_url && (!volume?.cover || volume.cover_fallback) && !cover.file) setCover({ url: r.result.cover_url });
        setNote(`Found "${r.result.title ?? "this book"}" on ${r.sources.join(" and ")}${r.result.release_date ? "" : ". No exact release date given"}.`);
      } else setNote(`${r.problems.length ? r.problems.join(". ") : "Not listed yet"}. You can fill it in by hand.`);
      setErrors({});
    } catch (e) { setErrors({ isbn13: (e as Error).message }); }
    setLooking(false);
  };

  const submit = (e) => {
    e.preventDefault();
    const prices: Record<string, number | null> = {};
    for (const k of ["price_paid", "rrp"] as const) {
      try { prices[k] = parseMoney(f[k], f.currency.toUpperCase()); }
      catch (err) { setErrors({ [k]: (err as Error).message }); return; }
    }
    run(async () => {
      if (bulk && !volume) {
        const r = await api(`series/${f.series_id}/range`, "POST", {
          range: f.number, side_story: f.side_story, format: f.format, status: f.status, currency: f.currency, ...prices,
          purchase_date: owned ? f.purchase_date : "", purchased_from: f.purchased_from,
          isbns: Object.fromEntries(volumesIn(f.number).filter((n) => isbns[n]?.trim()).map((n) => [n, isbns[n].trim()])),
        });
        toast(`Added ${r.added} ${r.added === 1 ? "volume" : "volumes"}${r.skipped ? `, ${r.skipped} already there` : ""}${r.isbns ? `, ${r.isbns} ISBNs filled in` : ""}`);
      } else {
        const v: Volume = await api(volume ? `volumes/${volume.id}` : "volumes", volume ? "PATCH" : "POST", { ...f, ...prices, series_id: Number(f.series_id) });
        await saveCover("volumes", v.id, cover, toast);
        toast(volume ? "Volume saved" : `Added volume ${v.number}`);
      }
      await reload();
      open(null);
      if (!volume && (audio || f.isbn13 || Object.values(isbns).some(Boolean))) follow({ reload });
    });
  };
  const takeOut = () => {
    if (!confirm("Take this book out of the series? It stays in your library as a book of its own.")) return;
    run(async () => { const s: Series = await api(`volumes/${volume!.id}/take-out`, "POST"); await reload(); open(null); go(`/series/${s.id}`); toast(`${s.title} is on its own again`); });
  };
  const remove = () => {
    if (!confirm(`Delete volume ${volume!.number}? This can't be undone.`)) return;
    run(async () => { await api(`volumes/${volume!.id}`, "DELETE"); await reload(); open(null); toast("Volume deleted"); });
  };

  return (
    <form className="flex-1 min-h-0 flex flex-col" onSubmit={submit}>
      <Body>
        {tabs}
        {volume && series && (
          <div className="flex gap-4">
            <div className="w-24 shrink-0"><Cover audio={series.media_type === "audiobook"} src={volume.cover} title={series.title} number={volume.number} /></div>
            <div className="min-w-0 space-y-2.5">
              <p className="font-medium">{bookName(series.title, volume.number, series.single)}</p>
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted"><Badge kind={volume.status} />{volume.release_date && <span>{volume.release_date > upcoming.today ? "Due" : "Released"} {shortDate(volume.release_date)}</span>}</div>
              {volume.shop && <p><ShopPrice shop={volume.shop} rrp={volume.rrp} /></p>}
              <div><p className="text-xs text-muted mb-1.5">Check or buy</p><StoreLinks links={volume.links} /></div>
              {volume.status !== "owned" && <button type="button" className="btn btn-sm btn-primary" onClick={() => open({ kind: "purchase", target: volumeTarget(volume, series) })}><LuCheck size={15} />Mark as purchased</button>}
            </div>
          </div>
        )}
        {!volume && (
          <Field label="Series" error={errors.series_id}>
            {(p) => <select {...p} className="field" required value={f.series_id} onChange={(e) => {
              const id = e.target.value, audio = all.find((s) => s.id === Number(id))?.media_type === "audiobook";
              setF((x) => ({ ...x, series_id: id, format: audio ? "digital" : "physical", status: audio ? "wishlist" : "owned", narrator: "", side_story: false }));
            }}><option value="">Choose a series</option>{all.map((s) => <option key={s.id} value={s.id}>{s.title} · {MEDIA[s.media_type]}</option>)}</select>}
          </Field>
        )}
        {!volume && <Seg label="How many" value={bulk ? "many" : "one"} onChange={(v) => setBulk(v === "many")} options={[["one", "One volume"], ["many", "Several at once"]]} />}
        <div className="grid grid-cols-2 gap-3">
          <Field label={bulk ? "Volumes" : "Volume number"} error={errors.number_milli} hint={bulk ? "Such as 1-6, 8" : "Decimals work, such as 14.5"}>{(p) => <input {...p} className="field" required inputMode={bulk ? "text" : "decimal"} data-focus={(!volume && !!seriesId) || undefined} value={f.number} onChange={set("number")} />}</Field>
          <Field label="Status">{(p) => <select {...p} className="field" value={f.status} onChange={set("status")}><option value="owned">Owned</option><option value="preorder">Pre-order</option><option value="wishlist">Wishlist</option><option value="missing">Missing</option></select>}</Field>
        </div>
        {all.some((s) => s.id === Number(f.series_id) && !s.single) && (
          <label className="flex items-start gap-2.5 text-sm">
            <input type="checkbox" className="size-4 shrink-0 mt-0.5 accent-[var(--accent-fill)]" checked={f.side_story}
              onChange={(e) => setF((x) => ({ ...x, side_story: e.target.checked }))} />
            <span><span className="font-medium">{bulk ? "Mark new volumes as side stories" : "Mark as side story"}</span>
              <span className="block text-muted">Keep separate from main series progress. Leave unchecked for automatic numbering.</span>
            </span>
          </label>
        )}
        {!bulk && audio && <Field label="Narrator" error={errors.narrator}>{(p) => <input {...p} className="field" value={f.narrator} onChange={set("narrator")} />}</Field>}
        {bulk && !!volumesIn(f.number).length && <IsbnList numbers={volumesIn(f.number)} value={isbns} onChange={setIsbns} />}
        {!bulk && (
          <Field label="ISBN" error={errors.isbn13 || errors.isbn10} hint={note || "10 or 13 digits. Makes shop links exact."}>
            {(p) => (
              <div className="flex gap-2">
                <input {...p} className="field" inputMode="text" value={f.isbn13} onChange={set("isbn13")} />
                <button type="button" className="btn" disabled={looking || !f.isbn13} onClick={lookup}><LuSearch size={15} />{looking ? "Looking…" : "Look up"}</button>
              </div>
            )}
          </Field>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label={f.status === "preorder" ? "Pre-order price" : "Price paid"} error={errors.price_paid} hint={bulk ? "For each volume" : undefined}>{(p) => <input {...p} className="field" inputMode="decimal" placeholder="0.00" value={f.price_paid} onChange={set("price_paid")} />}</Field>
          <Field label="Cover price" error={errors.rrp}>{(p) => <input {...p} className="field" inputMode="decimal" value={f.rrp} onChange={set("rrp")} />}</Field>
          {owned && <Field label="Purchase date" error={errors.purchase_date}>{(p) => <input {...p} type="date" className="field" value={f.purchase_date} onChange={set("purchase_date")} />}</Field>}
          {!bulk && <Field label="Release date" error={errors.release_date}>{(p) => <input {...p} type="date" className="field" value={f.release_date} onChange={set("release_date")} />}</Field>}
          <Field label="Format">{(p) => <select {...p} className="field" value={f.format} onChange={set("format")}><option value="physical">Physical</option><option value="digital">Digital</option></select>}</Field>
          <Field label="Currency" error={errors.currency}>{(p) => <input {...p} className="field uppercase" maxLength={3} value={f.currency} onChange={set("currency")} />}</Field>
        </div>
        {!bulk && (
          <details className="group">
            <summary className="text-sm font-medium text-accent">More details</summary>
            <div className="space-y-4 mt-4">
              <div className="grid grid-cols-2 gap-3">
                <Field label={series?.media_type === "other" ? "Book title" : "Volume title"}>{(p) => <input {...p} className="field" value={f.title} onChange={set("title")} />}</Field>
                <Field label="Bought from">{(p) => <input {...p} className="field" value={f.purchased_from} onChange={set("purchased_from")} />}</Field>
                <Field label="ASIN" error={errors.asin} hint={audio ? "Optional Audible product identifier for this recording" : "Only needed for Kindle editions"}>{(p) => <input {...p} className="field" value={f.asin} onChange={set("asin")} />}</Field>
              </div>
              {volume?.cover_fallback && <p className="text-sm text-muted">Showing artwork from your library. Add a cover here to use the recording's own artwork.</p>}
              <CoverField current={volume?.cover_fallback ? null : volume?.cover ?? null} value={cover} onChange={setCover} />
              <fieldset className="space-y-2">
                <legend className="text-sm font-medium mb-1">{audio ? "Saved audiobook links" : "Exact shop links"}</legend>
                {errors.store_urls && <p className="text-xs text-bad">{errors.store_urls}</p>}
                {(audio ? [{ key: "audible-uk", name: "Audible UK" }, ...stores.filter((s) => s.key !== "audible-uk" && f.store_urls[s.key!])]
                  : stores.filter((s) => s.enabled || f.store_urls[s.key!])).map((s) => (
                  <input key={s.key} type="url" aria-label={`${s.name} link`} className="field" placeholder={`${s.name} product page`} value={f.store_urls[s.key!] ?? ""}
                    onChange={(e) => setF((x) => ({ ...x, store_urls: { ...x.store_urls, [s.key!]: e.target.value } }))} />
                ))}
              </fieldset>
              <Field label="Notes">{(p) => <textarea {...p} className="field" rows={3} value={f.notes} onChange={set("notes")} />}</Field>
              {volume && series && !series.single && <button type="button" className="btn btn-sm" disabled={busy} onClick={takeOut}>Take out of series</button>}
            </div>
          </details>
        )}
      </Body>
      <Footer busy={busy} error={errors[""]} label={volume ? "Save volume" : bulk ? "Add volumes" : "Add volume"}>
        {volume && <button type="button" className="btn btn-danger ml-auto" onClick={remove} disabled={busy}><LuTrash2 size={15} />Delete</button>}
      </Footer>
    </form>
  );
}

// --- mark as purchased ----------------------------------------------------
function PurchaseForm({ target }: { target: Target }) {
  const { open, reload, toast } = useApp();
  const { settings, stores, upcoming } = useData();
  const { busy, errors, setErrors, run } = useSave();
  const currency = target.currency ?? settings.currency;
  const [f, setF] = useState(() => ({ price: moneyText(target.price, currency), date: upcoming.today, from: "", format: target.format }));
  const set = (k: string) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = (e) => {
    e.preventDefault();
    let price: number | null;
    try { price = parseMoney(f.price, currency); } catch (err) { setErrors({ price_paid: (err as Error).message }); return; }
    run(async () => {
      await api("purchase", "POST", {
        ...(target.volume_id ? { volume_id: target.volume_id } : { series_id: target.series_id, number: target.number, format: f.format }),
        price_paid: price, currency, purchase_date: f.date, ...(f.from ? { purchased_from: f.from } : {}),
      });
      await reload();
      open(null);
      toast(`${bookName(target.series_title, target.number, target.single)} is on your shelf`);
    });
  };
  return (
    <form className="flex-1 min-h-0 flex flex-col" onSubmit={submit}>
      <Body>
        <p className="font-medium">{bookName(target.series_title, target.number, target.single)}</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label={`Price paid (${currency})`} error={errors.price_paid} hint="Leave blank if you don't know">{(p) => <input {...p} className="field" inputMode="decimal" data-focus placeholder="0.00" value={f.price} onFocus={(e) => e.target.select()} onChange={set("price")} />}</Field>
          <Field label="Purchase date" error={errors.purchase_date}>{(p) => <input {...p} type="date" required className="field" value={f.date} onChange={set("date")} />}</Field>
          <Field label="Bought from">{(p) => <><input {...p} className="field" list="shops" value={f.from} onChange={set("from")} /><datalist id="shops">{stores.map((s) => <option key={s.key} value={s.name} />)}</datalist></>}</Field>
          {!target.volume_id && <Field label="Format">{(p) => <select {...p} className="field" value={f.format} onChange={set("format")}><option value="physical">Physical</option><option value="digital">Digital</option></select>}</Field>}
        </div>
      </Body>
      <Footer busy={busy} error={errors[""]} label="Mark as purchased" />
    </form>
  );
}

export function Drawers() {
  const { drawer, open } = useApp();
  const { series } = useData();
  if (!drawer) return null;
  const close = () => open(null);
  if (drawer.kind === "purchase") return <Drawer key="p" title="Mark as purchased" onClose={close}><PurchaseForm target={drawer.target} /></Drawer>;
  if (drawer.kind === "group") return <Drawer key="g" title={drawer.books.length === 1 ? "Add to a series" : "Make a series"} onClose={close}><GroupForm books={drawer.books} onDone={drawer.onDone} /></Drawer>;
  if (drawer.kind === "find") return <Drawer key="f" title="Find volumes" quiet onClose={close}><FindForm series={drawer.series} found={drawer.found} /></Drawer>;
  if (drawer.kind === "series") return <Drawer key="s" title="Edit series" onClose={close}><SeriesForm series={drawer.series} /></Drawer>;
  if (drawer.kind === "volume") return <Drawer key="v" title={drawer.series.single ? "Book details" : `Volume ${drawer.volume.number}`} onClose={close}><VolumeForm volume={drawer.volume} series={drawer.series} /></Drawer>;
  const tab = series.length ? drawer.tab : "series";
  const tabs = !!series.length && <Seg label="What to add" value={tab} onChange={(t) => open({ ...drawer, tab: t } as DrawerState)} options={[["series", "New series"], ["volume", "Volumes"]]} />;
  return (
    <Drawer key="a" title="Add to your shelf" onClose={close}>
      {tab === "series" ? <SeriesForm tabs={tabs} /> : <VolumeForm tabs={tabs} seriesId={drawer.seriesId} number={drawer.number} />}
    </Drawer>
  );
}

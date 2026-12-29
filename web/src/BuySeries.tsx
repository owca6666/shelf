import { useState } from "react";
import { LuCheck } from "react-icons/lu";
import { api, MEDIA, plural, Series } from "./api";
import { useApp, useData } from "./state";
import { Drawer } from "./ui";

export function BuySeries({ series, compact = false }: { series: Series; compact?: boolean }) {
  const { upcoming } = useData(), { reload, toast } = useApp();
  const [show, setShow] = useState(false), [include, setInclude] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const pending = series.volumes.filter((v) => v.status !== "owned");
  if (series.single || !pending.length) return null;
  const available = pending.filter((v) => v.status !== "preorder" && (!v.release_date || v.release_date <= upcoming.today));
  const later = pending.length - available.length;
  const selected = include ? pending : available;
  const undated = selected.filter((v) => !v.release_date).length;
  const close = () => { if (!busy) setShow(false); };
  const buy = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await api("series/" + series.id + "/purchase", "POST", {
        volume_ids: selected.map((v) => v.id), include_upcoming: include,
      });
      setShow(false);
      await reload().catch((e) => toast((e as Error).message, true));
      toast("Marked " + plural(result.updated, "volume") + " as bought");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  return <>
    <button className={compact ? "btn btn-sm" : "btn"} onClick={() => { setError(""); setInclude(false); setShow(true); }}>
      <LuCheck size={15} />Mark series bought
    </button>
    {show && <Drawer title="Mark series bought" quiet onClose={close}>
      <div className="p-5 space-y-4 overflow-y-auto">
        <div><h3 className="font-semibold">{series.title}</h3><p className="text-sm text-muted">{MEDIA[series.media_type]}</p></div>
        <p>Mark <strong>{plural(selected.length, "volume")}</strong> in this edition as owned?
          {!!undated && <> Includes {undated} with no release date.</>}</p>
        {!!later && <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-4" checked={include} disabled={busy} onChange={(e) => setInclude(e.target.checked)} />
          Include future releases and pre-orders ({later})
        </label>}
        {!!selected.length && <ul className="divide-y divide-line max-h-60 overflow-y-auto text-sm">
          {selected.map((v) => <li className="py-2" key={v.id}>
            Vol. {v.number} {v.title} <span className="text-muted"> &middot; {v.format} &middot; {v.release_date || "Undated"}{v.status === "preorder" && " / Pre-order"}</span>
          </li>)}
        </ul>}
        <p className="text-sm text-muted">Only listed volumes change. Existing prices and purchase dates stay as entered. No purchases are made at a shop.</p>
        {error && <p className="text-bad text-sm" role="alert">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <button data-focus className="btn" disabled={busy} onClick={close}>Cancel</button>
          <button className="btn btn-primary" disabled={busy || !selected.length} onClick={buy}>{busy ? "Saving..." : "Mark " + selected.length + " bought"}</button>
        </div>
      </div>
    </Drawer>}
  </>;
}

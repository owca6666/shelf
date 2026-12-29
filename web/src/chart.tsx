import { useEffect, useRef, useState } from "react";
import { MEDIA, Media, money, Month, monthName, Stats } from "./api";
import { Seg } from "./ui";

const KEYS: Media[] = Object.keys(MEDIA) as Media[];
const COLOR: Record<Media, string> = { light_novel: "var(--s-ln)", manga: "var(--s-manga)", other: "var(--s-other)", audiobook: "var(--s-audio)" };
type Row = Record<Media, number> & { label: string; tick: string; count: number };

function rows(stats: Stats, mode: string, today: string): Row[] {
  const blank = () => ({ light_novel: 0, manga: 0, other: 0, audiobook: 0, count: 0 });
  if (mode === "year") {
    const by = new Map<string, any>();
    for (const m of stats.months) {
      const y = m.month.slice(0, 4), r = by.get(y) ?? blank();
      for (const k of [...KEYS, "count"] as (keyof Month)[]) r[k] += m[k];
      by.set(y, r);
    }
    const ys = [...by.keys(), today.slice(0, 4)].map(Number), first = Math.min(...ys), last = Math.max(...ys);
    return Array.from({ length: last - first + 1 }, (_, i) => String(first + i)).map((y) => ({ ...(by.get(y) ?? blank()), label: y, tick: y }));
  }
  const by = new Map(stats.months.map((m) => [m.month, m]));
  const [y, m] = today.split("-").map(Number);
  return Array.from({ length: 12 }, (_, i) => {
    const d = new Date(Date.UTC(y, m - 12 + i, 1)), key = d.toISOString().slice(0, 7);
    return { ...blank(), ...(by.get(key) ?? {}), label: monthName(key), tick: monthName(key, "short").slice(0, 3) };
  });
}

function niceMax(v: number): number {
  const p = 10 ** Math.floor(Math.log10(v));
  return [1, 2, 4, 5, 10].map((k) => k * p).find((x) => x >= v)!;
}

export function SpendChart({ stats, today }: { stats: Stats; today: string }) {
  const [mode, setMode] = useState("month");
  const [table, setTable] = useState(false);
  const [hover, setHover] = useState<number | null>(null);
  const [w, setW] = useState(600);
  const box = useRef<HTMLDivElement>();
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  const data = rows(stats, mode, today), total = (r: Row) => KEYS.reduce((a, k) => a + r[k], 0);
  const used = KEYS.filter((k) => data.some((r) => r[k]));
  const H = 230, left = 46, bottom = 24, top = 10, plot = H - bottom - top;
  const max = niceMax(Math.max(1000, ...data.map(total)));
  const step = (w - left) / data.length, bar = Math.min(28, step * 0.62);
  const y = (v: number) => top + plot * (1 - v / max);
  const cur = stats.currency, short = (v: number) => money(v, cur).replace(/[.,]00(?=\D*$)/, "");

  return (
    <section className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="font-semibold">Spend over time</h2>
        <div className="flex items-center gap-2">
          <button className="btn btn-sm border-transparent text-muted" aria-pressed={table} onClick={() => setTable(!table)}>{table ? "Show chart" : "Show table"}</button>
          <Seg label="Group by" value={mode} onChange={(m) => { setMode(m); setHover(null); }} options={[["month", "12 months"], ["year", "By year"]]} />
        </div>
      </div>
      {used.length > 1 && !table && <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted mb-1">{used.map((k) => <li key={k} className="flex items-center gap-1.5"><span className="size-2.5 rounded-xs" style={{ background: COLOR[k] }} />{MEDIA[k]}</li>)}</ul>}
      <div ref={box} className="relative">
        {table ? (
          <div className="overflow-x-auto"><table className="w-full text-sm tabular-nums"><thead><tr><th className="th">Period</th>{KEYS.map((k) => <th key={k} className="th text-right">{MEDIA[k]}</th>)}<th className="th text-right">Total</th></tr></thead>
            <tbody>{data.map((r) => <tr key={r.label}><td className="td whitespace-nowrap">{r.label}</td>{KEYS.map((k) => <td key={k} className="td text-right">{money(r[k], cur)}</td>)}<td className="td text-right font-medium">{money(total(r), cur)}</td></tr>)}</tbody></table></div>
        ) : (
          <svg width={w} height={H} className="block" role="img" aria-label={`Spend by ${mode}. Use Show table for the figures.`} onMouseLeave={() => setHover(null)}>
            {[0, 0.5, 1].map((t) => <g key={t}><line x1={left} x2={w} y1={y(max * t)} y2={y(max * t)} stroke="var(--line)" /><text x={left - 8} y={y(max * t) + 4} textAnchor="end" fontSize="11.5" fill="var(--muted)">{short(max * t)}</text></g>)}
            {data.map((r, i) => {
              const cx = left + step * (i + 0.5);
              let base = 0;
              const present = KEYS.filter((k) => r[k]);
              return (
                <g key={r.label} onMouseEnter={() => setHover(i)} onClick={() => setHover(i)}>
                  <rect x={left + step * i} y={0} width={step} height={H} fill={hover === i ? "var(--raised)" : "transparent"} opacity=".6" />
                  {present.map((k, j) => {
                    const y1 = y(base + r[k]), last = j === present.length - 1, h = Math.max(1, y(base) - y1 - (j ? 2 : 0)), rad = last ? Math.min(4, h) : 0, x = cx - bar / 2;
                    base += r[k];
                    return <path key={k} fill={COLOR[k]} d={`M${x},${y1 + h}V${y1 + rad}Q${x},${y1} ${x + rad},${y1}H${x + bar - rad}Q${x + bar},${y1} ${x + bar},${y1 + rad}V${y1 + h}Z`} />;
                  })}
                  {(step > 30 || i % 2 === data.length % 2) && <text x={cx} y={H - 6} textAnchor="middle" fontSize="11.5" fill="var(--muted)">{r.tick}</text>}
                </g>
              );
            })}
          </svg>
        )}
        {!table && hover != null && data[hover] && (
          <div className="absolute pointer-events-none panel px-3 py-2 text-sm z-10" style={{ boxShadow: "var(--shadow)", top: 0, ...(hover < data.length / 2 ? { left: left + step * (hover + 1) + 4 } : { right: w - (left + step * hover) + 4 }) }}>
            <p className="font-medium whitespace-nowrap">{data[hover].label}</p>
            <p className="text-lg font-semibold tabular-nums">{money(total(data[hover]), cur)}</p>
            {used.filter((k) => data[hover][k]).map((k) => <p key={k} className="flex items-center gap-1.5 text-muted whitespace-nowrap"><span className="size-2 rounded-xs" style={{ background: COLOR[k] }} />{MEDIA[k]} <span className="tabular-nums ml-auto pl-3 text-ink">{money(data[hover][k], cur)}</span></p>)}
          </div>
        )}
      </div>
      {stats.undated_spend > 0 && <p className="text-xs text-muted mt-2">{money(stats.undated_spend, cur)} has no purchase date, so it isn't on this chart.</p>}
    </section>
  );
}

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, ApiError, Overview, Release, Series, Volume } from "./api";

export type Target = { volume_id: number | null; series_id: number; series_title: string; single: boolean; number: string; price: number | null; currency: string | null; format: string; recorded: boolean };
export type DrawerState =
  | { kind: "add"; tab: "series" | "volume"; seriesId?: number; number?: string }
  | { kind: "series"; series: Series }
  | { kind: "volume"; volume: Volume; series: Series }
  | { kind: "group"; books: Series[]; onDone?: () => void }
  | { kind: "find"; series: Series; found?: any }
  | { kind: "purchase"; target: Target }
  | null;

interface App {
  data: Overview | null; error: string; reload: () => Promise<void>; toast: (text: string, bad?: boolean) => void;
  drawer: DrawerState; open: (d: DrawerState) => void; path: string; go: (to: string) => void;
}
const Ctx = createContext<App | null>(null);
export const useApp = () => useContext<App>(Ctx);
/** For anything rendered after the first load. */
export const useData = () => useContext<App>(Ctx).data as Overview;

export function AppProvider({ children }) {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");
  const [drawer, open] = useState<DrawerState>(null);
  const [path, setPath] = useState(location.pathname);
  const [toasts, setToasts] = useState<{ id: number; text: string; bad: boolean }[]>([]);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const turn = ++latest.current;
    try {
      const next = await api<Overview>("overview");
      if (turn === latest.current) { setData(next); setError(""); }
    } catch (e) {
      if (turn === latest.current && (e as ApiError).status !== 401) setError((e as Error).message);
    }
  }, []);

  const toast = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, text, bad }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), bad ? 7000 : 3500);
  }, []);

  const go = useCallback((to: string) => {
    if (to !== location.pathname) history.pushState(null, "", to);
    setPath(to);
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    reload();
    const pop = () => { setPath(location.pathname); open(null); };
    // Picks up edits made on another device when you come back to the tab.
    const visible = () => document.visibilityState === "visible" && reload();
    addEventListener("popstate", pop);
    document.addEventListener("visibilitychange", visible);
    return () => { removeEventListener("popstate", pop); document.removeEventListener("visibilitychange", visible); };
  }, []);

  return (
    <Ctx.Provider value={{ data, error, reload, toast, drawer, open, path, go }}>
      {children}
      <div role="status" aria-live="polite" className="fixed z-50 inset-x-3 bottom-20 md:bottom-5 md:left-auto md:right-5 flex flex-col items-center md:items-end gap-2 pointer-events-none">
        {toasts.map((t) => (
          <div key={t.id} className="panel px-4 py-2.5 text-sm font-medium flex items-center gap-2.5 max-w-md" style={{ boxShadow: "var(--shadow)" }}>
            <span className="size-2 rounded-full shrink-0" style={{ background: t.bad ? "var(--bad)" : "var(--ok)" }} />{t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export function Link({ to, children, onClick, ...rest }: any) {
  const { go } = useApp();
  return (
    <a href={to} {...rest} onClick={(e) => {
      onClick?.(e);
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      e.preventDefault();
      go(to);
    }}>{children}</a>
  );
}

export function useStored<T extends string>(key: string, initial: T): [T, (v: T) => void] {
  const [v, set] = useState<T>(() => { try { return (localStorage.getItem(key) as T) || initial; } catch { return initial; } });
  return [v, (n: T) => { set(n); try { localStorage.setItem(key, n); } catch { /* private mode */ } }];
}

export const releaseTarget = (r: Release): Target => ({
  volume_id: r.volume_id, series_id: r.series_id, series_title: r.series_title, single: r.single, number: r.number,
  price: r.price_paid ?? r.shop?.price ?? r.rrp, currency: r.price_paid == null && r.shop ? r.shop.currency : r.currency, format: r.format, recorded: r.recorded,
});
export const volumeTarget = (v: Volume, s: Series): Target => ({
  volume_id: v.id, series_id: v.series_id, series_title: s.title, single: s.single, number: v.number, price: v.price_paid ?? v.shop?.price ?? v.rrp,
  currency: v.price_paid == null && v.shop ? v.shop.currency : v.currency, format: v.format, recorded: true,
});

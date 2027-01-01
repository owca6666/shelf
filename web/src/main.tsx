import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { LuHeadphones, LuBookPlus, LuCalendarClock, LuLayoutDashboard, LuLibrary, LuListChecks, LuMoon, LuPlus, LuSearch, LuSettings, LuSun } from "react-icons/lu";
import { api } from "./api";
import { Drawers } from "./forms";
import { Palette } from "./palette";
import { Dashboard } from "./pages/Dashboard";
import { AuthorPage } from "./pages/AuthorPage";
import { FindBooks } from "./pages/FindBooks";
import { NextToGet, nextToGet } from "./pages/NextToGet";
import { Library } from "./pages/Library";
import { SeriesPage } from "./pages/SeriesPage";
import { Settings } from "./pages/Settings";
import { Upcoming } from "./pages/Upcoming";
import { AppProvider, Link, useApp, useStored } from "./state";
import { Empty, Loading } from "./ui";

const NAV: [string, string, any][] = [["/", "Dashboard", LuLayoutDashboard], ["/library", "Library", LuLibrary], ["/find", "Find books", LuBookPlus], ["/upcoming", "Upcoming", LuCalendarClock], ["/settings", "Settings", LuSettings]];

const DESKTOP: typeof NAV = [...NAV.slice(0, 4), ["/next", "Next to get", LuListChecks], ["/audiobooks", "Audiobooks", LuHeadphones], NAV[4]];

function ThemeButton() {
  const [theme, setTheme] = useStored<string>("shelf.theme", "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.querySelector("meta[name=theme-color]")!.setAttribute("content", theme === "dark" ? "#10191e" : "#f6f5ef");
  }, [theme]);
  const next = theme === "dark" ? "light" : "dark";
  return <button className="btn btn-icon" aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`} onClick={() => setTheme(next)}>{theme === "dark" ? <LuSun size={17} /> : <LuMoon size={17} />}</button>;
}

const decode = (s: string) => { try { return decodeURIComponent(s); } catch { return s; } };

function Shell({ session, signOut }) {
  const { data, error, path, open, drawer, reload } = useApp();
  const [searching, setSearching] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).closest?.("input,textarea,select,dialog");
      if (((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") || (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey)) {
        e.preventDefault();
        if (!document.querySelector("dialog[open]")) setSearching(true);
      }
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, []);
  const active = (to: string) => (to === "/" ? path === "/" : path.startsWith(to) || (to === "/library" && (path.startsWith("/series/") || path.startsWith("/author/"))));
  const counts: Record<string, number> = data ? { "/upcoming": data.upcoming.dated.length, "/next": nextToGet(data.upcoming.next).length } : {};
  const page = DESKTOP.find(([to]) => active(to))?.[1];
  useEffect(() => { document.title = page && page !== "Dashboard" ? `${page} · Shelf` : "Shelf"; }, [page]);
  const id = /^\/series\/(\d+)$/.exec(path);
  return (
    <>
      <aside className="rail">
        <Link to="/" className="wordmark"><img src="/icon.svg" alt="" />Shelf</Link>
        <nav aria-label="Main">
          {DESKTOP.map(([to, name, Icon]) => (
            <Link key={to} to={to} className="rail-item" aria-current={active(to) ? "page" : undefined}>
              <Icon size={19} aria-hidden="true" />{name}
              {!!counts[to] && <span>{counts[to]}</span>}
            </Link>
          ))}
        </nav>
      </aside>
      <div className="workspace">
      <header className="mast" style={{ paddingTop: "env(safe-area-inset-top)" }}>
        <div className="mast-inner">
          <Link to="/" className="compact-logo" aria-label="Shelf dashboard"><img src="/icon.svg" alt="" /></Link>
          <button className="search-bar" disabled={!data} onClick={() => setSearching(true)}>
            <LuSearch size={17} /><span>Search library</span><kbd>Ctrl K</kbd>
          </button>
          <ThemeButton />
          <button className="btn btn-primary" disabled={!data} onClick={() => open({ kind: "add", tab: "series" })}><LuPlus size={17} />Add<span className="hidden sm:inline">to shelf</span></button>
        </div>
      </header>
      <main className="page-wrap">
        {error && <div role="alert" className="panel p-3 mb-4 flex items-center justify-between gap-3 text-sm"><span>{error}</span><button className="btn btn-sm" onClick={reload}>Try again</button></div>}
        {!data ? !error && <Loading /> : path === "/" ? <Dashboard /> : path === "/library" ? <Library /> : path === "/audiobooks" ? <Upcoming key="audio" audioOnly /> : path === "/upcoming" ? <Upcoming key="all" /> : path === "/next" ? <NextToGet /> : path === "/find" ? <FindBooks /> : path === "/settings" ? <Settings session={session} signOut={signOut} /> : path.startsWith("/author/") ? <AuthorPage name={decode(path.slice(8))} /> : id ? <SeriesPage id={Number(id[1])} /> : <Empty title="Page not found"><Link to="/" className="btn mt-3">Go to dashboard</Link></Empty>}
      </main>
      </div>
      <nav className="mobile-nav fixed bottom-0 inset-x-0 z-30 border-t border-line bg-surface grid grid-cols-5" aria-label="Main" style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>
        {NAV.map(([to, name, Icon]) => <Link key={to} to={to} aria-current={active(to) || (to === "/upcoming" && (path === "/audiobooks" || path === "/next")) ? "page" : undefined} className="flex flex-col items-center gap-1 py-2.5 text-xs font-medium text-muted aria-[current=page]:text-accent"><Icon size={20} aria-hidden="true" />{name}</Link>)}
      </nav>
      {data && drawer && <Drawers />}
      {data && searching && <Palette onClose={() => setSearching(false)} />}
    </>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState(""), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const submit = async (e) => { e.preventDefault(); setBusy(true); try { await api("login", "POST", { password }); onDone(); } catch (x) { setError((x as Error).message); setBusy(false); } };
  return (
    <main className="min-h-dvh grid place-content-center p-6">
      <form onSubmit={submit} className="panel p-7 w-[min(360px,88vw)]">
        <img src="/icon.svg" alt="" className="size-11 mb-4" /><h1 className="text-xl font-semibold mb-5">Sign in to Shelf</h1>
        <label htmlFor="pw" className="block text-sm font-medium mb-1">Password</label>
        <input id="pw" type="password" autoComplete="current-password" autoFocus required className="field" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p role="alert" className="text-sm text-bad mt-2">{error}</p>}
        <button className="btn btn-primary w-full mt-4" disabled={busy}>Sign in</button>
      </form>
    </main>
  );
}

/** Tells the desktop app this window is open. When the last one closes, the app stops. */
function holdOpen() {
  new EventSource("/api/window");
  // Keeps Edge from putting a minimised window to sleep, which would look like closing it.
  navigator.locks?.request("shelf-window", { mode: "shared" }, () => new Promise(() => {}));
}

/** The desktop window belongs to Edge, which would open links itself. Hand them to the default browser instead. */
function linksOutside(e: MouseEvent) {
  const a = (e.target as Element).closest?.("a");
  if (!a || !/^https?:$/.test(a.protocol) || a.origin === location.origin || e.button > 1) return;
  e.preventDefault();
  api("open", "POST", { url: a.href }).catch(() => window.open(a.href, "_blank", "noopener"));
}

function Root() {
  const [session, setSession] = useState<any>(null), [error, setError] = useState("");
  const check = () => api("session").then((s) => { setSession(s); setError(""); }).catch((e) => setError(e.message));
  useEffect(() => { check(); const out = () => setSession((s) => ({ ...s, auth_required: true, signed_in: false })); addEventListener("shelf:signed-out", out); return () => removeEventListener("shelf:signed-out", out); }, []);
  useEffect(() => { if (!session?.desktop) return;
    holdOpen();
    addEventListener("click", linksOutside, true);
    addEventListener("auxclick", linksOutside, true); // the middle button
  }, [session?.desktop]);
  if (error) return <main className="p-8 max-w-md mx-auto text-center"><p className="mb-4">{error}</p><button className="btn" onClick={check}>Try again</button></main>;
  if (!session) return null;
  if (!session.signed_in) return <Login onDone={check} />;
  return <AppProvider><Shell session={session} signOut={() => api("logout", "POST").finally(check)} /></AppProvider>;
}
createRoot(document.getElementById("root")!).render(<Root />);

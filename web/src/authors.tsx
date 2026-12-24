import { money, Series, shortDate, ShopOffer } from "./api";
import { fold } from "./palette";
import { Link, useData } from "./state";

/** "Kanehito Yamada, Tsukasa Abe" -> two people */
export const splitAuthors = (text: string) => text.split(/\s*(?:[,;&]|\s(?:and|oraz)\s)\s*/).map((a) => a.trim()).filter(Boolean);
/** The same person whether written "Yamada Kanehito" or "Kanehito Yamada". */
export const authorKey = (name: string) => fold(name).split(/[^\p{L}\p{N}]+/u).filter(Boolean).sort().join(" ");
export const authorPath = (name: string) => `/author/${encodeURIComponent(name)}`;

export function AuthorLinks({ text, className = "" }: { text: string; className?: string }) {
  const people = splitAuthors(text);
  if (!people.length) return null;
  return <span className={className}>{people.map((a, i) => <span key={a}>{i > 0 && ", "}<Link to={authorPath(a)} className="hover:text-accent hover:underline" onClick={(e) => e.stopPropagation()}>{a}</Link></span>)}</span>;
}

export interface Author { key: string; name: string; titles: Series[]; owned: number }
export function listAuthors(series: Series[]): Author[] {
  const by = new Map<string, Author>();
  for (const s of series)
    for (const name of new Set(splitAuthors(s.author))) {
      const key = authorKey(name);
      if (!key) continue;
      const a = by.get(key) ?? { key, name, titles: [], owned: 0 };
      if (!a.titles.includes(s)) { a.titles.push(s); a.owned += s.volumes.filter((v) => v.status === "owned").length; }
      by.set(key, a);
    }
  const last = (n: string) => n.split(" ").at(-1)!;
  return [...by.values()].sort((a, b) => last(a.name).localeCompare(last(b.name), "pl") || a.name.localeCompare(b.name, "pl"));
}

/** What a shop asked for it when last checked, linking to that page. */
export function ShopPrice({ shop, rrp }: { shop: ShopOffer; rrp?: number | null }) {
  const { upcoming } = useData();
  return (
    <span className="text-sm">
      <a href={shop.url} target="_blank" rel="noopener noreferrer" className="font-semibold tabular-nums hover:text-accent hover:underline" title={`Checked ${shop.checked ?? "just now"}`} onClick={(e) => e.stopPropagation()}>{money(shop.price, shop.currency)}</a>
      {rrp != null && rrp > shop.price && <s className="text-muted tabular-nums ml-1.5">{money(rrp, shop.currency)}</s>}
      <span className="text-muted"> {shop.stock ? `at ${shop.name}` : `at ${shop.name}, out of stock`}{shop.checked && shop.checked < upcoming.today && ` on ${shortDate(shop.checked)}`}</span>
    </span>
  );
}

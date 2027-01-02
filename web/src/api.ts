export type Media = "light_novel" | "manga" | "other" | "audiobook";
export type SeriesStatus = "ongoing" | "completed" | "hiatus" | "dropped";
export type Ownership = "owned" | "preorder" | "wishlist" | "missing";
export type Format = "physical" | "digital";
export interface StoreLink { key: string; name: string; url: string; kind: "saved" | "product" | "search" }
export interface ShopOffer { price: number; currency: string; name: string; url: string; stock: boolean; checked: string | null }
export interface Volume {
  side_story: boolean; narrator: string; shop: ShopOffer | null;
  id: number; series_id: number; number: string; number_milli: number; title: string; format: Format; status: Ownership;
  isbn13: string | null; isbn10: string | null; asin: string | null; release_date: string | null; purchase_date: string | null;
  price_paid: number | null; rrp: number | null; currency: string; purchased_from: string; store_urls: Record<string, string>;
  notes: string; cover: string | null; cover_fallback?: boolean; links: StoreLink[];
}
export interface Gap { volume_id: number | null; series_id: number; number: string; number_milli: number; links: StoreLink[] }
export interface Series {
  id: number; title: string; media_type: Media; status: SeriesStatus; publisher: string; author: string; demographic: string;
  notes: string; total_volumes: number | null; cover: string | null; edition_group?: string; group_title?: string; cover_fallback?: boolean; is_sample: boolean; single: boolean; auto_update: boolean; hidden: string[]; source: { slug?: string; audible?: string | null; changes?: string[]; provider: string; page: string; name: string; checked: string } | null; volumes: Volume[]; gaps: Gap[];
  money: { currency: string; spent: number; committed: number }[];
  progress: { owned: number; extras: number; target: number; target_known: boolean; percent: number; next_number_milli: number; side_slots?: number[]; split?: Record<string, string> };
}
export interface Bucket { count: number; spent: number; average: number | null }
export interface Month { month: string; light_novel: number; manga: number; audiobook: number; other: number; count: number }
/** Totals for books only, or audiobooks only. */
export type Part = { titles: number } & Pick<Stats, "spent" | "average" | "owned_count" | "unpriced_count" | "preorders" | "other_currencies" | "by_format" | "completion" | "upcoming_count">;
export interface Stats {
  books: Part; audiobooks: Part;
  currency: string; spent: number; average: number | null; owned_count: number; unpriced_count: number; undated_spend: number;
  preorders: { count: number; committed: number; unpriced: number };
  other_currencies: { currency: string; spent: number; committed: number }[];
  by_format: Record<Format, Bucket>; by_media: Record<Media, Bucket>;
  by_series: (Bucket & { id: number; title: string; media_type: Media })[];
  months: Month[]; completion: { owned: number; target: number; percent: number; series_complete: number; series_count: number };
  gap_count: number; upcoming_count: number;
}
export interface Release {
  volume_id: number | null; series_id: number; series_title: string; single: boolean; media_type: Media; cover: string | null; number: string;
  number_milli: number; status: Ownership | null; format: Format; release_date: string | null; days?: number; links: StoreLink[];
  price_paid: number | null; rrp: number | null; currency: string | null; recorded: boolean; unannounced?: boolean; narrator?: string; title?: string; shop?: ShopOffer | null;
}
export interface Store { id?: number; key?: string; name: string; enabled: boolean; search_template: string; product_template: string }
export interface Settings { region: string; currency: string; amazon_domain: string; auto_lookup: boolean; prices_from: string }
export interface Overview {
  series: Series[]; settings: Settings; stores: Store[]; stats: Stats;
  upcoming: { today: string; horizon: Record<string, string>; arrived: Release[]; recent: Release[]; dated: Release[]; next: Release[]; hidden: Release[]; finished: Release[] };
}

export class ApiError extends Error {
  constructor(message: string, public status: number, public fields: Record<string, string> = {}, public errors: string[] = []) { super(message); }
}

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const raw = body instanceof Blob;
  let res: Response;
  try {
    res = await fetch(`/api/${path}`, {
      method,
      headers: { "X-Shelf": "1", ...(body !== undefined && !raw ? { "Content-Type": "application/json" } : {}) },
      body: body === undefined ? undefined : raw ? (body as Blob) : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach Shelf. Check your connection and try again.", 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && path !== "login") window.dispatchEvent(new Event("shelf:signed-out"));
    throw new ApiError(data.error || `The server answered with an error (${res.status})`, res.status, data.fields, data.errors);
  }
  return data;
}

// --- money: integers in minor units; text is parsed digit by digit, never as a float ---
export const decimals = (currency: string) => (["JPY", "KRW", "VND", "CLP", "ISK"].includes(currency) ? 0 : 2);
export function money(minor: number | null | undefined, currency: string): string {
  if (minor == null) return "–";
  const d = decimals(currency);
  try {
    return new Intl.NumberFormat(currency === "PLN" ? "pl-PL" : "en-GB", { style: "currency", currency, minimumFractionDigits: d, maximumFractionDigits: d }).format(minor / 10 ** d);
  } catch {
    return `${currency} ${moneyText(minor, currency)}`;
  }
}
export function moneyText(minor: number | null, currency: string): string {
  if (minor == null) return "";
  const d = decimals(currency), s = String(minor).padStart(d + 1, "0");
  return d ? `${s.slice(0, -d)}.${s.slice(-d)}` : s;
}
export function parseMoney(text: string, currency: string): number | null {
  let t = text.replace(/[\s£$€¥]|zł|zl|pln/gi, "");
  // A comma before one or two final digits is a decimal comma: 34,99
  if (/,\d{1,2}$/.test(t)) { const i = t.lastIndexOf(","); t = `${t.slice(0, i).replace(/[.,]/g, "")}.${t.slice(i + 1)}`; }
  t = t.replace(/,/g, "");
  if (!t) return null;
  const d = decimals(currency), m = /^(\d{0,7})(?:\.(\d*))?$/.exec(t);
  if (!m || (!m[1] && !m[2]) || (m[2] ?? "").length > d) throw new Error(d ? "Enter a price such as 34.99" : "Enter a whole number");
  return Number((m[1] || "0") + (m[2] ?? "").padEnd(d, "0"));
}

export const MEDIA: Record<Media, string> = { light_novel: "Light novel", manga: "Manga", other: "Book", audiobook: "Audiobook" };
/** "Frieren, volume 7", or just the title for a book on its own. */
export const bookName = (title: string, number: string, single: boolean) => (single && number === "1" ? title : `${title}, volume ${number}`);
export function shortDate(iso: string | null | undefined): string {
  return iso ? new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
}
export function monthName(ym: string, style: "short" | "long" = "long"): string {
  return new Date(`${ym}-15T12:00:00`).toLocaleDateString("en-GB", { month: style, year: "numeric" });
}
export function countdown(days: number): string {
  if (days < 0) return days === -1 ? "Yesterday" : days > -14 ? `${-days} days ago` : `${Math.round(-days / 7)} weeks ago`;
  return days === 0 ? "Today" : days === 1 ? "Tomorrow" : days < 14 ? `In ${days} days` : days < 60 ? `In ${Math.round(days / 7)} weeks` : `In ${Math.round(days / 30)} months`;
}
export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;

/** [1000,2000,3000,4500,8000] -> "1–3, 4.5, 8" */
export function ranges(millis: number[]): string {
  const s = [...new Set(millis)].sort((a, b) => a - b), out: string[] = [];
  const whole = s.filter((n) => n % 1000 === 0).map((n) => n / 1000), extra = s.filter((n) => n % 1000);
  for (let i = 0; i < whole.length; i++) {
    let j = i;
    while (whole[j + 1] === whole[j] + 1) j++;
    out.push(j > i ? `${whole[i]}–${whole[j]}` : `${whole[i]}`);
    i = j;
  }
  return [...out, ...extra.map((n) => String(n / 1000))].join(", ");
}

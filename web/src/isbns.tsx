import { useRef } from "react";
import { LuX } from "react-icons/lu";

/** "1-6, 8, 14.5" -> ["1", ..., "14.5"], or [] while it is still being typed. Follows the server's rules. */
export function volumesIn(text: string): string[] {
  const out = new Set<number>();
  for (const part of text.trim().replace(/\s*[-–—]\s*/g, "-").split(/[,;\s]+/).filter(Boolean)) {
    const m = /^(\d{1,4})-(\d{1,4})$/.exec(part);
    if (m) {
      const [lo, hi] = [Number(m[1]), Number(m[2])];
      if (hi < lo || hi - lo >= 500) return [];
      for (let n = lo; n <= hi; n++) out.add(n * 1000);
    } else if (/^\d{1,4}(\.\d{1,3})?$/.test(part)) out.add(Math.round(Number(part) * 1000));
    else return [];
  }
  return [...out].sort((a, b) => a - b).map((n) => String(n / 1000));
}

export function validIsbn(text: string): boolean {
  const s = text.replace(/[\s–-]/g, "").toUpperCase();
  if (/^97[89]\d{10}$/.test(s)) return [...s].reduce((a, c, i) => a + Number(c) * (i % 2 ? 3 : 1), 0) % 10 === 0;
  return /^\d{9}[\dX]$/.test(s) && [...s].reduce((a, c, i) => a + (c === "X" ? 10 : Number(c)) * (10 - i), 0) % 11 === 0;
}

/** Every ISBN in a pasted list, in order. */
const isbnsIn = (text: string): string[] =>
  (text.match(/(?:97[89][\s–-]?)?(?:\d[\s–-]?){9}[\dXx](?!\d)/g) ?? []).map((x) => x.replace(/[\s–-]/g, "")).filter(validIsbn);

export function IsbnList({ numbers, value, onChange }: { numbers: string[]; value: Record<string, string>; onChange: (v: Record<string, string>) => void }) {
  const box = useRef<HTMLOListElement>();
  const inputs = () => [...box.current.querySelectorAll<HTMLInputElement>("input")];
  const paste = (i: number) => (e) => {
    // Line by line first, so a list copied from a spreadsheet keeps its order; otherwise pick them out of the text.
    const text: string = e.clipboardData.getData("text"), lines = text.split(/[\r\n\t,;]+/).map((x) => x.trim()).filter(Boolean);
    const found = lines.every(validIsbn) ? lines : isbnsIn(text.replace(/[\r\n]+/g, " | "));
    if (found.length < 2) return;
    e.preventDefault();
    const next = { ...value };
    numbers.slice(i).forEach((n, k) => { if (found[k]) next[n] = found[k]; });
    onChange(next);
    inputs()[Math.min(i + found.length, numbers.length - 1)]?.focus();
  };
  const filled = numbers.filter((n) => value[n]?.trim()).length;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3"><p className="text-sm font-medium">ISBNs (optional)</p>{filled > 0 && <p className="text-xs text-muted">{filled} of {numbers.length} filled in</p>}</div>
      <p className="text-xs text-muted mb-2">Paste a whole list into the first box and it fills down in order. A barcode scanner works too.</p>
      <ol ref={box} className="border border-line rounded-lg divide-y divide-line max-h-80 overflow-y-auto">
        {numbers.map((n, i) => {
          const v = value[n] ?? "", bad = v.replace(/[\s–-]/g, "").length >= 10 && !validIsbn(v);
          return (
            <li key={n} className="flex items-center gap-2 p-2">
              <span className="w-16 shrink-0 text-sm font-medium tabular-nums">Vol. {n}</span>
              <div className="min-w-0 flex-1">
                <input className="field" autoComplete="off" aria-label={`ISBN for volume ${n}`} aria-invalid={bad || undefined} value={v} onChange={(e) => onChange({ ...value, [n]: e.target.value })} onPaste={paste(i)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); inputs()[i + 1]?.focus(); } }} />
                {bad && <p className="text-xs text-bad mt-1">Not a valid ISBN. Check for a mistyped digit.</p>}
              </div>
              {v && <button type="button" className="btn btn-sm btn-icon border-transparent" aria-label={`Clear ISBN for volume ${n}`} onClick={() => onChange({ ...value, [n]: "" })}><LuX size={15} /></button>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

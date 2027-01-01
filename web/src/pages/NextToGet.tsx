import { Media, Release } from "../api";
import { useData, useStored } from "../state";
import { Empty, PageHead, Seg } from "../ui";
import { Group, Hidden, undated } from "./Upcoming";

/** What the page lists. The menu counts the same rows. */
export const nextToGet = (rows: Release[]) => rows.filter((r) => !undated(r));

const TYPES: [string, string, Media[]][] = [["all", "All types", []], ["books", "Books", ["light_novel", "manga", "other"]], ["audio", "Audiobooks", ["audiobook"]]];

export function NextToGet() {
  const { upcoming: u } = useData();
  const [type, setType] = useStored<string>("shelf.next", "all");
  const media = TYPES.find(([k]) => k === type)?.[2] ?? [];
  const fits = (r: Release) => !media.length || media.includes(r.media_type);
  const rows = nextToGet(u.next).filter(fits);
  return (
    <>
      <PageHead title="Next to get" sub="The volume after your newest one in each series, if it has no future release date." />
      <div className="mb-5"><Seg label="Type" value={type} onChange={setType} options={TYPES.map(([k, name]) => [k, name])} /></div>
      <Group title="Next volumes" rows={rows} />
      {!rows.length && <Empty title="Nothing to get">{type === "all" ? "You're up to date. Volumes with a future date are in Upcoming." : "Nothing of this type. Try All types."}</Empty>}
      <Hidden rows={u.hidden.filter((r) => fits(r) && r.status !== "owned" && (!r.release_date || r.release_date < u.today))} />
    </>
  );
}

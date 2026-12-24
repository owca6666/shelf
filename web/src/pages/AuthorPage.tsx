import { LuChevronLeft, LuSearch } from "react-icons/lu";
import { plural } from "../api";
import { authorKey, listAuthors } from "../authors";
import { Link, useApp, useData } from "../state";
import { Empty, PageHead } from "../ui";
import { searchAuthor } from "./FindBooks";
import { TitleCard } from "./Library";

export function AuthorPage({ name }: { name: string }) {
  const { go } = useApp(), { series } = useData();
  const author = listAuthors(series).find((a) => a.key === authorKey(name));
  const order = [...(author?.titles ?? [])].sort((a, b) => Number(a.single) - Number(b.single));  // series first, then single books
  const sets = order.filter((s) => !s.single).length, books = order.length - sets;
  return (
    <>
      <Link to="/library" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink mb-4"><LuChevronLeft size={16} />Library</Link>
      <PageHead title={author?.name ?? name} sub={author && [sets && plural(sets, "series", "series"), books && plural(books, "book"), `${author.owned} owned`].filter(Boolean).join(" · ")}>
        <button className="btn" onClick={() => { searchAuthor(author?.name ?? name); go("/find"); }}><LuSearch size={15} />Find more by this author</button>
      </PageHead>
      {order.length ? <ul className="grid gap-x-4 gap-y-7 grid-cols-2 sm:grid-cols-[repeat(auto-fill,minmax(170px,1fr))]">{order.map((s) => <li key={s.id}><TitleCard s={s} /></li>)}</ul>
        : <Empty title="Nothing by this author yet">Use the button above to look for their books.</Empty>}
    </>
  );
}

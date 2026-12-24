import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { LIBRARY } from "../knowledge/library";
import { GROUPS, type Topic } from "../knowledge/topics";
import { titleCase } from "../titles";

const docTitle = new Map(LIBRARY.map((d) => [d.id, d.title]));
const slug = (title: string) => `group-${title.toLowerCase().replace(/[^a-z]+/g, "-")}`;
const textOf = (t: Topic) => [t.title, t.summary, t.formula, t.here, ...t.points, ...(t.read ?? []), ...(t.pitfalls ?? [])].join(" ").toLowerCase();

const List = ({ title, items }: { title: string; items?: string[] }) =>
  items?.length ? <><h4>{titleCase(title)}</h4><ul>{items.map((item) => <li key={item}>{item}</li>)}</ul></> : null;

export default function Knowledge() {
  const { hash, key } = useLocation();
  const [query, setQuery] = useState("");
  const target = decodeURIComponent(hash.slice(1));

  useEffect(() => { document.title = "Knowledge | Analystick"; }, []);
  useEffect(() => {
    if (!target) return;
    setQuery("");
    // after the filter is cleared and the page is laid out
    const timer = setTimeout(() => document.getElementById(target)?.scrollIntoView());
    return () => clearTimeout(timer);
  }, [target, key]);

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const match = (text: string) => words.every((w) => text.includes(w));
  const groups = useMemo(
    () => GROUPS.map((g) => ({ ...g, topics: g.topics.filter((t) => match(textOf(t))) })).filter((g) => g.topics.length),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [query],
  );
  const docs = LIBRARY.filter((d) => match([d.title, d.author, d.kind, ...d.points].join(" ").toLowerCase()));

  return (
    <div className="page">
      <h1 className="main-title">Knowledge</h1>
      <p className="lead">Short lessons from the books, papers and courses behind this site. The analysis pages link here.</p>
      <div className="knowledge">
        <aside className={`toc ${query ? "searching" : ""}`}>
          <input type="search" value={query} placeholder="Search the lessons" aria-label="Search the lessons" onChange={(event) => setQuery(event.target.value)} />
          <nav aria-label="Lessons">
            {groups.map((g) => (
              <div key={g.title}><h2>{titleCase(g.title)}</h2>{g.topics.map((t) => <Link key={t.id} to={`#${t.id}`}>{titleCase(t.title)}</Link>)}</div>
            ))}
            {docs.length > 0 && <div><h2>Library</h2><Link to="#library">All {LIBRARY.length} Documents</Link></div>}
          </nav>
        </aside>
        <div>
          {!groups.length && !docs.length && <p>No lesson matches “{query}”.</p>}
          {groups.map((g) => (
            <section key={g.title} aria-labelledby={slug(g.title)}>
              <h2 className="group-title" id={slug(g.title)}>{titleCase(g.title)}</h2>
              {g.topics.map((t) => (
                <article key={t.id} id={t.id} className={`card topic ${t.id === target ? "target" : ""}`}>
                  <h3>{titleCase(t.title)}</h3>
                  <p className="summary">{t.summary}</p>
                  {t.formula && <div className="formula">{t.formula}</div>}
                  <ul>{t.points.map((p) => <li key={p}>{p}</li>)}</ul>
                  <List title="How to read it" items={t.read} />
                  <List title="Common mistakes" items={t.pitfalls} />
                  {t.here && <><h4>On This Site</h4><p>{t.here}</p></>}
                  {t.sources.length > 0 && <p className="sources">From: {t.sources.map((s, i) => <span key={s}>{i > 0 && ", "}<Link to={`#doc-${s}`}>{docTitle.get(s) ?? s}</Link></span>)}</p>}
                </article>
              ))}
            </section>
          ))}
          {docs.length > 0 && (
            <section aria-labelledby="library">
              <h2 className="group-title" id="library">Library</h2>
              <div className="grid two">
                {docs.map((d) => (
                  <article key={d.id} id={`doc-${d.id}`} className={`card topic ${`doc-${d.id}` === target ? "target" : ""}`}>
                    <h3>{titleCase(d.title)}</h3>
                    <p className="muted">{d.kind} · {d.author}</p>
                    <ul>{d.points.map((p) => <li key={p}>{p}</li>)}</ul>
                  </article>
                ))}
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

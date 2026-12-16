"use client";

// One file of the case, typeset on paper word for word, with the words used as evidence marked in marigold.
import type { SampleFile } from "@/lib/sample";
import { day } from "@/lib/api";
import { fileName, USES } from "./data";

/** Splits a line around the quotes found in it. A quote that is the line's own "Label: value" keeps the label quiet. */
function marked(line: string, quotes: string[], focus?: string): React.ReactNode[] {
  const hits = quotes.map((q) => ({ q, at: line.indexOf(q) })).filter((h) => h.at >= 0).sort((a, b) => a.at - b.at);
  const out: React.ReactNode[] = [];
  let i = 0;
  for (const h of hits) {
    if (h.at < i) continue;
    if (h.at > i) out.push(keyed(line.slice(i, h.at), i === 0, out.length));
    out.push(<mark key={out.length} className="quote-mark" data-focus={h.q === focus || undefined}>{keyed(h.q, h.at === 0, 0)}</mark>);
    i = h.at + h.q.length;
  }
  if (i < line.length) out.push(keyed(line.slice(i), i === 0, out.length));
  return out;
}

function keyed(text: string, atStart: boolean, key: number) {
  const m = atStart ? /^([^:]{2,48}:)(\s.*)$/.exec(text) : null;
  return m ? <span key={key}><span className="sa-k">{m[1]}</span>{m[2]}</span> : <span key={key}>{text}</span>;
}

export function Paper({ file, focus }: { file: SampleFile; focus?: string }) {
  const quotes = (USES[file.id] ?? []).map((u) => u.quote);
  const mail = file.kind === "email";
  return (
    <article className={`sa-paper ${mail ? "mail" : "doc"}`} aria-label={`${fileName(file.id)}, typeset`}>
      {mail ? (
        <header className="sa-mail-h">
          <h3>{file.title}</h3>
          <dl>
            <div><dt>From</dt><dd>{file.from}</dd></div>
            <div><dt>To</dt><dd>{file.to}</dd></div>
            <div><dt>Date</dt><dd>{day(file.date)}</dd></div>
          </dl>
        </header>
      ) : <h3 className="sa-doc-h">{file.title}</h3>}
      <div className="sa-lines">
        {file.lines.map((l, i) => <p key={i}>{marked(l, quotes, focus)}</p>)}
      </div>
    </article>
  );
}

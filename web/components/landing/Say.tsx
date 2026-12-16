// A line of the story. Its words are wrapped one by one so that a scene can raise them out of the line.
import { Fragment } from "react";

export function Words({ children }: { children: string }) {
  return children.split(" ").map((w, i) => <Fragment key={i}>{i > 0 && " "}<span className="w"><span>{w}</span></span></Fragment>);
}

export function Say({ n, title, children, source, big, as: H = "h2" }: {
  n?: number | string; title: string; children?: React.ReactNode; source?: React.ReactNode; big?: boolean; as?: "h2" | "h3";
}) {
  return (
    <div className={`lp-say ${big ? "big" : ""}`} data-say={n}>
      <H className="lp-h"><Words>{title}</Words></H>
      {children && <div className="lp-p">{children}</div>}
      {source && <p className="lp-src">{source}</p>}
    </div>
  );
}

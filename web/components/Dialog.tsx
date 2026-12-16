"use client";

// Panels and dialogs on the browser's own <dialog>: focus is kept inside, Escape closes, focus returns to the opener,
// and the page behind is inert.
import { X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from "react";

const Layer = createContext<HTMLElement | null>(null);
/** Tooltips and menus opened inside a dialog must be drawn inside it, or they end up behind it. */
export const useLayer = () => useContext(Layer) ?? undefined;

export function Dialog({ open, onClose, title, sub, kind = "side", width, footer, actions, flush, children, className = "" }: {
  open: boolean; onClose: () => void; title: React.ReactNode; sub?: React.ReactNode; kind?: "side" | "mid" | "viewer"; width?: number;
  footer?: React.ReactNode; actions?: React.ReactNode; flush?: boolean; children: React.ReactNode; className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [el, setEl] = useState<HTMLElement | null>(null);
  const [alive, setAlive] = useState(open);
  const kept = useRef({ title, sub, footer, actions, children });
  if (open) kept.current = { title, sub, footer, actions, children };
  const id = useId();
  const attach = useCallback((n: HTMLDialogElement | null) => { ref.current = n; setEl(n); }, []);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open) {
      setAlive(true);
      if (!d.open) d.showModal();
    } else {
      if (d.open) d.close();
      const t = setTimeout(() => setAlive(false), 480);      // what was inside stays until the panel has left
      return () => clearTimeout(t);
    }
  }, [open]);
  useEffect(() => () => ref.current?.close(), []);

  const k = kept.current;
  return (
    <dialog
      ref={attach}
      className={`dlg ${kind === "side" ? "side" : "mid"} ${kind === "viewer" ? "viewer" : ""} ${className}`}
      style={width ? ({ "--w": `${width}px` } as React.CSSProperties) : undefined}
      aria-labelledby={id}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      {(open || alive) && (
        <Layer.Provider value={el}>
          <header className="dlg-h">
            <div className="grow"><h2 id={id}>{k.title}</h2>{k.sub && <p>{k.sub}</p>}</div>
            <div className="row" style={{ flexWrap: "nowrap", gap: 6 }}>
              {k.actions}
              <button type="button" className="btn icon sm quiet" onClick={onClose} aria-label="Close"><X size={18} aria-hidden="true" /></button>
            </div>
          </header>
          <div className={`dlg-b ${flush ? "flush" : ""}`}>{k.children}</div>
          {k.footer && <footer className="dlg-f">{k.footer}</footer>}
        </Layer.Provider>
      )}
    </dialog>
  );
}

/** "Are you sure?" in the product's own words: what will happen, then the action by name. */
export function Confirm({ open, onClose, title, children, action, onConfirm, danger }: {
  open: boolean; onClose: () => void; title: string; children: React.ReactNode; action: string; onConfirm: () => void; danger?: boolean;
}) {
  return (
    <Dialog open={open} onClose={onClose} kind="mid" width={460} title={title}
      footer={<><button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="button" className={`btn ${danger ? "danger" : "primary"}`} onClick={() => { onClose(); onConfirm(); }}>{action}</button></>}>
      <div className="muted">{children}</div>
    </Dialog>
  );
}

import { useEffect, useState } from "react";
import { Copy } from "lucide-react";
import { act, type Source } from "../api";
import type { CellChange } from "../types";
import { show } from "./OpRow";

/** What each pending agent edit would change. Reviews happen in the CLI; this page never writes. */
export function Quarantine({ source, replica, writable, onChange }: { source: Source; replica: string; writable: boolean; onChange: () => void }) {
  const [changes, setChanges] = useState<CellChange[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const review = async (op_id: string, verdict: "approve" | "reject") => {
    const result = await act("review", { replica, op_id, verdict, reviewer: "you" });
    setMessage(result.ok ? (verdict === "approve" ? "Approved: a new committed entry" : "Rejected") : result.message);
    onChange();
  };

  useEffect(() => {
    let live = true;
    source.shadow(replica).then((c) => live && setChanges(c));
    return () => {
      live = false;
    };
  }, [source, replica]);

  if (changes === null) return null;
  if (changes.length === 0) return <p className="empty">No agent edits are waiting on {replica}.</p>;
  return (
    <>
      <ol className="changes">
        {changes.map((c) => (
          <li key={c.op_id}>
            <span className="op-actor">{c.actor}</span>
            <span className="mono">
              {c.table}/{c.row_id}
              {c.deletes_row ? " deleted" : `.${c.column}`}
            </span>
            {!c.deletes_row && (
              <span className="mono diff">
                <del>{c.before === null ? "(empty)" : show(c.before)}</del> → <ins>{show(c.after)}</ins>
              </span>
            )}
            {writable ? (
              <span className="actions">
                <button type="button" className="primary" onClick={() => review(c.op_id, "approve")}>Approve</button>
                <button type="button" onClick={() => review(c.op_id, "reject")}>Reject</button>
              </span>
            ) : (
              <span className="command">
                <code className="hint">twinlog approve -r {replica}.db {c.op_id} --reviewer you</code>
                <button type="button" className="copy" aria-label="Copy command" onClick={() => void navigator.clipboard?.writeText(`twinlog approve -r ${replica}.db ${c.op_id} --reviewer you`)}>
                  <Copy aria-hidden="true" /> Copy
                </button>
              </span>
            )}
          </li>
        ))}
      </ol>
      {message && <p className="message" role="status">{message}</p>}
    </>
  );
}

import { clockText, hlcText } from "../api";
import type { Op, ReplicaLog } from "../types";
import { show } from "./OpRow";

interface Props {
  replicas: ReplicaLog[];
  roots: Record<string, string> | null;
  selected: number;
  onSelect: (index: number) => void;
}

const what = (op: Op) =>
  op.kind === "delete" ? `delete ${op.table}/${op.row_id}` : `${op.table}/${op.row_id}.${op.column} = ${show(op.value)}`;

/**
 * The split, as a matrix: every committed entry any replica holds, in timestamp order, against every replica.
 * A gap is an entry that replica has not received; a highlighted row is one the replicas disagree on.
 */
export function Divergence({ replicas, roots, selected, onSelect }: Props) {
  const byId = new Map<string, Op>();
  replicas.forEach((r) => r.committed.forEach((op) => byId.set(op.op_id, op)));
  const rows = [...byId.values()].sort(
    (a, b) => a.hlc[0] - b.hlc[0] || a.hlc[1] - b.hlc[1] || a.hlc[2] - b.hlc[2] || a.op_id.localeCompare(b.op_id),
  );
  const holds = replicas.map((r) => new Set(r.committed.map((op) => op.op_id)));
  const missing = replicas.map((_, i) => rows.length - holds[i]!.size);
  const reference = roots?.[replicas[0]?.name ?? ""];
  const converged = missing.every((m) => m === 0) && replicas.every((r) => roots?.[r.name] === reference);

  const summary = converged
    ? `All ${replicas.length} replicas hold the same ${rows.length} entries.`
    : replicas
        .map((r, i) => (missing[i] ? `${r.name} is missing ${missing[i]}` : null))
        .filter(Boolean)
        .join(" · ") || "The replicas hold the same entries; their roots differ.";

  return (
    <section aria-labelledby="split-h" className="split">
      <h2 id="split-h">Where the replicas disagree</h2>
      <p className="summary" data-converged={converged || undefined}>{summary}</p>
      <div className="matrix-wrap" tabIndex={0} aria-label="Entries against replicas">
        <table className="matrix">
          <thead>
            <tr>
              <th scope="col" className="when">When (UTC) <span className="th-note">@ replica id</span></th>
              <th scope="col">Entry</th>
              {replicas.map((r, i) => {
                const pending = r.quarantined.length - r.reviews.length;
                return (
                  <th scope="col" key={r.name} className="replica-col">
                    <button type="button" aria-pressed={i === selected} onClick={() => onSelect(i)}>
                      <span className="replica-name">{r.name}</span>
                      <span className="replica-meta">
                        {r.committed.length} entries{pending > 0 ? ` · ${pending} to review` : ""}
                      </span>
                      <span className="replica-meta mono" title={roots?.[r.name]}>
                        root {roots?.[r.name]?.slice(0, 8) ?? "…"}
                      </span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((op) => {
              const diverged = holds.some((h) => !h.has(op.op_id));
              return (
                <tr key={op.op_id} data-diverged={diverged || undefined}>
                  <td className="when mono" title={hlcText(op.hlc)}>{clockText(op.hlc)}</td>
                  <td className="entry">
                    <span className="actor" data-agent={op.actor.startsWith("agent:") || undefined}>{op.actor}</span>
                    <span className="mono">{what(op)}</span>
                    {op.derived_from && <span className="derived">approved from {op.derived_from}</span>}
                  </td>
                  {replicas.map((r, i) => {
                    const has = holds[i]!.has(op.op_id);
                    return (
                      <td key={r.name} className="cell" data-selected={i === selected || undefined}>
                        <span className={has ? "have" : "gap"} aria-hidden="true" />
                        <span className="sr">{has ? `${r.name} has it` : `${r.name} is missing it`}</span>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="hint-line">
        <span className="pair-key"><span className="have" aria-hidden="true" /> has the entry</span>
        <span className="pair-key"><span className="gap" aria-hidden="true" /> has not received it</span>
        <span>Select a replica to travel through its history and review its agent edits.</span>
      </p>
    </section>
  );
}

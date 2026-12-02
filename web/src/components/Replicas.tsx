import type { ReplicaLog } from "../types";
import { OpRow } from "./OpRow";

interface Props {
  replicas: ReplicaLog[];
  roots: Record<string, string> | null;
}

/** Every replica side by side: its Merkle root and its committed log in timestamp order. */
export function Replicas({ replicas, roots }: Props) {
  const reference = roots?.[replicas[0]?.name ?? ""];
  return (
    <section className="replicas" aria-labelledby="replicas-h">
      <h2 id="replicas-h">Replicas</h2>
      <div className="replica-grid">
        {replicas.map((r) => {
          const root = roots?.[r.name];
          const same = root !== undefined && root === reference;
          return (
            <article key={r.name} className="replica" aria-label={`Replica ${r.name}`}>
              <header>
                <h3>{r.name}</h3>
                <span className="meta mono">node {r.node.toString(16)}</span>
              </header>
              <p className="root mono" title={root}>
                root {root ? root.slice(0, 12) : "…"}
                <span className="root-verdict" data-same={same || undefined}>
                  {r === replicas[0] ? "reference" : same ? "same as " + replicas[0]!.name : "differs"}
                </span>
              </p>
              <p className="meta">
                {r.committed.length} committed · {r.quarantined.length - r.reviews.length} awaiting review
              </p>
              {r.committed.length === 0 ? (
                <p className="empty">Nothing committed yet.</p>
              ) : (
                <ol className="log">
                  {r.committed.map((op) => (
                    <OpRow key={op.op_id} op={op} />
                  ))}
                </ol>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

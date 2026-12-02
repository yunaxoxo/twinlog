import { clockText, hlcText } from "../api";
import type { Op, Scalar } from "../types";

export const show = (v: Scalar) => (v === null ? "∅" : JSON.stringify(v));

/** One log entry: when, who, what. */
export function OpRow({ op, current = false }: { op: Op; current?: boolean }) {
  const agent = op.actor.startsWith("agent:");
  return (
    <li className="op" data-current={current || undefined} data-agent={agent || undefined}>
      <span className="op-hlc mono" title={hlcText(op.hlc)}>{clockText(op.hlc)}</span>
      <span className="op-actor">{op.actor}</span>
      <span className="op-what mono">
        {op.kind === "delete" ? (
          <>delete {op.table}/{op.row_id}</>
        ) : (
          <>
            {op.table}/{op.row_id}.{op.column} = {show(op.value)}
          </>
        )}
      </span>
      {op.derived_from && <span className="op-note">approved from {op.derived_from}</span>}
    </li>
  );
}

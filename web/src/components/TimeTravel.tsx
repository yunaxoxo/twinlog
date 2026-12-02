import { useEffect, useState } from "react";
import { clockText, hlcText, type Source } from "../api";
import type { ReplicaLog, Rows } from "../types";
import { OpRow, show } from "./OpRow";

/** Scrub one replica's committed log and see the rows as they were after each entry. */
export function TimeTravel({ source, replica }: { source: Source; replica: ReplicaLog }) {
  const ops = replica.committed;
  const [index, setIndex] = useState(ops.length - 1);
  const [rows, setRows] = useState<Rows | null>(null);
  const op = ops[index];

  useEffect(() => setIndex(ops.length - 1), [ops]);
  useEffect(() => {
    let live = true;
    if (!op) return setRows({});
    source.state(replica.name, op.hlc).then((r) => live && setRows(r));
    return () => {
      live = false;
    };
  }, [source, replica.name, op]);

  if (ops.length === 0) return <p className="empty">{replica.name} has no history to travel through.</p>;

  const tables = Object.entries(rows ?? {});
  return (
    <div className="travel">
      <label className="scrub">
        <span>
          After entry {index + 1} of {ops.length}
          {op && <span className="mono" title={hlcText(op.hlc)}> · {clockText(op.hlc)}</span>}
        </span>
        <input
          type="range"
          min={0}
          max={ops.length - 1}
          value={index}
          onChange={(e) => setIndex(Number(e.target.value))}
          aria-valuetext={`Entry ${index + 1} of ${ops.length}`}
        />
      </label>
      {op && (
        <ol className="log">
          <OpRow op={op} current />
        </ol>
      )}
      {tables.length === 0 ? (
        <p className="empty">No rows at this moment.</p>
      ) : (
        tables.map(([table, byRow]) => {
          const columns = [...new Set(Object.values(byRow).flatMap((r) => Object.keys(r)))].sort();
          return (
            <table key={table}>
              <caption>{table}</caption>
              <thead>
                <tr>
                  <th scope="col">row</th>
                  {columns.map((c) => (
                    <th key={c} scope="col">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Object.entries(byRow).map(([rowId, cells]) => (
                  <tr key={rowId}>
                    <th scope="row" className="mono">
                      {rowId}
                    </th>
                    {columns.map((c) => (
                      <td key={c} className="mono">
                        {c in cells ? show(cells[c] ?? null) : ""}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          );
        })
      )}
    </div>
  );
}

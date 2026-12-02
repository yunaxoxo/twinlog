import { useState } from "react";
import { act } from "../api";
import type { Lab, SampleReason } from "../types";

/** `"twinlog/sync.py: tree"` → `"tree() in twinlog/sync.py"`; Rust paths stay as written. */
const stubWords = (stub: string) => {
  const [file, fn] = stub.split(": ");
  return fn ? `${fn}() in ${file}` : stub;
};

/** A link between two replicas, drawn: two strokes that meet, or stop short when the link is cut. */
function LinkIcon({ connected }: { connected: boolean }) {
  return (
    <svg className="link-icon" viewBox="0 0 22 12" aria-hidden="true">
      {connected ? <path d="M2 4h18M20 4l-3-3M20 8H2M2 8l3 3" /> : <path d="M2 6h6M14 6h6M10 2l2 8" />}
    </svg>
  );
}

/** The split-brain controls: every pair of replicas, connected or cut, and a sync button per pair. */
export function Network({ lab, sample, onChange }: { lab: Lab; sample: SampleReason | null; onChange: () => void }) {
  const [message, setMessage] = useState<string | null>(null);
  const live = lab.source === "live" && lab.writable === true;
  const links = lab.links ?? [];

  const run = async (path: string, body: Record<string, unknown>, done: string) => {
    const result = await act(path, body);
    setMessage(result.ok ? done : result.message);
    onChange();
  };

  return (
    <section aria-labelledby="net-h" className="network">
      <h2 id="net-h">Network</h2>
      {!live && (
        <p className="empty">
          {sample?.kind === "stub" ? (
            <>Sample links · these controls unlock once <code>{stubWords(sample.stub)}</code> exists</>
          ) : (
            <>Start <code>twinlog ui --lab</code> and open the URL it prints to cut links, sync and review here</>
          )}
        </p>
      )}
      {!live && (
        <ul className="link-states">
          {links.map((l) => (
            <li key={`${l.a}|${l.b}`} data-cut={!l.connected || undefined}>
              {l.a} <LinkIcon connected={l.connected} /> {l.b}
              <span className="link-state">{l.connected ? "connected" : "cut"}</span>
            </li>
          ))}
        </ul>
      )}
      {live && (
      <ul className="links">
        {links.map((l) => (
          <li key={`${l.a}|${l.b}`} data-cut={!l.connected || undefined}>
            <span className="link-pair">
              {l.a} <LinkIcon connected={l.connected} /> {l.b}
            </span>
            <span className="link-state">{l.connected ? "connected" : "cut"}</span>
            <button type="button" disabled={!live} onClick={() => run("link", { a: l.a, b: l.b, connected: !l.connected }, l.connected ? `Cut ${l.a} from ${l.b}` : `Reconnected ${l.a} and ${l.b}`)}>
              {l.connected ? "Cut" : "Reconnect"}
            </button>
            <button type="button" disabled={!live || !l.connected} onClick={() => run("sync", { a: l.a, b: l.b }, `Synced ${l.a} and ${l.b}`)}>
              Sync
            </button>
          </li>
        ))}
      </ul>
      )}
      {live && <WriteForm lab={lab} live={live} run={run} />}
      {message && <p className="message" role="status">{message}</p>}
    </section>
  );
}

function WriteForm({ lab, live, run }: { lab: Lab; live: boolean; run: (p: string, b: Record<string, unknown>, done: string) => Promise<void> }) {
  const [replica, setReplica] = useState(lab.replicas[0]?.name ?? "");
  const [cell, setCell] = useState("tasks/t1.title");
  const [value, setValue] = useState("");
  const [asAgent, setAsAgent] = useState(false);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const match = /^([^/]+)\/([^.]+)\.(.+)$/.exec(cell.trim());
    if (!match) return;
    const [, table, row_id, column] = match;
    void run("write", { replica, table, row_id, column, value, actor: asAgent ? "agent:lab" : replica }, `Wrote ${cell} on ${replica}`);
  };

  return (
    <form className="write" onSubmit={submit} aria-labelledby="write-h">
      <h3 id="write-h" className="form-h">Write a cell</h3>
      <label>
        On
        <select value={replica} onChange={(e) => setReplica(e.target.value)} disabled={!live}>
          {lab.replicas.map((r) => <option key={r.name}>{r.name}</option>)}
        </select>
      </label>
      <label>
        Cell
        <input className="mono" value={cell} onChange={(e) => setCell(e.target.value)} disabled={!live} placeholder="table/row.column" />
      </label>
      <label>
        Value
        <input value={value} onChange={(e) => setValue(e.target.value)} disabled={!live} />
      </label>
      <label className="check">
        <input type="checkbox" checked={asAgent} onChange={(e) => setAsAgent(e.target.checked)} disabled={!live} />
        as an agent
      </label>
      <button type="submit" disabled={!live || !/^[^/]+\/[^.]+\..+$/.test(cell.trim())}>Write</button>
    </form>
  );
}

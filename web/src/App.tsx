import { useEffect, useState } from "react";
import { connect, type Source } from "./api";
import { Divergence } from "./components/Divergence";
import { Network } from "./components/Network";
import { Quarantine } from "./components/Quarantine";
import { TimeTravel } from "./components/TimeTravel";

export function App() {
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [roots, setRoots] = useState<Record<string, string> | null>(null);
  const [selected, setSelected] = useState(0);

  const reload = () => connect().then(setSource, (e: unknown) => setError(String(e)));
  useEffect(() => {
    void reload();
  }, []);
  useEffect(() => {
    source?.roots().then(setRoots, () => setRoots(null));
  }, [source]);

  if (error)
    return (
      <main className="shell">
        <div className="problem" role="alert">
          <p>The twinlog server answered with an error: {error}</p>
          <button type="button" onClick={() => { setError(null); void reload(); }}>Try again</button>
        </div>
      </main>
    );
  if (!source) return <main className="shell" aria-busy="true" />;

  const { replicas } = source.lab;
  const replica = replicas[selected];
  return (
    <main className="shell">
      <header className="top">
        <h1>
          <img className="mark" src="./mark.svg" alt="" width={22} height={22} />twinlog <span>split-brain lab</span>
        </h1>
        <p className="source" role="status">
          {source.sample === null
            ? "Live replicas"
            : source.sample.kind === "offline"
              ? <>Sample data · run <code>twinlog ui --lab .twinlog/lab</code> for yours</>
              : `Sample data · ${source.sample.stub} is not built yet`}
        </p>
      </header>

      <div className="layout">
        <Divergence replicas={replicas} roots={roots} selected={selected} onSelect={(i) => {
            setSelected(i);
            // The replica's history and quarantine sit below the fold; bring them to the reader.
            const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
            requestAnimationFrame(() => document.getElementById("inside")?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" }));
          }} />
        <aside className="side">
          <p className="lede">
            Replicas of one dataset, edited offline. Each keeps an append-only log; syncing exchanges the entries the other
            lacks, and edits by AI agents wait in quarantine until a person approves them.
          </p>
          <Network lab={source.lab} sample={source.sample} onChange={() => void reload()} />
        </aside>
      </div>

      {replica && (
        <>
          <h2 className="inside" id="inside">Inside {replica.name}</h2>
          <div className="pair">
            <section aria-labelledby="travel-h" className="panel">
              <h2 id="travel-h">Time travel</h2>
              <TimeTravel source={source} replica={replica} />
            </section>
            <section aria-labelledby="q-h" className="panel">
              <h2 id="q-h">Quarantine</h2>
              <Quarantine
                source={source}
                replica={replica.name}
                writable={source.sample === null && source.lab.writable === true}
                onChange={() => void reload()}
              />
            </section>
          </div>
        </>
      )}
    </main>
  );
}

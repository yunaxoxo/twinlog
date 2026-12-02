import { useEffect, useState } from "react";
import { connect, type Source } from "./api";
import { Network } from "./components/Network";
import { Quarantine } from "./components/Quarantine";
import { Replicas } from "./components/Replicas";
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

  if (error) return <main className="shell"><p role="alert">{error}</p></main>;
  if (!source) return <main className="shell" aria-busy="true" />;

  const { replicas } = source.lab;
  const replica = replicas[selected];
  return (
    <main className="shell">
      <header className="top">
        <h1>
          <img className="mark" src="./favicon.svg" alt="" width={22} height={22} />drift <span>split-brain lab</span>
        </h1>
        <p className="source" role="status">
          {source.sample === null
            ? "Live replicas"
            : source.sample.kind === "offline"
              ? "Sample data · no drift server running"
              : `Sample data · ${source.sample.stub} is not built yet`}
        </p>
      </header>

      <Replicas replicas={replicas} roots={roots} />

      <Network lab={source.lab} sample={source.sample} onChange={() => void reload()} />

      {replica && (
        <>
          <fieldset className="pick">
            <legend>Look inside</legend>
            {replicas.map((r, i) => (
              <label key={r.name}>
                <input type="radio" name="replica" checked={i === selected} onChange={() => setSelected(i)} />
                {r.name}
              </label>
            ))}
          </fieldset>
          <div className="pair">
            <section aria-labelledby="travel-h">
              <h2 id="travel-h">Time travel</h2>
              <TimeTravel source={source} replica={replica} />
            </section>
            <section aria-labelledby="q-h">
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

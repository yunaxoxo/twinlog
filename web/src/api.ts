import sample from "./sample.json";
import type { CellChange, Hlc, Lab, Rows, SampleReason } from "./types";

interface Sample {
  lab: Lab;
  states: Record<string, { at: string; op_id: string; rows: Rows }[]>;
  shadow: Record<string, CellChange[]>;
  roots: Record<string, string>;
}

const SAMPLE = sample as unknown as Sample;

/** The wall time a person reads (UTC, to the millisecond), the counter only when it matters, and the node. */
export const clockText = ([wall, logical, node]: Hlc) =>
  `${new Date(wall).toISOString().slice(11, 23)}${logical ? `+${logical}` : ""} @${node.toString(16)}`;

/** `"<wall_ms>.<logical>@<node hex>"`, the form the server parses. */
export const hlcText = ([wall, logical, node]: Hlc) => `${wall}.${String(logical).padStart(4, "0")}@${node.toString(16)}`;

class StubError extends Error {
  constructor(readonly stub: string) {
    super(`not built yet: ${stub}`);
  }
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!(response.headers.get("content-type") ?? "").includes("application/json")) {
    throw new TypeError("no twinlog server here"); // a static host answers /api with HTML
  }
  const body = (await response.json()) as { error?: string; stub?: string };
  if (response.status === 501 && body.stub) throw new StubError(body.stub);
  if (!response.ok) throw new Error(body.error ?? `HTTP ${response.status}`);
  return body as T;
}

/** The lab session token from the URL fragment (`#token=...`), printed by `twinlog ui --lab`. */
const token = new URLSearchParams(location.hash.slice(1)).get("token");

export type ActResult = { ok: true } | { ok: false; message: string };

/** One lab action. Errors come back as a sentence for the page, never as an exception. */
export async function act(path: string, body: Record<string, unknown>): Promise<ActResult> {
  if (!token) return { ok: false, message: "Open the URL `twinlog ui --lab` printed: it carries the session token." };
  try {
    const response = await fetch(`api/lab/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Twinlog-Token": token },
      body: JSON.stringify(body),
    });
    if (response.ok) return { ok: true };
    const reply = (await response.json().catch(() => ({}))) as { error?: string };
    return { ok: false, message: reply.error ?? `HTTP ${response.status}` };
  } catch {
    return { ok: false, message: "The twinlog server stopped." };
  }
}

/** Everything the page reads, from one place: the live server or the bundled sample. Never a mix. */
export interface Source {
  lab: Lab;
  sample: SampleReason | null;
  state(replica: string, at: Hlc | null): Promise<Rows>;
  shadow(replica: string): Promise<CellChange[]>;
  roots(): Promise<Record<string, string>>;
}

function sampleSource(reason: SampleReason): Source {
  return {
    lab: SAMPLE.lab,
    sample: reason,
    async state(replica, at) {
      const timeline = SAMPLE.states[replica] ?? [];
      if (at === null) return timeline.at(-1)?.rows ?? {};
      return timeline.find((s) => s.at === hlcText(at))?.rows ?? {};
    },
    async shadow(replica) {
      return SAMPLE.shadow[replica] ?? [];
    },
    async roots() {
      return SAMPLE.roots;
    },
  };
}

function liveSource(lab: Lab): Source {
  return {
    lab,
    sample: null,
    async state(replica, at) {
      const q = new URLSearchParams({ replica, ...(at ? { at: hlcText(at) } : {}) });
      return (await getJson<{ rows: Rows }>(`api/state?${q}`)).rows;
    },
    async shadow(replica) {
      return (await getJson<{ changes: CellChange[] }>(`api/shadow?${new URLSearchParams({ replica })}`)).changes;
    },
    async roots() {
      return (await getJson<{ roots: Record<string, string> }>("api/roots")).roots;
    },
  };
}

/**
 * Connect once. Live only when every endpoint the page needs answers; if any of them
 * is still a stub, the whole page uses the sample and names that stub.
 */
export async function connect(): Promise<Source> {
  try {
    const lab = await getJson<Lab>("api/lab");
    const live = liveSource(lab);
    const first = lab.replicas[0]?.name;
    await live.roots();
    if (first) await Promise.all([live.state(first, null), live.shadow(first)]);
    return live;
  } catch (error) {
    if (error instanceof StubError) return sampleSource({ kind: "stub", stub: error.stub });
    if (error instanceof TypeError) return sampleSource({ kind: "offline" });
    throw error;
  }
}

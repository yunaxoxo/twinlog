// Mirrors twinlog/model.py and twinlog/server.py. Keep field names identical.

export type Scalar = string | number | boolean | null;
export type Hlc = [wall_ms: number, logical: number, node: number];

export interface Op {
  op_id: string;
  hlc: Hlc;
  actor: string;
  table: string;
  row_id: string;
  kind: "set" | "delete";
  column: string | null;
  value: Scalar;
  derived_from: string | null;
}

export interface Review {
  op_id: string;
  verdict: "approve" | "reject";
  reviewer: string;
  at: Hlc;
  committed_op_id: string | null;
}

export interface ReplicaLog {
  name: string;
  node: number;
  committed: Op[];
  quarantined: Op[];
  reviews: Review[];
}

export type Rows = Record<string, Record<string, Record<string, Scalar>>>;

export interface CellChange {
  op_id: string;
  actor: string;
  table: string;
  row_id: string;
  column: string | null;
  before: Scalar;
  after: Scalar;
  deletes_row: boolean;
}

export interface Link {
  a: string;
  b: string;
  connected: boolean;
}

export interface Lab {
  source: "live" | "sample";
  /** True only under `twinlog ui --lab`: the page may write, sync, cut links and review. */
  writable?: boolean;
  replicas: ReplicaLog[];
  links?: Link[];
}

/** Why the page shows sample data: no server, or the stub a server endpoint is waiting for. */
export type SampleReason = { kind: "offline" } | { kind: "stub"; stub: string };

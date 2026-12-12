import os from "node:os";
import path from "node:path";

export const RUNS_DB = path.join(os.tmpdir(), "ses-e2e-runs.sqlite");
export const V1_DB = path.join(os.tmpdir(), "ses-e2e.sqlite");
export const DB_FILES = [RUNS_DB, V1_DB, `${RUNS_DB}-journal`, `${V1_DB}-journal`];

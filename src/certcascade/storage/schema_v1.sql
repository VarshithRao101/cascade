-- CASCADE SQLite schema v1 (docs/07 §5). All tables created up front so later phases
-- add behavior, not migrations.
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, setup TEXT, profile TEXT,
  config_hash TEXT, price_version TEXT, flags JSON, fingerprints JSON, meta JSON);

CREATE TABLE IF NOT EXISTS ledger_events (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, run_id TEXT, query_id TEXT, session_id TEXT, turn INT,
  stage TEXT, component TEXT, executor_id TEXT, model_name TEXT, model_fingerprint TEXT,
  cost_term TEXT NOT NULL, tokens_in INT, tokens_out INT, cached_tokens INT, cost_usd REAL,
  latency_ms REAL, energy_j REAL, energy_kind TEXT, price_version TEXT, prompt_hash TEXT,
  cell_id TEXT, extra JSON);
CREATE INDEX IF NOT EXISTS ix_ledger_run ON ledger_events(run_id);
CREATE INDEX IF NOT EXISTS ix_ledger_query ON ledger_events(query_id);

CREATE TABLE IF NOT EXISTS cert_cells (
  cell_id TEXT PRIMARY KEY, task_type TEXT, executor_id TEXT, verifier_id TEXT, band TEXT,
  length_class TEXT, session_state TEXT, state TEXT NOT NULL, epsilon REAL, delta REAL,
  n INT, k INT, p_value REAL, threshold REAL, epoch INT, deps JSON, failsafe_target TEXT,
  issued_at TEXT, revoked_at TEXT, revoke_reason TEXT, calibration_hash TEXT);

CREATE TABLE IF NOT EXISTS cert_history (
  id INTEGER PRIMARY KEY, ts TEXT, cell_id TEXT, epoch INT, old_state TEXT, new_state TEXT,
  reason TEXT);

CREATE TABLE IF NOT EXISTS cert_evidence (
  cell_id TEXT, epoch INT, item_id TEXT, label INT, source TEXT, answer_hash TEXT,
  PRIMARY KEY (cell_id, epoch, item_id));

CREATE TABLE IF NOT EXISTS change_events (
  id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, component TEXT, old_fp TEXT, new_fp TEXT,
  detail JSON, cells_revoked INT);

CREATE TABLE IF NOT EXISTS fingerprints (
  component TEXT, ts TEXT, fp TEXT, method TEXT, probe_set_hash TEXT);

CREATE TABLE IF NOT EXISTS replays (
  id INTEGER PRIMARY KEY, event_id INT, item_id TEXT, old_answer_hash TEXT,
  new_answer_hash TEXT, equivalent INT, carried_label INT);

CREATE TABLE IF NOT EXISTS audits (
  id INTEGER PRIMARY KEY, ts TEXT, cell_id TEXT, query_id TEXT, label INT, labeler TEXT,
  cost_usd REAL, reason TEXT);

CREATE TABLE IF NOT EXISTS verifier_audits (
  verifier_id TEXT, executor_id TEXT, band TEXT, task_type TEXT, n_wrong INT,
  n_wrong_passed INT, n_right INT, n_right_failed INT, beta REAL, beta_ucb REAL, phi REAL,
  ts TEXT);

CREATE TABLE IF NOT EXISTS artifacts (
  id TEXT PRIMARY KEY, run_id TEXT, query_id TEXT, artifact_type TEXT, content TEXT,
  producer TEXT, input_hash TEXT, trust TEXT, verified INT, created_at TEXT, ttl_s INT,
  parent_ids JSON);

CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY, created_at TEXT, current_executor TEXT, smoothed_score REAL,
  switches INT);

CREATE TABLE IF NOT EXISTS turns (
  session_id TEXT, turn INT, query_id TEXT, executor_id TEXT, switched INT, handoff_tokens INT,
  PRIMARY KEY (session_id, turn));

CREATE TABLE IF NOT EXISTS length_audits (
  query_id TEXT, length_class TEXT, omission INT, correct INT, labeler TEXT);

-- Label matrix (P1): every executor's graded answer on every non-test item (docs/11 §3).
CREATE TABLE IF NOT EXISTS labels (
  item_id TEXT, dataset TEXT, split TEXT, executor_id TEXT, model_fingerprint TEXT,
  prompt_hash TEXT, sample INT, text TEXT, extracted TEXT, correct INT, tokens_in INT,
  tokens_out INT, cached_tokens INT, cost_usd REAL, latency_ms REAL, finish_reason TEXT,
  rounds INT, run_id TEXT, ts TEXT,
  PRIMARY KEY (item_id, executor_id, prompt_hash, sample));
CREATE INDEX IF NOT EXISTS ix_labels_exec ON labels(executor_id, dataset, split);

-- Length labels (P3, N4): each executor's graded answer at each length class.
CREATE TABLE IF NOT EXISTS length_labels (
  item_id TEXT, dataset TEXT, split TEXT, executor_id TEXT, length_class TEXT,
  prompt_hash TEXT, correct INT, tokens_out INT, cost_usd REAL, run_id TEXT, ts TEXT,
  PRIMARY KEY (item_id, executor_id, length_class, prompt_hash));

-- Verifier labels (P4, N1): each verifier's verdict on each executor's labeled answer.
-- applicable=0 means the check had nothing to test (gated as a fail). Costs are what the
-- check would cost in the pipeline (agreement = the partner's generation).
CREATE TABLE IF NOT EXISTS verifier_labels (
  item_id TEXT, executor_id TEXT, verifier_id TEXT, prompt_hash TEXT, applicable INT,
  passed INT, cost_usd REAL, tokens_in INT, tokens_out INT, latency_ms REAL, run_id TEXT,
  ts TEXT, PRIMARY KEY (item_id, executor_id, verifier_id, prompt_hash));

-- N5 behavioral baselines (D-077): normalized canary answers of every probe run, grouped
-- by the baseline they belong to (a detected change starts a new baseline).
CREATE TABLE IF NOT EXISTS probe_runs (
  component TEXT, ts TEXT, probe_set TEXT, baseline_id TEXT, answers TEXT);

-- N5 monitors (P6): e-process state + label-free drift counters per cell epoch.
CREATE TABLE IF NOT EXISTS monitors (
  cell_id TEXT, epoch INT, log_k REAL, n INT, losses INT, alarmed INT, seen INT, fails INT,
  base_n INT, base_fails INT, updated TEXT, PRIMARY KEY (cell_id, epoch));

-- D-089: local tie-break votes (one local model per world). choice = the cheap executor whose
-- answer the local model agrees with (exactly one of the disagreeing pair), '' = no majority.
CREATE TABLE IF NOT EXISTS tiebreak_labels (
  item_id TEXT PRIMARY KEY,
  model TEXT NOT NULL,
  prompt_hash TEXT NOT NULL,
  text TEXT,
  choice TEXT NOT NULL DEFAULT '',
  cost_usd REAL NOT NULL DEFAULT 0,
  tokens_in INTEGER, tokens_out INTEGER,
  latency_ms REAL,
  energy_j REAL,
  ts TEXT NOT NULL
);

-- D-106: signed answer certificates, revocation list, recall, dependency DAG
CREATE TABLE IF NOT EXISTS answer_certs (
  cert_id TEXT PRIMARY KEY, ts TEXT, query_id TEXT, query_hash TEXT, answer_hash TEXT,
  cell_id TEXT, epoch INT, assurance TEXT, eps REAL, delta REAL, deps JSON, parents JSON,
  query_text TEXT, status TEXT DEFAULT 'valid', revoked_at TEXT, reason TEXT,
  corrected_by TEXT);
CREATE INDEX IF NOT EXISTS answer_certs_cell ON answer_certs(cell_id, epoch, ts);

-- N2 multi-turn labels (D-126): one row per answered turn. prefix_executor is who wrote the
-- history the answer was given with (= executor_id for its own session; another executor for a
-- switch probe), so the switch matrix compares the same turn with and without a handoff.
CREATE TABLE IF NOT EXISTS session_labels (
  session_id TEXT, executor_id TEXT, turn INT, prefix_executor TEXT, prompt_hash TEXT,
  text TEXT, correct INT, tokens_in INT, tokens_out INT, cost_usd REAL, latency_ms REAL,
  run_id TEXT, ts TEXT,
  PRIMARY KEY (session_id, executor_id, turn, prefix_executor, prompt_hash));

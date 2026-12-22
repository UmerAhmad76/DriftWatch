CREATE TABLE IF NOT EXISTS users(
 id serial PRIMARY KEY, email text UNIQUE NOT NULL, name text NOT NULL, hash text NOT NULL,
 role text NOT NULL CHECK(role IN ('admin','engineer','viewer')), active boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS sessions(token text PRIMARY KEY, uid int REFERENCES users ON DELETE CASCADE, expires timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS models(
 id serial PRIMARY KEY, name text UNIQUE NOT NULL, kind text NOT NULL CHECK(kind IN ('classification','regression')),
 features text[] NOT NULL, current_v int NOT NULL DEFAULT 1, demo boolean NOT NULL DEFAULT false,
 warn float NOT NULL DEFAULT .1, critical float NOT NULL DEFAULT .25, loss float NOT NULL DEFAULT .1,
 window_size int NOT NULL DEFAULT 500, created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS versions(
 model int REFERENCES models, v int NOT NULL, weights jsonb NOT NULL, reference_rows jsonb NOT NULL,
 baseline jsonb NOT NULL, created timestamptz DEFAULT now(), PRIMARY KEY(model,v)
);
CREATE TABLE IF NOT EXISTS api_keys(token text PRIMARY KEY, model int REFERENCES models, prefix text, created timestamptz DEFAULT now());
CREATE TABLE IF NOT EXISTS predictions(
 seq bigserial PRIMARY KEY, model int, v int, event_id text NOT NULL, x jsonb NOT NULL, score float NOT NULL,
 label float, label_at timestamptz, pending float, due timestamptz, at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(model,event_id), FOREIGN KEY(model,v) REFERENCES versions
);
CREATE INDEX IF NOT EXISTS window_idx ON predictions(model,v,seq DESC);
CREATE INDEX IF NOT EXISTS due_idx ON predictions(due) WHERE pending IS NOT NULL;
CREATE TABLE IF NOT EXISTS runs(
 id serial PRIMARY KEY, model int, v int, first_seq bigint, last_seq bigint, at timestamptz DEFAULT clock_timestamp(),
 status text NOT NULL, stats jsonb NOT NULL, FOREIGN KEY(model,v) REFERENCES versions,
 UNIQUE(model,v,last_seq)
);
CREATE INDEX IF NOT EXISTS run_idx ON runs(model,v,id DESC);
CREATE TABLE IF NOT EXISTS alerts(
 id serial PRIMARY KEY, model int REFERENCES models, run int REFERENCES runs, severity text, reason text, state text DEFAULT 'Open',
 note text DEFAULT '', at timestamptz DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX IF NOT EXISTS active_incidents ON alerts(model,reason) WHERE state!='Resolved';
CREATE TABLE IF NOT EXISTS requests(
 id serial PRIMARY KEY, model int REFERENCES models, v int, run int REFERENCES runs UNIQUE, who int REFERENCES users,
 state text DEFAULT 'Pending', candidate int, review jsonb, reviewer int REFERENCES users, at timestamptz DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX IF NOT EXISTS active_requests ON requests(model) WHERE state IN ('Pending','Queued','Ready');
CREATE TABLE IF NOT EXISTS audit(id serial PRIMARY KEY, actor text NOT NULL, action text NOT NULL, at timestamptz DEFAULT clock_timestamp());
CREATE TABLE IF NOT EXISTS outbound(id serial PRIMARY KEY, payload jsonb, tries int DEFAULT 0, sent boolean DEFAULT false, due timestamptz DEFAULT now());
CREATE OR REPLACE VIEW dw_monitoring AS
SELECT r.at AS time, m.id AS model_id,m.name AS model_name,r.v AS version,r.status,
(r.stats->>'data')::float AS data_psi,(r.stats->>'pred')::float AS prediction_psi,
(r.stats->>'coverage')::float AS label_coverage,(r.stats->>'loss')::float AS performance_loss,
(r.stats->>'missing')::int AS missing_values,(r.stats->>'n')::int AS events
FROM runs r JOIN models m ON r.model=m.id;

import { useId, useState } from "react";
import { Waves, Box, ArrowRight, ChevronRight, Activity } from "lucide-react";
export interface Shift {
  psi: number | null;
  ks: number | null;
  p: number | null;
  distance: number | null;
  missing: number;
  outside: number;
  edges: number[];
  ref: number[];
  cur: number[];
}
export type Metrics = Record<string, number | null>;
export interface Stats {
  detectors?: Record<string, number>;
  status: string;
  data: number;
  pred: number;
  metrics: Metrics;
  coverage: number;
  loss: number | null;
  missing: number;
  reason: string;
  n: number;
  fields: Record<string, Shift>;
  output: Shift;
  positive_rate: number | null;
  mean_score: number;
  ks_hits: string[];
}
export interface Model {
  algorithm: string;
  id: number;
  name: string;
  demo: boolean;
  external: boolean;
  kind: string;
  features: string[];
  current_v: number;
  baseline: Metrics;
  stats: Stats | null;
  volume: number;
  waiting: number;
  at: string | null;
  warn: number;
  critical: number;
  loss: number;
  window_size: number;
}
export interface Run {
  at: string;
  model: number;
  v: number;
  data: number;
  pred: number;
  status: string;
  n: number;
  metrics: Metrics;
  coverage: number;
}
export interface Person {
  verified?: boolean;
  mfa?: boolean;
  name: string;
  role: string;
  email: string;
  id: number;
  active: boolean;
}
export interface State {
  trials: { model: number; candidate: number; traffic: number }[];
  user: Person & { permissions: string[] };
  now: string;
  models: Model[];
  history: Run[];
  versions: {
    dataset?: string;
    params?: Record<string, number>;
    shap?: number[];
    validation_mse?: number;
    model: number;
    v: number;
    baseline: Metrics;
    created: string;
  }[];
  alerts: {
    id: number;
    model: number;
    at: string;
    state: string;
    severity: string;
    note: string;
    reason: string;
  }[];
  requests: {
    id: number;
    model: number;
    v: number;
    candidate: number | null;
    state: string;
    at: string;
    review: null | {
      error?: string;
      champion: Metrics;
      challenger: Metrics;
      train: number;
      holdout: number;
    };
  }[];
  keys: {
    scopes: string[];
    expires: string | null;
    last_used: string | null;
    model: number;
    prefix: string;
    created: string;
  }[];
  users: Person[];
  audit: { id: number; actor: string; action: string; at: string }[];
  tracking: boolean;
  webhook: boolean;
}
let rotation: Promise<Response> | undefined;
export async function api(
  path: string,
  data?: unknown,
  retry = true,
): Promise<any> {
  const res = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (
    res.status === 401 &&
    retry &&
    ![
      "login",
      "setup",
      "refresh",
      "recovery",
      "reset",
      "mfa/start",
      "mfa/confirm",
    ].includes(path)
  ) {
    rotation ??= fetch("/api/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }).finally(() => (rotation = undefined));
    if ((await rotation).ok) return api(path, data, false);
  }
  const json = await res.json();
  if (!res.ok)
    throw new Error(
      Array.isArray(json.detail)
        ? json.detail[0].msg
        : json.detail || "Operation failed",
    );
  return json;
}
export const fmt = (n?: number | null, d = 3) =>
  n == null ? "—" : n.toFixed(d);
export const stamp = (s?: string | null) =>
  s
    ? new Date(s).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
export const age = (s: string | null, now: string) => {
  if (!s) return "Awaiting data";
  let min = Math.max(0, Math.floor((+new Date(now) - +new Date(s)) / 60000));
  return min < 1
    ? "Just now"
    : min < 60
      ? min + "m ago"
      : min < 1440
        ? Math.floor(min / 60) + "h ago"
        : Math.floor(min / 1440) + "d ago";
};
export const perf = (obj?: Metrics) =>
  obj && ("F1" in obj || "MAE" in obj)
    ? "F1" in obj
      ? fmt(obj.F1) + " F1"
      : fmt(obj.MAE) + " MAE"
    : "—";
export const color = (s: string) =>
  ["Critical", "Failed gate", "Rejected", "Error"].includes(s)
    ? "red"
    : ["Warning", "Pending", "Queued", "Open"].includes(s)
      ? "orange"
      : ["Healthy", "Deployed", "Ready", "Approved"].includes(s)
        ? "green"
        : "muted";
export function Badge({ s }: { s: string }) {
  return (
    <span className={"badge " + color(s)}>
      <i />
      {s}
    </span>
  );
}
export function Logo() {
  return (
    <div className="logo">
      <b>
        <Waves size={23} strokeWidth={2.4} />
      </b>
      DriftWatch
    </div>
  );
}
export function Empty({ text }: { text: string }) {
  return (
    <div className="empty">
      <Activity />
      {text}
    </div>
  );
}
export function Table({
  headers,
  children,
}: {
  headers: string[];
  children: React.ReactNode;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export function Models({
  models,
  now,
  full = false,
}: {
  models: Model[];
  now: string;
  full?: boolean;
}) {
  return (
    <section>
      <div className="sectiontitle">
        <h2>{full ? "Registered models" : "Model overview"}</h2>
        {!full && (
          <a href="#Models">
            View all <ArrowRight size={15} />
          </a>
        )}
      </div>
      {models.length ? (
        <Table
          headers={[
            "Model",
            "Status",
            "Data PSI",
            "Prediction PSI",
            "Performance",
            "Last check",
            "",
          ]}
        >
          {models.map((m) => (
            <tr
              className="click"
              key={m.id}
              onClick={() => (location.hash = "Details/" + m.id)}
            >
              <td>
                <a className="name" href={"#Details/" + m.id}>
                  <span className={"cube c" + (m.id % 4)}>
                    <Box size={17} />
                  </span>
                  {m.name}
                  <small>v{m.current_v}</small>
                </a>
              </td>
              <td>
                <Badge s={m.stats?.status || "Collecting"} />
              </td>
              <td>{fmt(m.stats?.data)}</td>
              <td>{fmt(m.stats?.pred)}</td>
              <td>{perf(m.stats?.metrics)}</td>
              <td>{age(m.at, now)}</td>
              <td>
                <ChevronRight size={16} />
              </td>
            </tr>
          ))}
        </Table>
      ) : (
        <Empty text="No matching models" />
      )}
    </section>
  );
}
function path(data: number[], w: number, h: number, top: number) {
  let step = w / Math.max(data.length - 1, 1);
  return data
    .map((v, i) => {
      let y = h - (v * h) / top;
      return i
        ? "C" +
            (i - 0.52) * step +
            " " +
            (h - (data[i - 1] * h) / top) +
            " " +
            (i - 0.48) * step +
            " " +
            y +
            " " +
            i * step +
            " " +
            y
        : "M0 " + y;
    })
    .join(" ");
}
export function Spark({ data }: { data: number[] }) {
  let id = useId();
  if (data.length < 2) return null;
  let low = Math.min(...data) * 0.95,
    pts = data.map((x) => x - low),
    d = path(pts, 100, 36, Math.max(...pts) || 1);
  return (
    <svg className="spark" viewBox="0 -4 100 46">
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".22" />
          <stop offset="1" stopColor="currentColor" stopOpacity=".01" />
        </linearGradient>
      </defs>
      <path d={d + "L100 42H0Z"} fill={"url(#" + id + ")"} />
      <path
        d={d}
        stroke="currentColor"
        fill="none"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
    </svg>
  );
}
export interface Point {
  at: string;
  a: number;
  b: number;
}
export function Chart({
  points,
  title = "Drift trends",
  labels = ["Data PSI", "Prediction PSI"],
}: {
  points: Point[];
  title?: string;
  labels?: string[];
}) {
  let [hover, set] = useState<number | null>(null),
    id = useId();
  let top =
    Math.ceil(Math.max(0.04, ...points.flatMap((t) => [t.a, t.b])) * 5) / 5;
  let j = hover == null ? -1 : Math.min(hover, points.length - 1),
    x = (j * 100) / (points.length - 1 || 1);
  return (
    <section className="chart">
      <div className="sectiontitle">
        <h2>{title}</h2>
        <div className="legend">
          <span>
            <i />
            {labels[0]}
          </span>
          <span>
            <i />
            {labels[1]}
          </span>
        </div>
      </div>
      {points.length < 2 ? (
        <Empty text="Waiting for two complete windows" />
      ) : (
        <div
          className="plot"
          onMouseLeave={() => set(null)}
          onMouseMove={(e) => {
            let r = e.currentTarget.getBoundingClientRect();
            set(
              Math.max(
                0,
                Math.round(
                  ((e.clientX - r.left) / r.width) * (points.length - 1),
                ),
              ),
            );
          }}
        >
          {[0, 1, 2, 3, 4].map((k) => (
            <div className="gridline" key={k} style={{ top: 25 * k + "%" }}>
              <span>{fmt(((4 - k) * top) / 4, 2)}</span>
            </div>
          ))}
          <svg viewBox="0 0 680 180" preserveAspectRatio="none">
            {["var(--g)", "var(--v)"].map((c, k) => {
              let d = path(
                points.map((t) => (k ? t.b : t.a)),
                680,
                180,
                top,
              );
              return (
                <g key={k}>
                  <defs>
                    <linearGradient id={id + k} x2="0" y2="1">
                      <stop stopColor={c} stopOpacity=".16" />
                      <stop offset="1" stopColor={c} stopOpacity=".01" />
                    </linearGradient>
                  </defs>
                  <path d={d + "L680 180H0Z"} fill={"url(#" + id + k + ")"} />
                  <path
                    d={d}
                    stroke={c}
                    fill="none"
                    strokeWidth="2.6"
                    vectorEffect="non-scaling-stroke"
                  />
                </g>
              );
            })}
          </svg>
          <div className="ticks">
            {points
              .filter(
                (p, i) =>
                  points.length <= 7 ||
                  Array.from({ length: 7 }, (_, k) =>
                    Math.round((k * (points.length - 1)) / 6),
                  ).includes(i),
              )
              .map((p, i) => (
                <span key={i}>
                  {+new Date(points.at(-1)!.at) - +new Date(points[0].at) >
                  86400000
                    ? stamp(p.at).split(",")[0]
                    : stamp(p.at).split(",")[1]}
                </span>
              ))}
          </div>
          {j >= 0 && (
            <div className="cursor" style={{ left: x + "%" }}>
              <div style={x > 58 ? { right: 5 } : { left: 5 }}>
                {stamp(points[j].at)}
                <br />
                {labels[0]} {fmt(points[j].a)}
                <br />
                {labels[1]} {fmt(points[j].b)}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
export function Health({ models }: { models: Model[] }) {
  let parts = ["Healthy", "Warning", "Critical", "Collecting"]
    .map((s) => ({
      s,
      n: models.filter((m) => (m.stats?.status || "Collecting") === s).length,
    }))
    .filter((o) => o.n || o.s !== "Collecting");
  let cur = 0;
  return (
    <section className="health">
      <div className="sectiontitle">
        <h2>Model health</h2>
      </div>
      <div className="ring">
        <svg viewBox="0 0 120 120">
          {parts.map(({ s, n }) => {
            let offset = cur;
            cur += (n * 100) / models.length;
            return n ? (
              <circle
                key={s}
                className={color(s)}
                cx="60"
                cy="60"
                r="50"
                fill="none"
                pathLength="100"
                strokeWidth="12"
                strokeLinecap="round"
                stroke="currentColor"
                strokeDasharray={
                  Math.max(0.1, cur - offset - (n === models.length ? 0 : 5)) +
                  " 100"
                }
                strokeDashoffset={-offset - 2.5}
              />
            ) : null;
          })}
        </svg>
        <div>
          <strong>{models.length}</strong>Models
        </div>
      </div>
      <div className="healthlabels">
        {parts.map(({ s, n }) => (
          <div key={s}>
            <span>
              <i className={color(s)} />
              {s}
            </span>
            <b>{n}</b>
          </div>
        ))}
      </div>
    </section>
  );
}

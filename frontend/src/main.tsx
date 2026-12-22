import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Boxes,
  ChartNoAxesCombined,
  Activity,
  ShieldCheck,
  Bell,
  RefreshCw,
  FlaskConical,
  Settings,
  KeyRound,
  Search,
  Plus,
  CalendarDays,
  Users,
  Download,
  TriangleAlert,
  Box,
  Radio,
  History,
  Menu,
  X,
  LogOut,
  Sun,
  Moon,
  ArrowRight,
  Check,
  Play,
  ChevronDown,
  SlidersHorizontal,
} from "lucide-react";
import {
  api,
  Logo,
  State,
  Model,
  Models,
  Table,
  Badge,
  Chart,
  Health,
  Spark,
  Empty,
  fmt,
  stamp,
  perf,
  Metrics,
  Shift,
} from "./shared";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import { Account, exportPdf } from "./Account";

const roles = [
  "viewer",
  "operator",
  "reviewer",
  "auditor",
  "engineer",
  "admin",
];
const nav = [
  [
    "Monitor",
    ["Overview", "Models", "Data drift", "Performance", "Data quality"],
  ],
  ["Operations", ["Alerts", "Retraining", "Simulation lab", "Reports"]],
  ["Workspace", ["Integrations", "Team", "Audit log", "Settings", "Account"]],
] as const;
const icons = [
  LayoutDashboard,
  Boxes,
  ChartNoAxesCombined,
  Activity,
  ShieldCheck,
  Bell,
  RefreshCw,
  FlaskConical,
  Download,
  KeyRound,
  Users,
  History,
  Settings,
  ShieldCheck,
];
const captions: Record<string, string> = {
  Account: "Manage sign-in, verification and sessions",
  Overview: "Health and drift across your models",
  Models: "Browse registered models and their active versions",
  "Data drift": "Compare the latest window with the reference distribution",
  Performance: "Evaluate predictions matched to ground truth",
  "Data quality": "Check feature completeness and label coverage",
  Alerts: "Review and resolve monitoring incidents",
  Retraining: "Review evidence, compare candidates and control releases",
  "Simulation lab": "Inject controlled changes into sandbox models",
  Reports: "Export monitoring history for offline analysis",
  Integrations: "Connect prediction services and alert destinations",
  Team: "Manage access to this workspace",
  "Audit log": "Recent changes and authorization decisions",
  Settings: "Tune monitoring policy for future windows",
};
const value = (f: FormData, key: string) => String(f.get(key) || "");
function Auth({ ready }: { ready: () => void }) {
  const [recover, reset] = useState(false);
  const [setup, set] = useState<boolean | null>(null),
    [error, err] = useState(""),
    [busy, b] = useState(false);
  useEffect(() => {
    api("bootstrap")
      .then((r) => set(r.empty))
      .catch(() =>
        err("API unavailable. Check the local server and PostgreSQL."),
      );
  }, []);
  return (
    <main className="auth">
      <aside>
        <Logo />
        <div>
          <span className="kicker">MODEL MONITORING</span>
          <h1>
            See drift as it happens.
            <br />
            Release with <em>evidence.</em>
          </h1>
          <p>
            Compare live predictions with your baseline. Review each candidate
            before deployment.
          </p>
        </div>
        <svg viewBox="0 0 680 300" preserveAspectRatio="none">
          {Array.from({ length: 31 }, (_, i) => (
            <path
              key={i}
              d={
                "M-10 " +
                (180 + i * 4) +
                "C170 " +
                (160 - i * 7) +
                " 220 " +
                (360 - i * 3) +
                " 450 " +
                (135 + i * 4) +
                " S620 " +
                (100 - i * 5) +
                " 720 " +
                (35 + i * 5)
              }
              fill="none"
              stroke="#59ecd1"
              strokeOpacity={0.8 - i * 0.02}
            />
          ))}
        </svg>
      </aside>
      <form
        onSubmit={async (ev) => {
          ev.preventDefault();
          let f = new FormData(ev.currentTarget),
            p = Object.fromEntries(f);
          b(true);
          try {
            if (recover) {
              if (!p.token) {
                await api("recovery", { email: p.email });
                err(
                  "If this address is verified, check your inbox. Enter the code and your new password.",
                );
                return;
              }
              await api("reset", { token: p.token, password: p.password });
              reset(false);
              err("Password changed. Sign in to continue.");
              return;
            }
            if (setup) {
              await api("setup", p);
              set(false);
            }
            await api("login", {
              email: p.email,
              password: p.password,
              code: p.code || undefined,
            });
            ready();
          } catch (e) {
            err((e as Error).message);
          } finally {
            b(false);
          }
        }}
      >
        <Logo />
        <h1>{setup ? "Create your workspace" : "Welcome back"}</h1>
        <p>
          {setup
            ? "Set up the first administrator account."
            : "Sign in to your monitoring workspace."}
        </p>
        {setup && (
          <label>
            Full name
            <input required name="name" minLength={2} />
          </label>
        )}
        <label>
          Email address
          <input
            type="email"
            name="email"
            required
            placeholder="you@example.com"
          />
        </label>
        <label>
          {recover ? "New password" : "Password"}
          <input
            type="password"
            name="password"
            required={!recover}
            minLength={12}
            placeholder="At least 12 characters"
          />
        </label>
        {setup === false &&
          (recover ? (
            <label>
              Email code (leave blank to request one)
              <input name="token" />
            </label>
          ) : (
            <label>
              Authenticator code (if enabled)
              <input
                name="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
              />
            </label>
          ))}
        {error && <p role="alert">{error}</p>}
        <button disabled={busy || setup === null}>
          {busy
            ? "Connecting…"
            : recover
              ? "Request code or reset"
              : setup
                ? "Create account"
                : "Sign in"}
          <ArrowRight />
        </button>
        {setup === false && (
          <button
            type="button"
            className="secondary"
            onClick={() => {
              reset(!recover);
              err("");
            }}
          >
            {recover ? "Back to sign in" : "Forgot password?"}
          </button>
        )}
      </form>
    </main>
  );
}

function Features({ fields }: { fields: Record<string, Shift> }) {
  const [field, choose] = useState(Object.keys(fields)[0]);
  const key = fields[field] ? field : Object.keys(fields)[0],
    t = fields[key];
  return (
    <>
      <section>
        <div className="sectiontitle">
          <h2>Distribution comparison</h2>
          <select
            aria-label="Feature"
            value={key}
            onChange={(e) => choose(e.target.value)}
          >
            {Object.keys(fields).map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </div>
        <div className="legend pad">
          <span>
            <i />
            Reference
          </span>
          <span>
            <i />
            Current
          </span>
        </div>
        {t.ref.length ? (
          <div className="bars">
            {t.ref.map((v, i) => {
              let max = Math.max(...t.ref, ...t.cur);
              return (
                <div
                  key={i}
                  title={
                    "Upper edge " +
                    (t.edges[i] ?? "∞") +
                    " · " +
                    fmt(v * 100, 1) +
                    "% vs " +
                    fmt(t.cur[i] * 100, 1) +
                    "%"
                  }
                >
                  <b style={{ height: (100 * v) / max + "%" }} />
                  <b style={{ height: (100 * t.cur[i]) / max + "%" }} />
                  <small>{i + 1}</small>
                </div>
              );
            })}
          </div>
        ) : (
          <Empty text="No valid feature values" />
        )}
      </section>
      <section>
        <div className="sectiontitle">
          <h2>Statistical tests</h2>
        </div>
        <Table
          headers={[
            "Feature",
            "PSI",
            "KS statistic",
            "p-value",
            "Wasserstein",
            "Missing",
          ]}
        >
          {Object.entries(fields).map(([k, v]) => (
            <tr key={k} className="click" onClick={() => choose(k)}>
              <td>{k}</td>
              <td>{fmt(v.psi)}</td>
              <td>{fmt(v.ks)}</td>
              <td>{v.p?.toExponential(2) ?? "—"}</td>
              <td>{fmt(v.distance)}</td>
              <td>{v.missing}</td>
            </tr>
          ))}
        </Table>
      </section>
    </>
  );
}
function download(filename: string, data: string) {
  const url = URL.createObjectURL(new Blob([data], { type: "text/csv" }));
  let a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function Compare({
  a,
  b,
  labels = ["Reference", "Latest"],
}: {
  a: Metrics;
  b: Metrics;
  labels?: string[];
}) {
  return (
    <Table headers={["Metric", ...labels, "Difference"]}>
      {Object.entries(a).map(([key, v]) => (
        <tr key={key}>
          <td>{key}</td>
          <td>{fmt(v)}</td>
          <td>{fmt(b[key])}</td>
          <td>{v != null && b[key] != null ? fmt(b[key]! - v) : "—"}</td>
        </tr>
      ))}
    </Table>
  );
}

function App() {
  const [hidden, hide] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem("dw-widgets") || "[]"),
  );
  const [modelFilter, selectModel] = useState(0);
  const [statusFilter, selectStatus] = useState("");
  const [state, put] = useState<State | null>(null),
    [signed, auth] = useState<boolean | null>(null),
    [route, go] = useState(location.hash),
    [days, period] = useState(7),
    [search, find] = useState(""),
    [open, menu] = useState(false),
    [modal, show] = useState(""),
    [busy, wait] = useState(false),
    [toast, msg] = useState(""),
    [online, live] = useState(true),
    [secret, key] = useState(""),
    [dark, theme] = useState(localStorage.theme === "dark"),
    [alertFilter, filter] = useState("Active");
  const refresh = async () => {
    try {
      let s = await api("state");
      put(s);
      auth(true);
      live(true);
    } catch (e) {
      live(false);
      if ((e as Error).message === "Sign in required" || !state) auth(false);
    }
  };
  useEffect(() => {
    refresh();
    let hash = () => {
      go(location.hash);
      menu(false);
      show("");
      find("");
      key("");
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", hash);
    return () => removeEventListener("hashchange", hash);
  }, []);
  useEffect(() => {
    if (!signed) return;
    let t = setInterval(refresh, 6000);
    return () => clearInterval(t);
  }, [signed, state]);
  useEffect(() => {
    if (toast) {
      let t = setTimeout(() => msg(""), 5000);
      return () => clearTimeout(t);
    }
  }, [toast]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        menu(false);
        show("");
        find("");
      }
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, []);
  if (signed === false) return <Auth ready={refresh} />;
  if (!state) return <div className="empty">Loading workspace…</div>;
  const { user, models, alerts, requests, versions, history } = state;
  const can = (permission: string) => user.permissions.includes(permission);
  const [raw, id] = decodeURIComponent(route.slice(1)).split("/"),
    page = raw in captions || raw === "Details" ? raw : "Overview";
  const options = models.filter((m) => page !== "Simulation lab" || m.demo);
  const m =
      options.find((m) => m.id === Number(id)) ||
      (options[0] as Model | undefined),
    s = m?.stats;
  const selected = [
    "Details",
    "Performance",
    "Data drift",
    "Data quality",
    "Settings",
    "Simulation lab",
    "Integrations",
  ].includes(page);
  const byId = (id: number) => models.find((m) => m.id === id)!;
  const matches = models.filter((m) =>
    m.name.toLowerCase().includes(search.toLowerCase()),
  );
  const active = alerts.filter((a) => a.state !== "Resolved");
  const hist = history.filter(
    (r) =>
      (page !== "Reports" ||
        ((!modelFilter || r.model === modelFilter) &&
          (!statusFilter || r.status === statusFilter))) &&
      +new Date(state.now) - +new Date(r.at) < days * 86400000,
  );
  const timeline = hist.filter(
    (r) => r.model === m?.id && r.v === m?.current_v,
  );
  const groups = new Map<number, typeof hist>();
  hist.forEach((r) => {
    let k = Math.floor((+new Date(state.now) - +new Date(r.at)) / 7200000);
    groups.set(k, [...(groups.get(k) || []), r]);
  });
  const points = [...groups.values()].map((a) => ({
    at: a[0].at,
    a: a.reduce((n, r) => n + r.data, 0) / a.length,
    b: a.reduce((n, r) => n + r.pred, 0) / a.length,
  }));
  const grouped = [...groups.values()],
    perHour = (fn: (r: (typeof hist)[number]) => number) =>
      grouped.map((a) => a.reduce((n, r) => n + fn(r), 0));
  const totals = [
    models.length,
    hist.reduce((a, r) => a + r.n, 0).toLocaleString("en-US"),
    models.filter(
      (m) =>
        m.stats &&
        (m.stats.data >= m.warn ||
          m.stats.pred >= m.warn ||
          m.stats.ks_hits.length),
    ).length,
    active.length,
  ];
  const sparks = [
    grouped.map(
      (a) =>
        new Set(a.filter((r) => r.status === "Healthy").map((r) => r.model))
          .size,
    ),
    perHour((r) => r.n).map((_, i, arr) =>
      arr.slice(0, i + 1).reduce((a, b) => a + b, 0),
    ),
    perHour((r) => +(r.status !== "Healthy")),
    perHour((r) => +(r.status === "Critical")),
  ];
  const act = async (
    path: string,
    p: unknown = {},
    success = "Changes saved",
  ) => {
    wait(true);
    try {
      let result = await api(path, p);
      show("");
      msg(success);
      if (path === "logout") {
        auth(false);
        put(null);
        key("");
        location.hash = "";
        return;
      }
      await refresh();
      return result;
    } catch (e) {
      msg((e as Error).message);
    } finally {
      wait(false);
    }
  };
  const decide = (path: string, t: string) => {
    if (confirm(t)) act(path);
  };
  const add = async (f: FormData) => {
    try {
      let rows = (await (f.get("csv") as File).text())
        .trim()
        .split(/\r?\n/)
        .map((l) => l.split(",").map((v) => v.trim()));
      const cols = rows.shift()!;
      if (
        cols.pop() !== "label" ||
        rows.some(
          (r) =>
            r.length !== cols.length + 1 ||
            r.some((c) => !c || !Number.isFinite(+c)),
        )
      )
        throw new Error("Use numeric CSV rows and a final label column");
      const external = f.has("external");
      if (external && cols.pop() !== "score")
        throw new Error("Expected score immediately before label");
      const r = await act(
        "models",
        {
          features: cols,
          algorithm: f.get("algorithm"),
          categorical: value(f, "categorical")
            .split(",")
            .map((x) => x.trim())
            .filter(Boolean),
          name: f.get("name"),
          kind: f.get("kind"),
          x: rows.map((r) => r.slice(0, external ? -2 : -1).map(Number)),
          reference_scores: external ? rows.map((r) => Number(r.at(-2))) : null,
          y: rows.map((r) => +r.at(-1)!),
          size: Number(f.get("size")),
        },
        "Model registered",
      );
      if (r) location.hash = "Details/" + r.id;
    } catch (e) {
      msg((e as Error).message);
    }
  };
  const chip = (name: string, m: Model) => (
    <a className="secondary" href={"#" + name + "/" + m.id}>
      {name}
      <ArrowRight />
    </a>
  );
  const info = (items: Record<string, React.ReactNode>) => (
    <section className="info">
      {Object.entries(items).map(([k, v]) => (
        <div key={k}>
          {k}
          <strong>{v}</strong>
        </div>
      ))}
    </section>
  );
  const empty = (
    <Empty text="No complete window yet. Ingest predictions or run a simulation." />
  );
  let content: React.ReactNode;
  if (selected && !m)
    content = (
      <Empty
        text={
          page === "Simulation lab"
            ? "Seed sandbox models to run simulations."
            : "Register a model to get started."
        }
      />
    );
  else if (page === "Account")
    content = <Account user={user} refresh={refresh} />;
  else if (page === "Overview")
    content = (
      <>
        <details className="widgets">
          <summary>Customize widgets</summary>
          <div className="flex flex-wrap gap-5 py-3">
            {["Summary", "Charts", "Model list"].map((t) => (
              <label key={t}>
                <input
                  type="checkbox"
                  checked={!hidden.includes(t)}
                  onChange={() => {
                    const next = hidden.includes(t)
                      ? hidden.filter((x) => x !== t)
                      : [...hidden, t];
                    hide(next);
                    localStorage.setItem("dw-widgets", JSON.stringify(next));
                  }}
                />
                {t}
              </label>
            ))}
          </div>
        </details>
        <div
          className="kpis"
          style={hidden.includes("Summary") ? { display: "none" } : {}}
        >
          {[
            "Active models",
            "Predictions",
            "Drifting models",
            "Open alerts",
          ].map((t, i) => {
            let Icon = [Box, Radio, TriangleAlert, Bell][i];
            return (
              <a
                className={"stat c" + i}
                key={i}
                href={"#" + ["Models", "Reports", "Data drift", "Alerts"][i]}
                title={
                  [
                    "Registered models · sparkline shows healthy count",
                    "Predictions in completed windows",
                    "Models above PSI or KS thresholds",
                    "Unresolved incidents",
                  ][i]
                }
              >
                <span>
                  <Icon />
                  {t}
                </span>
                <strong>{totals[i]}</strong>
                <Spark data={sparks[i]} />
              </a>
            );
          })}
        </div>
        <div
          className="graphs"
          style={hidden.includes("Charts") ? { display: "none" } : {}}
        >
          <Chart points={points} />
          <Health models={models} />
        </div>
        {!hidden.includes("Model list") && (
          <Models models={models.slice(0, 6)} now={state.now} />
        )}
      </>
    );
  else if (page === "Models")
    content = <Models full models={matches} now={state.now} />;
  else if (page === "Details" && m)
    content = (
      <>
        {info({
          Version: "v" + m.current_v,
          Type: m.kind,
          Algorithm: m.external ? "External" : m.algorithm,
          "Error drift":
            Object.keys(s?.detectors || {}).join(", ") || "No signal",
          Predictions: m.volume.toLocaleString(),
          "Without labels": m.waiting,
          Status: <Badge s={s?.status || "Collecting"} />,
        })}
        <div className="row">
          {["Data drift", "Performance", "Data quality", "Settings"].map(
            (n) => (
              <React.Fragment key={n}>{chip(n, m)}</React.Fragment>
            ),
          )}
        </div>
        <Chart
          points={timeline.map((r) => ({ at: r.at, a: r.data, b: r.pred }))}
        />
        <section>
          <div className="sectiontitle">
            <h2>Version history</h2>
          </div>
          <Table headers={["Version", "Created", "Baseline", "Release"]}>
            {versions
              .filter((v) => v.model === m.id)
              .map((v) => (
                <tr key={v.v}>
                  <td>
                    v{v.v}
                    {v.dataset && (
                      <details>
                        <summary>Experiment</summary>
                        <p title={v.dataset}>
                          Dataset {v.dataset.slice(0, 12)}
                        </p>
                        {v.params && (
                          <p>
                            {JSON.stringify(v.params)} ? Validation MSE{" "}
                            {fmt(v.validation_mse ?? null)}
                          </p>
                        )}
                        {v.shap && (
                          <>
                            <strong>Mean absolute SHAP</strong>
                            {m.features.map((f, i) => (
                              <p key={f}>
                                {f} {fmt(v.shap![i])}
                              </p>
                            ))}
                          </>
                        )}
                      </details>
                    )}
                  </td>
                  <td>{stamp(v.created)}</td>
                  <td>{perf(v.baseline)}</td>
                  <td>
                    {m.current_v === v.v ? (
                      "Serving"
                    ) : can("release") &&
                      v.v < m.current_v &&
                      (v.v === 1 ||
                        requests.some(
                          (q) =>
                            q.model === m.id &&
                            q.candidate === v.v &&
                            q.state === "Deployed",
                        )) ? (
                      <button
                        onClick={() =>
                          decide(
                            "models/" + m.id + "/rollback/" + v.v,
                            "Restore version " + v.v + "?",
                          )
                        }
                      >
                        Rollback
                      </button>
                    ) : (
                      "Inactive"
                    )}
                  </td>
                </tr>
              ))}
          </Table>
        </section>
      </>
    );
  else if (page === "Data drift" && m)
    content = s ? (
      <>
        {info({
          "Data PSI": fmt(s.data),
          "Prediction PSI": fmt(s.pred),
          "Mean output": fmt(s.mean_score),
          "KS flags": s.ks_hits.length,
        })}
        <Features
          key={m.id}
          fields={{ ...s.fields, "Prediction output": s.output }}
        />
      </>
    ) : (
      empty
    );
  else if (page === "Performance" && m) {
    let metric = m.kind === "classification" ? "F1" : "MAE";
    content = s ? (
      <>
        {info({
          "Matched labels": fmt(s.coverage * 100, 1) + "%",
          Reference: perf(m.baseline),
          Latest: perf(s.metrics),
          Loss:
            s.loss == null
              ? "Pending"
              : fmt(100 * s.loss, 1) + (metric === "F1" ? " pp" : "%"),
        })}
        <Chart
          title={metric + " by window"}
          labels={["Observed", "Baseline"]}
          points={timeline
            .filter((r) => r.metrics[metric] != null)
            .map((r) => ({
              at: r.at,
              a: r.metrics[metric]!,
              b: m.baseline[metric]!,
            }))}
        />
        <section>
          <div className="sectiontitle">
            <h2>Performance breakdown</h2>
          </div>
          <Compare a={m.baseline} b={s.metrics} />
        </section>
      </>
    ) : (
      empty
    );
  } else if (page === "Data quality" && m)
    content = s ? (
      <>
        {info({
          "Window size": s.n,
          "Missing values": s.missing,
          "Label coverage": fmt(s.coverage * 100, 1) + "%",
          "All pending labels": m.waiting,
        })}
        <section>
          <Table
            headers={[
              "Feature",
              "Missing",
              "Outside reference range",
              "Completeness",
            ]}
          >
            {Object.entries(s.fields).map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                <td>{v.missing}</td>
                <td>{v.outside}</td>
                <td>{fmt((1 - v.missing / s.n) * 100, 1)}%</td>
              </tr>
            ))}
          </Table>
        </section>
      </>
    ) : (
      empty
    );
  else if (page === "Alerts") {
    let rows = alerts.filter(
      (a) =>
        alertFilter === "All" ||
        (alertFilter === "Active"
          ? a.state !== "Resolved"
          : a.state === "Resolved"),
    );
    content = (
      <section>
        <div className="sectiontitle">
          <h2>Incidents</h2>
          <select
            aria-label="Filter"
            value={alertFilter}
            onChange={(e) => filter(e.target.value)}
          >
            {["Active", "Resolved", "All"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </div>
        {rows.length ? (
          <Table
            headers={[
              "Model",
              "Signal",
              "Severity",
              "Opened",
              "State",
              "Actions",
            ]}
          >
            {rows.map((a) => (
              <tr key={a.id}>
                <td>
                  <a href={"#Details/" + a.model}>{byId(a.model)?.name}</a>
                </td>
                <td>
                  {a.reason}
                  <small className="note">{a.note}</small>
                </td>
                <td>
                  <Badge s={a.severity} />
                </td>
                <td>{stamp(a.at)}</td>
                <td>{a.state}</td>
                <td>
                  <div className="row">
                    {can("incident") && a.state !== "Resolved" && (
                      <>
                        {a.state === "Open" && (
                          <button
                            className="secondary"
                            onClick={() =>
                              act("alerts/" + a.id, { state: "Acknowledged" })
                            }
                          >
                            Acknowledge
                          </button>
                        )}
                        <button
                          onClick={() => {
                            let note = prompt("Resolution note");
                            if (note != null)
                              act("alerts/" + a.id, {
                                state: "Resolved",
                                note,
                              });
                          }}
                        >
                          Resolve
                        </button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <Empty text="No matching incidents" />
        )}
      </section>
    );
  } else if (page === "Retraining")
    content = requests.length ? (
      requests.map((q) => (
        <section key={q.id}>
          <div className="sectiontitle">
            <h2>
              {byId(q.model)?.name} · v{q.v}{" "}
              {q.candidate && " → v" + q.candidate}
            </h2>
            <Badge s={q.state} />
          </div>
          <p className="pad">
            Request #{q.id} · {stamp(q.at)} · Two consecutive windows exceeded
            the loss threshold.
          </p>
          {q.review &&
            (q.review.error ? (
              <p className="pad">{q.review.error}</p>
            ) : (
              <>
                <Compare
                  a={q.review.champion}
                  b={q.review.challenger}
                  labels={["Champion", "Candidate"]}
                />
                <p className="pad">
                  {q.review.train} training rows · {q.review.holdout} held out
                </p>
              </>
            ))}
          <div className="row pad">
            {chip("Performance", byId(q.model))}
            {can("release") &&
              q.state === "Ready" &&
              !byId(q.model).external && (
                <>
                  <span>
                    {state.trials
                      .filter((t) => t.model === q.model)
                      .map((t) =>
                        t.traffic
                          ? "Canary " + t.traffic + "%"
                          : "Shadow active",
                      )}
                  </span>
                  <button
                    className="secondary"
                    onClick={() => act("trials/" + q.model, { traffic: 0 })}
                  >
                    Shadow
                  </button>
                  <button
                    className="secondary"
                    onClick={() => {
                      if (
                        confirm(
                          "Serve the candidate for 10% of keyed predictions?",
                        )
                      )
                        act("trials/" + q.model, { traffic: 10 });
                    }}
                  >
                    Canary 10%
                  </button>
                </>
              )}
            {can("review") &&
              (!state.trials.some((t) => t.model === q.model) ||
                can("release")) &&
              ["Pending", "Ready"].includes(q.state) && (
                <>
                  <button
                    className="secondary"
                    onClick={() =>
                      decide(
                        "requests/" + q.id + "/reject",
                        "Reject this request?",
                      )
                    }
                  >
                    Reject
                  </button>
                  {q.state === "Pending" ? (
                    <button
                      onClick={() =>
                        act(
                          "requests/" + q.id + "/approve",
                          {},
                          "Training queued",
                        )
                      }
                    >
                      <Check />
                      Approve training
                    </button>
                  ) : (
                    can("release") && (
                      <button
                        onClick={() =>
                          decide(
                            "requests/" + q.id + "/deploy",
                            "Activate the candidate for local predictions?",
                          )
                        }
                      >
                        Deploy candidate
                      </button>
                    )
                  )}
                </>
              )}
          </div>
        </section>
      ))
    ) : (
      <Empty text="No retraining requests yet" />
    );
  else if (page === "Simulation lab" && m)
    content = (
      <>
        <section className="form">
          <h2>Simulate a shift</h2>
          <p>
            Each window adds {m.window_size} synthetic predictions to this
            sandbox model. Run combined drift at intensity 1 to reverse the
            original relationship and shift activity. The worker releases labels
            after the delay.
          </p>
          <form
            key={m.id}
            onSubmit={(ev) => {
              ev.preventDefault();
              let f = new FormData(ev.currentTarget);
              act(
                "models/" + m.id + "/simulate",
                {
                  scenario: f.get("scenario"),
                  intensity: +value(f, "intensity"),
                  windows: +value(f, "windows"),
                  delay: +value(f, "delay"),
                },
                "Simulation recorded. Monitoring labels.",
              );
            }}
          >
            <div className="fields">
              <label>
                Scenario
                <select name="scenario">
                  {Object.entries({
                    combined: "Data + concept shift",
                    concept: "Concept shift",
                    data: "Data shift",
                    gradual: "Gradual shift",
                    missing: "Missing features",
                    stable: "Original distribution",
                  }).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Intensity
                <input
                  name="intensity"
                  type="number"
                  min={0}
                  max={2}
                  step=".05"
                  defaultValue="1"
                  required
                />
              </label>
              <label>
                Windows
                <input
                  type="number"
                  min={1}
                  max={5}
                  defaultValue={2}
                  name="windows"
                  required
                />
              </label>
              <label>
                Label delay (seconds)
                <input
                  type="number"
                  name="delay"
                  min={0}
                  max={300}
                  defaultValue={10}
                  required
                />
              </label>
            </div>
            <div className="row">
              <button disabled={!can("simulate") || busy}>
                <Play />
                Run simulation
              </button>
              {chip("Performance", m)}
              <a href="#Retraining">
                Review requests <ArrowRight />
              </a>
            </div>
          </form>
        </section>
        {info({
          "Latest status": s?.status || "Collecting",
          "Awaiting labels": m.waiting,
          "Latest score": perf(s?.metrics),
          "Last check": stamp(m.at),
        })}
        <Chart
          points={timeline
            .slice(-28)
            .map((r) => ({ at: r.at, a: r.data, b: r.pred }))}
        />
      </>
    );
  else if (page === "Reports")
    content = (
      <section>
        <div className="row pad">
          <select
            aria-label="Filter models"
            value={modelFilter}
            onChange={(e) => selectModel(+e.target.value)}
          >
            <option value="0">All models</option>
            {models.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter status"
            value={statusFilter}
            onChange={(e) => selectStatus(e.target.value)}
          >
            <option value="">All statuses</option>
            {["Healthy", "Warning", "Critical"].map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </div>
        <div className="sectiontitle">
          <h2>{hist.length} monitoring windows</h2>
          <button onClick={() => exportPdf(hist).catch((e) => msg(e.message))}>
            Export PDF
          </button>
          <button
            onClick={() =>
              download(
                "driftwatch.csv",
                [
                  "timestamp,model_id,version,status,data_psi,prediction_psi,coverage,F1,MAE",
                  ...hist.map((r) =>
                    [
                      r.at,
                      r.model,
                      r.v,
                      r.status,
                      r.data,
                      r.pred,
                      r.coverage,
                      r.metrics.F1,
                      r.metrics.MAE,
                    ].join(","),
                  ),
                ].join("\n"),
              )
            }
          >
            <Download />
            Export CSV
          </button>
        </div>
        <Table
          headers={[
            "Time",
            "Model",
            "Status",
            "Data PSI",
            "Prediction PSI",
            "Performance",
          ]}
        >
          {hist
            .slice(-100)
            .reverse()
            .map((r, i) => (
              <tr key={i}>
                <td>{stamp(r.at)}</td>
                <td>
                  {byId(r.model)?.name} v{r.v}
                </td>
                <td>
                  <Badge s={r.status} />
                </td>
                <td>{fmt(r.data)}</td>
                <td>{fmt(r.pred)}</td>
                <td>{perf(r.metrics)}</td>
              </tr>
            ))}
        </Table>
      </section>
    );
  else if (page === "Integrations" && m)
    content = (
      <>
        <section className="form">
          <h2>Model API</h2>
          <p>
            Use a model key as a bearer token. Copy it now. Only the prefix
            remains visible after navigation.
          </p>
          <code>/api/models/{m.id}/events</code>
          <p>
            Numeric features · {m.features.join(", ")} ·{" "}
            {m.external
              ? "Send a score with every event"
              : "Scored by the local model"}
          </p>
          <div className="row">
            {can("keys") && (
              <form
                className="flex flex-wrap items-end gap-3"
                key={m.id}
                onSubmit={async (e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget),
                    scope = f.get("scope");
                  const r = await act(
                    "models/" + m.id + "/key",
                    {
                      scopes:
                        scope === "all"
                          ? ["predict", "events", "labels"]
                          : [scope],
                      days: Number(f.get("days")) || null,
                    },
                    "Key created",
                  );
                  if (r) key(r.key);
                }}
              >
                <label>
                  Permissions
                  <select name="scope">
                    <option value="all">All model operations</option>
                    <option value="predict">Predict only</option>
                    <option value="events">Ingest only</option>
                    <option value="labels">Label only</option>
                  </select>
                </label>
                <label>
                  Expires after
                  <select name="days">
                    <option value="30">30 days</option>
                    <option value="90">90 days</option>
                    <option value="365">1 year</option>
                    <option value="0">Never</option>
                  </select>
                </label>
                <button disabled={busy}>
                  <KeyRound />
                  Create key
                </button>
              </form>
            )}
            <a target="_blank" href="/docs">
              API documentation <ArrowRight />
            </a>
          </div>
          {secret && <code>{secret}</code>}
          {state.keys
            .filter((k) => k.model === m.id)
            .map((k) => (
              <div className="row" key={k.prefix}>
                {k.prefix}… · {stamp(k.created)}{" "}
                <span>{k.scopes.join(", ")}</span>
                <span>
                  {!k.expires
                    ? "No expiry"
                    : Date.parse(k.expires) <= Date.parse(state.now)
                      ? "Expired"
                      : "Expires " + stamp(k.expires)}
                </span>
                <span>
                  {k.last_used ? "Last used " + stamp(k.last_used) : "Unused"}
                </span>
                <button
                  className="secondary"
                  onClick={() =>
                    decide("keys/" + k.prefix + "/revoke", "Revoke this key?")
                  }
                >
                  Revoke
                </button>
              </div>
            ))}
        </section>
        {info({
          Webhook: state.webhook ? "Configured" : "Off",
          "MLflow tracking": state.tracking ? "Configured" : "Off",
          Prometheus: <a href="/metrics">Metrics</a>,
        })}
      </>
    );
  else if (page === "Team" && can("team"))
    content = (
      <section>
        <div className="sectiontitle">
          <h2>Workspace members</h2>
          <button onClick={() => show("Add member")}>
            <Plus />
            Add member
          </button>
        </div>
        <Table headers={["Name", "Email", "Role", "Access", ""]}>
          {state.users.map((u) => (
            <tr key={u.id}>
              <td>{u.name}</td>
              <td>{u.email}</td>
              <td>
                {user.id === u.id ? (
                  u.role
                ) : (
                  <select
                    aria-label={"Role for " + u.email}
                    disabled={busy}
                    value={u.role}
                    onChange={(e) => {
                      const role = e.target.value;
                      if (
                        confirm(
                          "Change " +
                            u.email +
                            " to " +
                            role +
                            " and sign them out?",
                        )
                      )
                        act("users/" + u.id + "/role", { role });
                    }}
                  >
                    {roles.map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                )}
              </td>
              <td>{u.active ? "Active" : "Disabled"}</td>
              <td>
                {u.id !== user.id && (
                  <button
                    className="secondary"
                    onClick={() =>
                      decide(
                        "users/" + u.id + "/toggle",
                        "Change access for " + u.email + "?",
                      )
                    }
                  >
                    {u.active ? "Disable" : "Enable"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </Table>
      </section>
    );
  else if (page === "Audit log" && can("audit"))
    content = (
      <section>
        <Table headers={["When", "Actor", "Action"]}>
          {state.audit.map((r) => (
            <tr key={r.id}>
              <td>{stamp(r.at)}</td>
              <td>{r.actor}</td>
              <td>{r.action}</td>
            </tr>
          ))}
        </Table>
      </section>
    );
  else if (page === "Settings" && m)
    content = (
      <section className="form">
        <h2>Alert thresholds</h2>
        <p>
          PSI uses the reference distribution. Performance loss is an absolute
          F1 drop or a relative increase in MAE. Two complete degraded windows
          with at least 80% labels trigger review.
        </p>
        <form
          key={m.id}
          onSubmit={(ev) => {
            ev.preventDefault();
            let f = new FormData(ev.currentTarget);
            act("models/" + m.id + "/policy", {
              warn: +value(f, "warn"),
              critical: +value(f, "critical"),
              loss: +value(f, "loss"),
            });
          }}
        >
          <div className="fields">
            {(["warn", "critical", "loss"] as const).map((k) => (
              <label key={k}>
                {
                  {
                    warn: "Warning PSI",
                    critical: "Critical PSI",
                    loss: "Performance loss",
                  }[k]
                }
                <input
                  name={k}
                  type="number"
                  step=".001"
                  min=".001"
                  max={k === "loss" ? 1 : 10}
                  defaultValue={m[k]}
                  required
                />
              </label>
            ))}
          </div>
          <button disabled={!can("policy")}>
            <SlidersHorizontal />
            Save thresholds
          </button>
        </form>
      </section>
    );
  else content = <Empty text="Administrator access required" />;
  let index = -1;
  return (
    <div className={"shell " + (open ? "expanded" : "")}>
      {open && <div className="shade" onClick={() => menu(false)} />}
      <aside className="sidebar">
        <a href="#Overview">
          <Logo />
        </a>
        <nav>
          {nav.map(([name, links]) => (
            <div key={name}>
              <h4>{name}</h4>
              {links.map((n) => {
                let I = icons[++index];
                return (n === "Team" && !can("team")) ||
                  (n === "Audit log" && !can("audit")) ? null : (
                  <a
                    key={n}
                    className={
                      page === n || (page === "Details" && n === "Models")
                        ? "active"
                        : ""
                    }
                    href={"#" + n}
                    onClick={() => menu(false)}
                  >
                    <I />
                    {n}
                    {n === "Alerts" && active.length > 0 && (
                      <b>{active.length}</b>
                    )}
                  </a>
                );
              })}
            </div>
          ))}
        </nav>
        <footer>
          <span>
            {user.name
              .split(" ")
              .map((t) => t[0])
              .slice(0, 2)
              .join("")}
          </span>
          <div>
            {user.name}
            <small>{user.role === "admin" ? "Administrator" : user.role}</small>
          </div>
          <button
            className="icon"
            title="Sign out"
            onClick={() => act("logout")}
          >
            <LogOut />
          </button>
        </footer>
      </aside>
      <main>
        <header>
          <button
            title="Menu"
            className="icon hamburger"
            onClick={() => menu(true)}
          >
            <Menu />
          </button>
          <div className="search">
            <Search />
            <input
              aria-label="Search models"
              placeholder="Search models…"
              value={search}
              onChange={(e) => find(e.target.value)}
            />
            {search && (
              <section>
                {matches.map((m) => (
                  <a
                    key={m.id}
                    onClick={() => find("")}
                    href={"#Details/" + m.id}
                  >
                    <Box />
                    {m.name}
                  </a>
                ))}
                {!matches.length && <p>No models found</p>}
              </section>
            )}
          </div>
          <span className={online ? "live" : "live red"}>
            <i />
            {online ? "Live" : "Offline"}
          </span>
          <button title="Refresh" className="icon refresh" onClick={refresh}>
            <RefreshCw />
          </button>
          <a href="#Alerts" className="icon bell" title="View alerts">
            <Bell />
            {active.length > 0 && <b />}
          </a>
          <button
            className="icon"
            title="Toggle theme"
            onClick={() => theme(!dark)}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </header>
        <article>
          <div className="pagehead">
            <div>
              <h1>{page === "Details" ? m?.name : page}</h1>
              <p>
                {page === "Details"
                  ? m?.demo
                    ? "Sandbox model"
                    : "Registered model"
                  : captions[page]}
              </p>
            </div>
            <div className="row">
              {selected && m && (
                <select
                  aria-label="Select model"
                  value={m.id}
                  onChange={(e) =>
                    (location.hash = page + "/" + e.target.value)
                  }
                >
                  {options.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              )}
              {["Overview", "Reports", "Details", "Performance"].includes(
                page,
              ) && (
                <label className="range">
                  <CalendarDays />
                  <select
                    aria-label="Date range"
                    value={days}
                    onChange={(e) => period(+e.target.value)}
                  >
                    {[1, 7, 30].map((n) => (
                      <option value={n} key={n}>
                        {n === 1 ? "Last 24 hours" : "Last " + n + " days"}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </label>
              )}
              {can("register") && ["Overview", "Models"].includes(page) && (
                <button onClick={() => show("Add model")}>
                  <Plus />
                  Add model
                </button>
              )}
            </div>
          </div>
          {content}
        </article>
      </main>
      {modal && (
        <div className="overlay">
          <section
            role="dialog"
            aria-modal="true"
            aria-label={modal}
            className="form"
          >
            <div className="row">
              <h2>{modal}</h2>
              <button className="icon" title="Close" onClick={() => show("")}>
                <X />
              </button>
            </div>
            <form
              onSubmit={(ev) => {
                ev.preventDefault();
                let f = new FormData(ev.currentTarget);
                if (modal === "Add model") add(f);
                else act("users", Object.fromEntries(f));
              }}
            >
              <label>
                Name
                <input required name="name" minLength={2} />
              </label>
              {modal === "Add model" ? (
                <>
                  <label>
                    Task
                    <select name="kind">
                      <option value="classification">
                        Binary classification
                      </option>
                      <option value="regression">Regression</option>
                    </select>
                  </label>
                  <label>
                    Training algorithm
                    <select name="algorithm">
                      <option value="linear">Linear</option>
                      <option value="forest">Random Forest</option>
                      <option value="xgboost">XGBoost</option>
                      <option value="lightgbm">LightGBM</option>
                    </select>
                  </label>
                  <label>
                    Categorical columns (numeric codes)
                    <input name="categorical" placeholder="region, tier" />
                  </label>
                  <label>
                    Reference CSV
                    <input type="file" name="csv" accept=".csv" required />
                  </label>
                  <p>
                    500–20,000 numeric rows. Use feature names in the header and
                    label as the final column. The last 25% is held out for
                    baseline evaluation.
                  </p>
                  <label style={{ flexDirection: "row", alignItems: "center" }}>
                    <input
                      name="external"
                      type="checkbox"
                      style={{ width: 17, height: 17 }}
                    />
                    External predictions (CSV ends with score,label)
                  </label>
                  <label>
                    Rows per monitoring window
                    <input
                      name="size"
                      type="number"
                      min={100}
                      max={5000}
                      defaultValue={500}
                      required
                    />
                  </label>
                </>
              ) : (
                <>
                  <label>
                    Email
                    <input name="email" type="email" required />
                  </label>
                  <label>
                    Password
                    <input
                      name="password"
                      type="password"
                      minLength={12}
                      required
                    />
                  </label>
                  <label>
                    Role
                    <select name="role">
                      {roles.map((r) => (
                        <option key={r}>{r}</option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <button disabled={busy}>{modal}</button>
            </form>
          </section>
        </div>
      )}
      {toast && (
        <div className="toast" role="status" onClick={() => msg("")}>
          {toast}
          <X size={14} />
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

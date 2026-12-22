import React, { useEffect, useState } from "react";
import { api, Person, Run } from "./shared";

export function Account({
  user,
  refresh,
}: {
  user: Person;
  refresh: () => void;
}) {
  const [rows, set] = useState<
    { id: number; started: string; current: boolean }[]
  >([]);
  const [secret, show] = useState("");
  const [message, report] = useState("");
  const load = () =>
    api("sessions")
      .then(set)
      .catch((e) => report(e.message));
  useEffect(() => {
    load();
  }, []);
  async function send(path: string, data: unknown = {}) {
    try {
      const r = await api(path, data);
      show(r.secret || "");
      report(
        path === "verification"
          ? "Check your inbox for the verification code."
          : "Saved.",
      );
      load();
      refresh();
    } catch (e) {
      report((e as Error).message);
    }
  }
  function form(path: string, field: string, label: string) {
    return (
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          send(path, Object.fromEntries(new FormData(e.currentTarget)));
          e.currentTarget.reset();
        }}
      >
        <label>
          {label}
          <input
            required
            type={field === "password" ? "password" : "text"}
            name={field}
          />
        </label>
        <button>Confirm</button>
      </form>
    );
  }
  return (
    <div className="grid gap-5">
      <section className="pad">
        <h2>Account protection</h2>
        <p role="status">{message}</p>
        {user.verified ? (
          <p>Email verified</p>
        ) : (
          <>
            <button onClick={() => send("verification")}>
              Send verification email
            </button>
            {form("verify", "token", "Email code")}
          </>
        )}
        <h3>Authenticator app</h3>
        {user.mfa ? (
          <p>Two-factor authentication enabled</p>
        ) : secret ? (
          <>
            <p>
              Save this key in your authenticator before confirming. You will
              need the app for every sign-in.
            </p>
            <code className="break-all">{secret}</code>
            {form("mfa/confirm", "code", "Six-digit code")}
          </>
        ) : (
          form("mfa/start", "password", "Enter your password to enroll")
        )}
      </section>
      <section className="pad">
        <h2>Active sessions</h2>
        {rows.map((r) => (
          <div
            key={r.id}
            className="flex flex-wrap items-center justify-between gap-3 py-3"
          >
            <span>{new Date(r.started).toLocaleString()}</span>
            {r.current ? (
              "This device"
            ) : (
              <button
                className="secondary"
                onClick={() => send("sessions/" + r.id + "/revoke")}
              >
                Revoke
              </button>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}

export async function exportPdf(rows: Run[]) {
  const [{ jsPDF }, { autoTable }] = await Promise.all([
    import("jspdf"),
    import("jspdf-autotable"),
  ]);
  const doc = new jsPDF({ orientation: "landscape" });
  doc.setFontSize(19).text("DriftWatch   /   Monitoring report", 14, 18);
  doc
    .setFontSize(10)
    .text(rows.length + " windows   |   " + new Date().toISOString(), 14, 26);
  autoTable(doc, {
    startY: 32,
    headStyles: { fillColor: [0, 122, 104] },
    head: [
      [
        "Time",
        "Model ID",
        "Version",
        "Status",
        "Data PSI",
        "Output PSI",
        "Coverage",
        "F1",
        "MAE",
      ],
    ],
    body: rows.map((r) => [
      r.at,
      r.model,
      r.v,
      r.status,
      r.data.toFixed(4),
      r.pred.toFixed(4),
      (100 * r.coverage).toFixed(1) + "%",
      r.metrics.F1?.toFixed(4) ?? "-",
      r.metrics.MAE?.toFixed(4) ?? "-",
    ]),
  });
  doc.save("driftwatch.pdf");
}

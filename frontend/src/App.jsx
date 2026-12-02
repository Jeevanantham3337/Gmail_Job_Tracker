import React, { useCallback, useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const API = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const fmt = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "");
const Badge = ({ s }) => (s ? <span className={`badge ${s}`}>{s}</span> : null);

export default function App() {
  const [data, setData] = useState(null);
  const [sync, setSync] = useState({ running: false, message: "", stats: null, error: null });
  const [auto, setAuto] = useState(false);
  const [minutes, setMinutes] = useState(15);
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState("");
  const poll = useRef(null);

  const load = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/dashboard`);
      if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
      setData(await r.json());
      setLoadError("");
    } catch (e) {
      setLoadError(String(e.message || e));
    }
  }, []);

  const pollStatus = useCallback(async () => {
    const s = await (await fetch(`${API}/api/sync/status`)).json();
    setSync(s);
    if (s.running) {
      poll.current = setTimeout(pollStatus, 1500);
    } else {
      load();
    }
  }, [load]);

  const startSync = useCallback(async () => {
    clearTimeout(poll.current);
    try {
      const s = await (await fetch(`${API}/api/sync`, { method: "POST" })).json();
      setSync(s);
      pollStatus();
    } catch (e) {
      setSync((p) => ({ ...p, error: String(e.message || e) }));
    }
  }, [pollStatus]);

  useEffect(() => {
    load();
    startSync();
    return () => clearTimeout(poll.current);
  }, [load, startSync]);

  useEffect(() => {
    if (!auto) return;
    const id = setInterval(startSync, Math.max(5, minutes) * 60_000);
    return () => clearInterval(id);
  }, [auto, minutes, startSync]);

  const apps = (data?.applications || []).filter(
    (a) =>
      (!statusFilter || a.status === statusFilter) &&
      (!query || `${a.company} ${a.role}`.toLowerCase().includes(query.toLowerCase()))
  );
  const waiting = (data?.applications || []).filter((a) => a.waiting);
  const asked = (data?.applications || []).filter((a) => a.status === "Follow-up needed");
  const k = data?.kpis;

  return (
    <div className="wrap">
      <header>
        <h1>📬 Job Email Tracker</h1>
        <div className="controls">
          <label>
            <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Auto-refresh every{" "}
            <input type="number" min={5} max={120} value={minutes} style={{ width: 60 }} onChange={(e) => setMinutes(+e.target.value)} /> min
          </label>
          <button onClick={startSync} disabled={sync.running}>
            {sync.running ? "Syncing..." : "🔄 Sync now"}
          </button>
        </div>
      </header>

      {sync.running && <div className="muted" style={{ marginTop: 8 }}>{sync.message}</div>}
      {!sync.running && sync.stats && (
        <div className="muted" style={{ marginTop: 8 }}>
          Last sync: scanned {sync.stats.scanned}, new {sync.stats.new}, analysed {sync.stats.analyzed}, filtered out{" "}
          {sync.stats.skipped_filter}, deferred {sync.stats.deferred}, errors {sync.stats.errors}
        </div>
      )}
      {sync.error && <div className="err">Sync: {sync.error}</div>}
      {loadError && <div className="err">{loadError}</div>}

      {data && (
        <>
          <div className="kpis">
            {[
              ["Applications", k.applications],
              ["Interviews", k.interviews],
              ["Offers", k.offers],
              ["Rejected", k.rejected],
              [`Waiting > ${data.followup_days}d`, k.waiting],
            ].map(([l, v]) => (
              <div className="card kpi" key={l} style={{ marginTop: 0 }}>
                <div className="v">{v}</div>
                <div className="l">{l}</div>
              </div>
            ))}
          </div>

          <div className="grid2">
            <div className="card">
              <h2>Status funnel</h2>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.funnel} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="stage" width={100} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#2563eb" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h2>Applications over time (per week)</h2>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.weekly}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="week" />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#16a34a" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <h2>🔔 Needs follow-up</h2>
            {waiting.length === 0 && asked.length === 0 ? (
              <div className="muted">Nothing waiting.</div>
            ) : (
              <table>
                <thead><tr><th>Company</th><th>Role</th><th>Status</th><th>Days since</th><th>Why</th></tr></thead>
                <tbody>
                  {[...asked, ...waiting].map((a, i) => (
                    <tr key={i}>
                      <td>{a.company}</td><td>{a.role}</td><td><Badge s={a.status} /></td><td>{a.days_since}</td>
                      <td>{a.status === "Follow-up needed" ? a.summary || "They asked for a reply" : `No reply in ${a.days_since} days`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="card">
            <h2>Companies</h2>
            <div className="controls" style={{ marginBottom: 12 }}>
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">All statuses</option>
                {data.statuses.map((s) => <option key={s}>{s}</option>)}
              </select>
              <input placeholder="Search company / role" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <table>
              <thead><tr><th>Company</th><th>Role</th><th>Status</th><th>Last email</th><th>Emails</th><th>Summary</th></tr></thead>
              <tbody>
                {apps.map((a, i) => (
                  <tr key={i}>
                    <td>{a.company}</td><td>{a.role}</td><td><Badge s={a.status} /></td>
                    <td>{fmt(a.last_email)}</td><td>{a.emails}</td><td>{a.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {apps.length === 0 && <div className="muted">No matches.</div>}
          </div>

          <details className="card">
            <summary>All analysed emails ({data.emails.length})</summary>
            <table>
              <thead><tr><th>Date</th><th>Company</th><th>Status</th><th>Subject</th><th>From</th></tr></thead>
              <tbody>
                {data.emails.map((e, i) => (
                  <tr key={i}><td>{fmt(e.received_at)}</td><td>{e.company}</td><td><Badge s={e.status} /></td><td>{e.subject}</td><td>{e.sender}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
      {!data && !loadError && <div className="muted" style={{ marginTop: 16 }}>Loading...</div>}
    </div>
  );
}

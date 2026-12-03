import React, { useCallback, useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const API = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const fmt = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "");
const Badge = ({ s }) => (s ? <span className={`badge ${s}`}>{s}</span> : null);

function useIsMobile(max = 640) {
  const get = () => typeof window !== "undefined" && window.matchMedia(`(max-width: ${max}px)`).matches;
  const [m, setM] = useState(get);
  useEffect(() => {
    const mq = window.matchMedia(`(max-width: ${max}px)`);
    const h = () => setM(mq.matches);
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, [max]);
  return m;
}

export default function App() {
  const [data, setData] = useState(null);
  const [sync, setSync] = useState({ running: false, message: "", stats: null, error: null });
  const [auto, setAuto] = useState(false);
  const [minutes, setMinutes] = useState(15);
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState("");
  const poll = useRef(null);
  const isMobile = useIsMobile();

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
      <header className="hero">
        <div className="hero-inner">
          <div>
            <h1>📬 Job Email Tracker</h1>
            <p className="sub">Your applications, read straight from your inbox</p>
          </div>
          <div className="controls">
            <label className="auto">
              <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Auto-refresh
              <input type="number" min={5} max={120} value={minutes} onChange={(e) => setMinutes(+e.target.value)} /> min
            </label>
            <button onClick={startSync} disabled={sync.running}>
              {sync.running ? "Syncing..." : "🔄 Sync now"}
            </button>
          </div>
        </div>
      </header>

      <div className="pull">
      {sync.running && <div className="status-line muted">⏳ {sync.message}</div>}
      {!sync.running && sync.stats && (
        <div className="status-line muted">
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
              ["📨", "Applications", k.applications, "#4f46e5"],
              ["🎤", "Interviews", k.interviews, "#16a34a"],
              ["🎉", "Offers", k.offers, "#0d9488"],
              ["❌", "Rejected", k.rejected, "#dc2626"],
              ["⏳", `Waiting > ${data.followup_days}d`, k.waiting, "#d97706"],
            ].map(([ico, l, v, c]) => (
              <div className="card kpi" key={l} style={{ "--accent": c }}>
                <div className="ico">{ico}</div>
                <div className="v">{v}</div>
                <div className="l">{l}</div>
              </div>
            ))}
          </div>

          <div className="grid2">
            <div className="card">
              <h2>Status funnel</h2>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.funnel} layout="vertical" margin={{ left: isMobile ? 0 : 20, right: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#9ca3af55" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
                  <YAxis type="category" dataKey="stage" width={isMobile ? 78 : 100} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#8b5cf6" radius={[0, 8, 8, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h2>Applications over time (per week)</h2>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.weekly} margin={{ right: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#9ca3af55" />
                  <XAxis dataKey="week" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} width={30} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#06b6d4" radius={[8, 8, 0, 0]} />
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
                      <td data-label="Company" className="strong">{a.company}</td>
                      <td data-label="Role">{a.role}</td>
                      <td data-label="Status"><Badge s={a.status} /></td>
                      <td data-label="Days">{a.days_since}</td>
                      <td data-label="Why">{a.status === "Follow-up needed" ? a.summary || "They asked for a reply" : `No reply in ${a.days_since} days`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="card">
            <h2>Companies</h2>
            <div className="toolbar">
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">All statuses</option>
                {data.statuses.map((s) => <option key={s}>{s}</option>)}
              </select>
              <input placeholder="🔍 Search company / role" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <table>
              <thead><tr><th>Company</th><th>Role</th><th>Status</th><th>Last email</th><th>Emails</th><th>Summary</th></tr></thead>
              <tbody>
                {apps.map((a, i) => (
                  <tr key={i}>
                    <td data-label="Company" className="strong">{a.company}</td>
                    <td data-label="Role">{a.role}</td>
                    <td data-label="Status"><Badge s={a.status} /></td>
                    <td data-label="Last email">{fmt(a.last_email)}</td>
                    <td data-label="Emails">{a.emails}</td>
                    <td data-label="Summary">{a.summary}</td>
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
                  <tr key={i}>
                    <td data-label="Date">{fmt(e.received_at)}</td>
                    <td data-label="Company" className="strong">{e.company}</td>
                    <td data-label="Status"><Badge s={e.status} /></td>
                    <td data-label="Subject">{e.subject}</td>
                    <td data-label="From">{e.sender}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
      {!data && !loadError && <div className="status-line muted">Loading...</div>}
      </div>
    </div>
  );
}

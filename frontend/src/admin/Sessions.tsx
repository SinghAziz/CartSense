import { useCallback, useEffect, useState } from "react";
import { money } from "../api";
import {
  StaffError,
  staffGet,
  type StaffSessionDetail,
  type StaffSessionRow,
} from "./staffApi";

export default function Sessions({ storeFilter }: { storeFilter: string }) {
  const [rows, setRows] = useState<StaffSessionRow[]>([]);
  const [detail, setDetail] = useState<StaffSessionDetail | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const query = storeFilter ? `?store=${encodeURIComponent(storeFilter)}` : "";

  const load = useCallback(async () => {
    try {
      const body = await staffGet<{ sessions: StaffSessionRow[] }>(
        `/api/staff/sessions${query}`,
      );
      setRows(body.sessions);
      setError("");
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    setDetail(null);
    void load();
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [load]);

  const open = async (sessionId: string) => {
    try {
      setDetail(
        await staffGet<StaffSessionDetail>(`/api/staff/sessions/${sessionId}`),
      );
      setError("");
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    }
  };

  if (detail) {
    return (
      <section className="card">
        <div className="row spread">
          <h2>Session {detail.session.session_id}</h2>
          <button className="ghost" onClick={() => setDetail(null)}>
            Back to sessions
          </button>
        </div>
        <p className="muted small">
          {detail.session.store} · {detail.session.status} · started{" "}
          {new Date(detail.session.started_at).toLocaleString()}
          {detail.session.closed_at
            ? ` · closed ${new Date(detail.session.closed_at).toLocaleString()}`
            : ""}
        </p>
        <p>
          Bill: <strong>{money(detail.bill.total_paise)}</strong>{" "}
          {detail.bill.currency} ({detail.bill.status}) · payment{" "}
          {detail.payment_status.toLowerCase()} (placeholder gateway)
        </p>

        <h3>Events</h3>
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Type</th>
              <th>State</th>
              <th>SKU</th>
              <th>Camera claimed</th>
              <th>Score</th>
            </tr>
          </thead>
          <tbody>
            {detail.events.map((event) => (
              <tr key={event.event_id}>
                <td>{new Date(event.created_at).toLocaleTimeString()}</td>
                <td>{event.event_type}</td>
                <td>{event.state}</td>
                <td>{event.sku_code ?? "—"}</td>
                <td>
                  {event.original_sku_code ?? "—"}
                  <span className="muted small">
                    {" "}
                    {event.detector_label || ""}
                  </span>
                </td>
                <td className="num">
                  {event.detector_score == null
                    ? "—"
                    : event.detector_score.toFixed(2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {detail.events.some((event) => event.exception) && (
          <p className="muted small">
            An exception row records the answer a person gave; the camera’s
            original claim stays in “Camera claimed”.
          </p>
        )}

        <h3>Audit trail</h3>
        <ul className="plain">
          {detail.audit.map((entry, index) => (
            <li key={`${entry.created_at}-${index}`}>
              {new Date(entry.created_at).toLocaleTimeString()} ·{" "}
              <strong>{entry.action}</strong>
              {Object.keys(entry.detail).length > 0
                ? ` · ${JSON.stringify(entry.detail)}`
                : ""}
            </li>
          ))}
        </ul>
      </section>
    );
  }

  return (
    <section className="card">
      <div className="row spread">
        <h2>Sessions</h2>
        <a className="button" href={`/api/staff/reports/sessions.csv${query}`}>
          Download CSV
        </a>
      </div>
      {error && <p className="bad banner">{error}</p>}
      {loading ? (
        <p className="muted">Loading sessions…</p>
      ) : rows.length === 0 ? (
        <p className="muted">No sessions yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Session</th>
              <th>Store</th>
              <th>Status</th>
              <th>Started</th>
              <th className="num">Total</th>
              <th className="num">Exceptions</th>
              <th>Payment (fake)</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.session_id}>
                <td>{row.session_id}</td>
                <td>{row.store}</td>
                <td>{row.status}</td>
                <td>{new Date(row.started_at).toLocaleString()}</td>
                <td className="num">{money(row.total_paise)}</td>
                <td className="num">{row.exception_count}</td>
                <td>{row.payment_status}</td>
                <td>
                  <button className="ghost" onClick={() => void open(row.session_id)}>
                    Open
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

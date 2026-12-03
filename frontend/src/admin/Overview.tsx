import { useCallback, useEffect, useState } from "react";
import { StaffError, staffGet, type StaffOverview } from "./staffApi";

export default function Overview({ storeFilter }: { storeFilter: string }) {
  const [data, setData] = useState<StaffOverview | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const query = storeFilter ? `?store=${encodeURIComponent(storeFilter)}` : "";
    try {
      setData(await staffGet<StaffOverview>(`/api/staff/overview${query}`));
      setError("");
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    }
  }, [storeFilter]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [load]);

  if (error) return <p className="bad banner">{error}</p>;
  if (!data) return <p className="muted">Loading counts…</p>;

  return (
    <section className="card">
      <h2>Overview</h2>
      <div className="stats">
        <div className="stat">
          <strong>{data.open_sessions}</strong>
          <span>Open sessions</span>
        </div>
        <div className="stat">
          <strong>{data.open_exceptions}</strong>
          <span>Exceptions waiting</span>
        </div>
        <div className="stat">
          <strong>{data.closed_transactions}</strong>
          <span>Closed transactions</span>
        </div>
        <div className="stat">
          <strong>{data.closed_sessions}</strong>
          <span>Closed sessions</span>
        </div>
      </div>

      <h3>Where the camera struggles</h3>
      <p className="muted small">
        Unresolved identifications grouped by detector label. The active model
        is a generic COCO-80 detector: it can see “bottle” or “cup”, not a brand
        or a SKU. A barcode is the only SKU-level evidence, so these counts are
        not an accuracy rate.
      </p>
      {data.failures_by_label.length === 0 ? (
        <p className="muted">No unresolved identifications.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Detector label</th>
              <th className="num">Unresolved</th>
            </tr>
          </thead>
          <tbody>
            {data.failures_by_label.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td className="num">{row.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Recent</h3>
      {data.recent_failures.length === 0 ? (
        <p className="muted">Nothing waiting.</p>
      ) : (
        <ul className="plain">
          {data.recent_failures.map((row) => (
            <li key={row.id}>
              {new Date(row.created_at).toLocaleString()} · {row.store} ·{" "}
              {row.event_type} · {row.detector_label || "unknown label"} · score{" "}
              {row.detector_score == null ? "n/a" : row.detector_score.toFixed(2)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

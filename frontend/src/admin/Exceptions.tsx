import { useCallback, useEffect, useState } from "react";
import { money } from "../api";
import {
  StaffError,
  staffGet,
  staffSend,
  type StaffException,
  type StaffProduct,
} from "./staffApi";

type Props = {
  storeFilter: string;
  products: StaffProduct[];
  onChanged: () => void;
};

export default function Exceptions({ storeFilter, products, onChanged }: Props) {
  const [status, setStatus] = useState<"open" | "resolved">("open");
  const [items, setItems] = useState<StaffException[]>([]);
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [skus, setSkus] = useState<Record<number, string>>({});
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const query = new URLSearchParams({ status });
    if (storeFilter) query.set("store", storeFilter);
    try {
      const body = await staffGet<{ exceptions: StaffException[] }>(
        `/api/staff/exceptions?${query.toString()}`,
      );
      setItems(body.exceptions);
      setError("");
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    }
  }, [status, storeFilter]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [load]);

  const resolve = async (
    item: StaffException,
    action: "confirm" | "correct" | "reject",
    skuOverride = "",
  ) => {
    const reason = (reasons[item.id] ?? "").trim();
    if (!reason) {
      setError("A reason is required before resolving an exception.");
      return;
    }
    setBusyId(item.id);
    setError("");
    try {
      await staffSend(`/api/staff/exceptions/${item.id}/resolve`, "POST", {
        action,
        reason,
        sku_code:
          action === "correct"
            ? skuOverride || item.sku_code || undefined
            : undefined,
      });
      await load();
      onChanged();
    } catch (reason) {
      setError(
        reason instanceof StaffError
          ? reason.detail
          : `Could not resolve: ${String(reason)}`,
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="card">
      <div className="row spread">
        <h2>Exceptions</h2>
        <div className="row tight">
          <label className="inline">
            Show
            <select
              value={status}
              onChange={(event) =>
                setStatus(event.target.value as "open" | "resolved")
              }
            >
              <option value="open">Open</option>
              <option value="resolved">Resolved</option>
            </select>
          </label>
        </div>
      </div>
      <p className="muted small">
        A person answers every event the camera was unsure about. Confirming or
        correcting changes the shopper’s cart and bill. Rejecting leaves the
        cart alone. Both keep the camera’s original claim in the audit trail.
      </p>

      {error && <p className="bad banner">{error}</p>}
      {items.length === 0 && (
        <p className="muted">
          {status === "open"
            ? "Nothing is waiting for review."
            : "No resolved exceptions yet."}
        </p>
      )}

      <div className="exception-list">
        {items.map((item) => {
          const storeProducts = products.filter(
            (product) => product.store === item.store && product.active,
          );
          const chosenSku =
            skus[item.id] ?? item.sku_code ?? storeProducts[0]?.sku_code ?? "";
          return (
            <article className="exception" key={item.id}>
              <div className="exception-crop">
                {item.has_crop ? (
                  <img
                    src={`/api/staff/exceptions/${item.id}/crop.jpg`}
                    alt={`Detected box for ${item.event_type} event`}
                  />
                ) : (
                  <div className="crop-missing">
                    crop deleted after 24 h
                  </div>
                )}
              </div>
              <div className="exception-body">
                <div className="row spread">
                  <strong>
                    {item.event_type} · {item.sku_code ?? "unknown product"}
                  </strong>
                  <span className="muted small">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="muted small">
                  Store {item.store} · session {item.session_id} · detector score{" "}
                  {item.detector_score == null
                    ? "n/a"
                    : item.detector_score.toFixed(2)}{" "}
                  (raw, not an accuracy rate)
                </p>
                <p className="evidence">{item.evidence}</p>

                {item.status === "OPEN" ? (
                  <div className="resolve">
                    <label>
                      Reason (required)
                      <input
                        value={reasons[item.id] ?? ""}
                        onChange={(event) =>
                          setReasons({
                            ...reasons,
                            [item.id]: event.target.value,
                          })
                        }
                        placeholder="What did you see?"
                      />
                    </label>
                    <label>
                      Correct to
                      <select
                        value={chosenSku}
                        onChange={(event) =>
                          setSkus({ ...skus, [item.id]: event.target.value })}
                      >
                        {storeProducts.map((product) => (
                          <option key={product.id} value={product.sku_code}>
                            {product.name} · {product.sku_code} ·{" "}
                            {money(product.price_paise)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <div className="row">
                      <button
                        className="primary"
                        disabled={busyId === item.id}
                        onClick={() => void resolve(item, "confirm")}
                      >
                        Confirm
                      </button>
                      <button
                        disabled={
                          busyId === item.id || !chosenSku
                        }
                        onClick={() => void resolve(item, "correct", chosenSku)}
                      >
                        Correct
                      </button>
                      <button
                        disabled={busyId === item.id}
                        onClick={() => void resolve(item, "reject")}
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="muted small">
                    {item.resolution}
                    {item.resolved_sku_code
                      ? ` · ${item.resolved_sku_code}`
                      : ""}
                    {item.resolved_at
                      ? ` · ${new Date(item.resolved_at).toLocaleString()}`
                      : ""}
                  </p>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

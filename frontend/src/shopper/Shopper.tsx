import { useCallback, useEffect, useRef, useState } from "react";
import PhaseNotice from "../PhaseNotice";
import {
  ApiError,
  api,
  ensureDevice,
  money,
  type CatalogueProduct,
  type PaymentResult,
  type SessionState,
  type Store,
} from "../api";

const CAPTURE_INTERVAL_MS = 400;
const FRAME_WIDTH = 640;
const FRAME_HEIGHT = 480;

type CameraState = "idle" | "starting" | "live" | "off" | "error";

export default function Shopper() {
  const [stores, setStores] = useState<Store[]>([]);
  const [catalogue, setCatalogue] = useState<CatalogueProduct[]>([]);
  const [state, setState] = useState<SessionState | null>(null);
  const [camera, setCamera] = useState<CameraState>("idle");
  const [cameraError, setCameraError] = useState("");
  const [connection, setConnection] = useState<"idle" | "ok" | "lost">("idle");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [manualSku, setManualSku] = useState("");
  const [lastEvent, setLastEvent] = useState("");
  const [closed, setClosed] = useState(false);
  const [payment, setPayment] = useState<PaymentResult | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const pollRef = useRef<number | null>(null);
  const inFlightRef = useRef(false);
  const sessionIdRef = useRef<string | null>(null);
  const closedRef = useRef(false);

  /** Late frame/poll replies must not replace a closed, reset or other session's screen. */
  const applyState = useCallback(
    (next: SessionState, sessionId: string): boolean => {
      if (closedRef.current || sessionId !== sessionIdRef.current) return false;
      setState(next);
      return true;
    },
    [],
  );

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const startPolling = useCallback(
    (sessionId: string) => {
      stopPolling();
      pollRef.current = window.setInterval(() => {
        // While frames flow they already carry fresher state; polling only
        // covers the camera-off case and avoids two writers for one screen.
        if (timerRef.current !== null) return;
        void api<SessionState>(`/api/sessions/${sessionId}`)
          .then((next) => applyState(next, sessionId))
          .catch(() => undefined);
      }, 2500);
    },
    [applyState, stopPolling],
  );

  const stopCapture = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const stopCamera = useCallback(() => {
    stopCapture();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setConnection("idle");
    setCamera("off");
  }, [stopCapture]);

  const captureOnce = useCallback(async () => {
    const sessionId = sessionIdRef.current;
    const video = videoRef.current;
    if (!sessionId || !video || inFlightRef.current || video.readyState < 2) {
      return;
    }
    inFlightRef.current = true;
    try {
      const canvas =
        canvasRef.current ?? (canvasRef.current = document.createElement("canvas"));
      canvas.width = FRAME_WIDTH;
      canvas.height = FRAME_HEIGHT;
      canvas.getContext("2d")?.drawImage(video, 0, 0, FRAME_WIDTH, FRAME_HEIGHT);
      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", 0.8),
      );
      if (!blob) return;
      const next = await api<SessionState>(`/api/sessions/${sessionId}/frames`, {
        method: "POST",
        headers: { "Content-Type": "image/jpeg" },
        body: blob,
      });
      if (!applyState(next, sessionId)) return;
      setConnection("ok");
      const event = next.new_events?.at(-1);
      if (event) {
        setLastEvent(
          `${event.event_type} ${event.sku_code ?? "unknown"} — ${
            event.applied ? "applied to cart" : event.state
          }`,
        );
      }
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        setNotice(reason.detail);
        stopCapture();
      } else {
        setConnection("lost");
      }
    } finally {
      inFlightRef.current = false;
    }
  }, [applyState, stopCapture]);

  const startCapture = useCallback(() => {
    stopCapture();
    timerRef.current = window.setInterval(() => {
      void captureOnce();
    }, CAPTURE_INTERVAL_MS);
  }, [captureOnce, stopCapture]);

  const startCamera = useCallback(async () => {
    setCameraError("");
    setCamera("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: FRAME_WIDTH },
          height: { ideal: FRAME_HEIGHT },
          facingMode: "environment",
        },
        audio: false,
      });
      streamRef.current = stream;
      stream.getVideoTracks()[0]?.addEventListener("ended", () => {
        stopCapture();
        setCamera("off");
      });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCamera("live");
      startCapture();
    } catch (reason) {
      setCamera("error");
      setCameraError(
        reason instanceof Error ? reason.message : String(reason ?? "camera unavailable"),
      );
    }
  }, [startCapture, stopCapture]);

  useEffect(() => {
    return () => {
      stopCamera();
      stopPolling();
    };
  }, [stopCamera, stopPolling]);

  useEffect(() => {
    void ensureDevice().catch((reason: Error) =>
      setNotice(`Device registration failed: ${reason.message}`),
    );
    fetch("/api/stores")
      .then((response) => response.json())
      .then((body: { stores: Store[] }) => setStores(body.stores))
      .catch(() => setNotice("Could not load the store list."));
  }, []);

  const startSession = async (store: Store) => {
    setBusy(true);
    setNotice("");
    setLastEvent("");
    setClosed(false);
    setPayment(null);
    closedRef.current = false;
    try {
      await ensureDevice();
      const session = await api<{ session_id: string }>("/api/sessions", {
        method: "POST",
        body: JSON.stringify({ store: store.slug }),
      });
      sessionIdRef.current = session.session_id;
      const [sessionState, productList] = await Promise.all([
        api<SessionState>(`/api/sessions/${session.session_id}`),
        api<{ products: CatalogueProduct[] }>(
          `/api/stores/${store.slug}/catalogue`,
        ),
      ]);
      setState(sessionState);
      setCatalogue(productList.products);
      setManualSku(productList.products[0]?.sku_code ?? "");
      startPolling(session.session_id);
      void startCamera();
    } catch (reason) {
      setNotice(
        reason instanceof ApiError
          ? reason.detail
          : `Could not start a session: ${String(reason)}`,
      );
    } finally {
      setBusy(false);
    }
  };

  const endSession = () => {
    const sessionId = sessionIdRef.current;
    if (sessionId && !closed) {
      void api<SessionState>(`/api/sessions/${sessionId}/close`, {
        method: "POST",
      })
        .then(resetSession)
        .catch((reason: unknown) =>
          setNotice(
            reason instanceof ApiError
              ? `${reason.detail} Finish this cart from the checkout panel first.`
              : String(reason),
          ),
        );
      return;
    }
    resetSession();
  };

  const resetSession = () => {
    closedRef.current = true;
    stopCamera();
    stopPolling();
    sessionIdRef.current = null;
    setState(null);
    setCatalogue([]);
    setClosed(false);
    setConnection("idle");
    setLastEvent("");
    setPayment(null);
  };

  const submitManual = async (eventType: "ADD" | "REMOVE") => {
    const sessionId = sessionIdRef.current;
    if (!sessionId || !manualSku) return;
    setBusy(true);
    setNotice("");
    try {
      const next = await api<SessionState>(
        `/api/sessions/${sessionId}/manual-events`,
        {
          method: "POST",
          body: JSON.stringify({
            sku_code: manualSku,
            event_type: eventType,
          }),
        },
      );
      if (applyState(next, sessionId)) {
        setLastEvent(`Manual ${eventType} ${manualSku}`);
      }
    } catch (reason) {
      setNotice(reason instanceof ApiError ? reason.detail : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const checkout = async () => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    setBusy(true);
    setNotice("");
    stopCapture();
    try {
      const next = await api<SessionState>(`/api/sessions/${sessionId}/close`, {
        method: "POST",
      });
      closedRef.current = true;
      setState(next);
      setClosed(true);
      stopCamera();
      stopPolling();
    } catch (reason) {
      setNotice(reason instanceof ApiError ? reason.detail : String(reason));
      if (streamRef.current) startCapture();
    } finally {
      setBusy(false);
    }
  };

  const pay = async () => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    setBusy(true);
    setNotice("");
    try {
      const body = await api<{ payment: PaymentResult }>(
        `/api/sessions/${sessionId}/payment`,
        { method: "POST" },
      );
      setPayment(body.payment);
    } catch (reason) {
      setNotice(reason instanceof ApiError ? reason.detail : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const openExceptions = state?.exceptions.length ?? 0;

  return (
    <main className="page shopper">
      <header className="page-head">
        <div>
          <h1>CartSense</h1>
          <p className="muted">
            Walk items past the camera. The camera only counts what it can see;
            the bill is provisional until every uncertain event is answered.
          </p>
        </div>
        {state && (
          <button className="ghost" onClick={endSession}>
            New session
          </button>
        )}
      </header>

      {notice && <p className="bad banner">{notice}</p>}

      {!state && (
        <section className="card">
          <h2>Choose a store</h2>
          <p className="muted">
            Demo path: pick the store in the app. In production the cart’s QR
            code selects it.
          </p>
          <div className="store-grid">
            {stores.map((store) => (
              <button
                key={store.slug}
                className="store"
                disabled={busy || store.active_products === 0}
                onClick={() => void startSession(store)}
              >
                <strong>{store.name}</strong>
                <span className="muted">{store.location || store.slug}</span>
                <span className="muted">
                  {store.active_products} product
                  {store.active_products === 1 ? "" : "s"}
                </span>
              </button>
            ))}
            {stores.length === 0 && <p className="muted">No stores seeded yet.</p>}
          </div>
        </section>
      )}

      {state && (
        <div className="shopper-grid">
          <section className="card">
            <h2>Camera</h2>
            <div className="camera">
              <video ref={videoRef} muted playsInline />
              {camera !== "live" && (
                <p className="camera-state">
                  {camera === "starting" && "Starting the camera…"}
                  {camera === "off" && "Camera is off."}
                  {camera === "error" && `Camera unavailable: ${cameraError}`}
                  {camera === "idle" && "Camera has not started."}
                </p>
              )}
            </div>
            <p className="muted small">
              {connection === "lost" && (
                <span className="bad">
                  Connection lost — frames are not reaching the server. Retrying.
                </span>
              )}
              {camera !== "live" && connection !== "lost" && (
                <span>
                  Camera is off; no frames are being sent. The cart below still
                  reflects the last accepted events.
                </span>
              )}
              {camera === "live" &&
                connection === "ok" &&
                `Sending about ${Math.round(1000 / CAPTURE_INTERVAL_MS)} frames per second.`}
              {camera === "live" &&
                connection === "idle" &&
                "Waiting for the first frame."}
            </p>
            <div className="row">
              {camera === "live" ? (
                <button className="ghost" onClick={stopCamera}>
                  Stop camera
                </button>
              ) : (
                <button
                  className="ghost"
                  disabled={closed}
                  onClick={() => void startCamera()}
                >
                  Start camera
                </button>
              )}
            </div>
            {lastEvent && <p className="event-line">Last event: {lastEvent}</p>}
          </section>

          <section className="card">
            <div className="row spread">
              <h2>Your cart</h2>
              <span
                className={
                  state.bill.status === "PROVISIONAL" ? "badge warn" : "badge good"
                }
              >
                {state.bill.status === "PROVISIONAL"
                  ? "Provisional"
                  : "Confirmed (unpaid)"}
              </span>
            </div>

            {openExceptions > 0 && (
              <div className="banner warn">
                <strong>
                  {openExceptions} item{openExceptions === 1 ? "" : "s"} need a
                  person to check
                </strong>
                <span>
                  They are not in the total. A staff member must confirm or
                  reject them before checkout.
                </span>
                <ul>
                  {state.exceptions.map((exception) => (
                    <li key={exception.id}>
                      {exception.event_type} ·{" "}
                      {exception.sku_code ?? "unknown product"} ·{" "}
                      {exception.evidence.slice(0, 90)}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {state.cart.lines.length === 0 ? (
              <p className="muted">Nothing in the cart yet.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th className="num">Qty</th>
                    <th className="num">Unit</th>
                    <th className="num">Line</th>
                  </tr>
                </thead>
                <tbody>
                  {state.cart.lines.map((line) => (
                    <tr key={line.sku_code}>
                      <td>
                        {line.name}
                        <span className="muted small"> {line.sku_code}</span>
                      </td>
                      <td className="num">{line.qty}</td>
                      <td className="num">{money(line.unit_price_paise)}</td>
                      <td className="num">{money(line.line_total_paise)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            <dl className="totals">
              <dt>Subtotal</dt>
              <dd>{money(state.bill.subtotal_paise)}</dd>
              <dt>Tax</dt>
              <dd>{money(state.bill.tax_paise)}</dd>
              <dt className="grand">Total</dt>
              <dd className="grand">
                {money(state.bill.total_paise)} {state.bill.currency}
              </dd>
            </dl>
            {state.bill.warnings.map((warning) => (
              <p className="muted small" key={warning}>
                {warning}
              </p>
            ))}

            <div className="row">
              <button
                className="primary"
                disabled={busy || closed || openExceptions > 0}
                onClick={() => void checkout()}
                title={
                  openExceptions > 0
                    ? "Resolve open exceptions before checkout"
                    : undefined
                }
              >
                {closed ? "Session closed" : "Checkout"}
              </button>
              {openExceptions > 0 && !closed && (
                <span className="muted small">
                  Checkout is blocked while exceptions are open.
                </span>
              )}
              {closed && (
                <span className="muted small">
                  Closed at {money(state.bill.total_paise)}. Start a new session
                  to shop again.
                </span>
              )}
            </div>
          </section>

          <section className="card">
            <h2>Missed an item?</h2>
            <p className="muted small">
              Add or remove it by hand. The action is recorded as manual and
              audited.
            </p>
            <div className="row">
              <select
                aria-label="Product"
                value={manualSku}
                disabled={busy || closed}
                onChange={(event) => setManualSku(event.target.value)}
              >
                {catalogue.map((product) => (
                  <option key={product.sku_code} value={product.sku_code}>
                    {product.name} ({money(product.price_paise)})
                  </option>
                ))}
              </select>
              <button
                disabled={busy || closed || !manualSku}
                onClick={() => void submitManual("ADD")}
              >
                Add
              </button>
              <button
                disabled={busy || closed || !manualSku}
                onClick={() => void submitManual("REMOVE")}
              >
                Remove
              </button>
            </div>
          </section>

          <section className="card placeholder">
            <h2>Payment</h2>
            <p>
              <strong>Placeholder gateway.</strong> No money moves in this
              phase. A payment adapter will sit behind this screen; the bill and
              its totals do not depend on it.
            </p>
            {closed ? (
              <div className="row">
                <button className="primary" disabled={busy} onClick={() => void pay()}>
                  Pay with placeholder gateway
                </button>
                {payment && (
                  <span className="muted small">
                    {payment.provider} ({payment.status}) ·{" "}
                    {payment.provider_ref} · no real money moved.
                  </span>
                )}
              </div>
            ) : (
              <p className="muted small">
                Payment becomes available after the cart is verified and
                closed.
              </p>
            )}
          </section>
        </div>
      )}

      <PhaseNotice />
    </main>
  );
}

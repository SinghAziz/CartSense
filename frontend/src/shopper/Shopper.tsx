import { useEffect, useState } from "react";

type Health = { status: string; perception: string };

/** Placeholder shopper surface. The cart UI arrives in ticket 09. */
export default function Shopper() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((response) => (response.ok ? response.json() : Promise.reject(response.statusText)))
      .then(setHealth)
      .catch((reason: string) => setError(String(reason)));
  }, []);

  return (
    <main className="page">
      <h1>CartSense</h1>
      <p className="muted">Shopper cart UI lands in ticket 09.</p>
      <section className="card">
        <h2>Service</h2>
        {error && <p className="bad">Backend unreachable: {error}</p>}
        {health && (
          <dl>
            <dt>API</dt>
            <dd>{health.status}</dd>
            <dt>Perception library</dt>
            <dd>{health.perception}</dd>
          </dl>
        )}
        {!health && !error && <p className="muted">Checking…</p>}
      </section>
    </main>
  );
}

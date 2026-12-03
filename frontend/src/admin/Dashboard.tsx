import { useCallback, useEffect, useState } from "react";
import Catalogue from "./Catalogue";
import Exceptions from "./Exceptions";
import {
  StaffError,
  staffGet,
  staffLogin,
  staffLogout,
  type StaffIdentity,
  type StaffProduct,
  type StaffStore,
} from "./staffApi";

type Tab = "exceptions" | "overview" | "catalogue" | "sessions";

const TABS: { id: Tab; label: string }[] = [
  { id: "exceptions", label: "Exceptions" },
  { id: "overview", label: "Overview" },
  { id: "catalogue", label: "Catalogue" },
  { id: "sessions", label: "Sessions" },
];

function Login({ onLogin }: { onLogin: (identity: StaffIdentity) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await staffLogin(username, password));
    } catch (reason) {
      setError(
        reason instanceof StaffError ? reason.detail : String(reason),
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="page narrow">
      <h1>Retailer dashboard</h1>
      <p className="muted">Staff sign-in. Store managers and staff see only their stores.</p>
      <form className="card login" onSubmit={(event) => void submit(event)}>
        <label>
          Username
          <input
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error && <p className="bad">{error}</p>}
        <button className="primary" disabled={busy || !username || !password}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}

export default function Dashboard() {
  const [identity, setIdentity] = useState<StaffIdentity | null>(null);
  const [tab, setTab] = useState<Tab>("exceptions");
  const [storeFilter, setStoreFilter] = useState("");
  const [products, setProducts] = useState<StaffProduct[]>([]);
  const [stores, setStores] = useState<StaffStore[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    staffGet<StaffIdentity>("/api/auth/session")
      .then(setIdentity)
      .catch(() => setIdentity({ authenticated: false }));
  }, []);

  const loadProducts = useCallback(async () => {
    try {
      const body = await staffGet<{ products: StaffProduct[] }>(
        "/api/staff/products",
      );
      setProducts(body.products);
      setError("");
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    }
  }, []);

  const loadStores = useCallback(async () => {
    try {
      const body = await staffGet<{ stores: StaffStore[] }>("/api/staff/stores");
      setStores(body.stores);
    } catch (reason) {
      setError(reason instanceof StaffError ? reason.detail : String(reason));
    }
  }, []);

  useEffect(() => {
    if (identity?.authenticated) {
      void loadProducts();
      void loadStores();
    }
  }, [identity?.authenticated, loadProducts, loadStores]);

  if (identity === null) {
    return (
      <main className="page">
        <p className="muted">Checking your session…</p>
      </main>
    );
  }

  if (!identity.authenticated) {
    return <Login onLogin={setIdentity} />;
  }

  const logout = async () => {
    await staffLogout().catch(() => undefined);
    setIdentity({ authenticated: false });
  };

  return (
    <main className="page admin">
      <header className="page-head">
        <div>
          <h1>Retailer dashboard</h1>
          <p className="muted">
            Signed in as {identity.username}
            {identity.is_platform_admin ? " (platform admin)" : ""}.
          </p>
        </div>
        <div className="row tight">
          {identity.is_platform_admin &&
            identity.stores &&
            identity.stores.length > 1 && (
            <label className="inline">
              Store
              <select
                value={storeFilter}
                onChange={(event) => setStoreFilter(event.target.value)}
              >
                <option value="">All stores</option>
                {identity.stores.map((slug) => (
                  <option key={slug} value={slug}>
                    {slug}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button className="ghost" onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </header>

      <nav className="tabs">
        {TABS.map((item) => (
          <button
            key={item.id}
            className={tab === item.id ? "tab active" : "tab"}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {error && <p className="bad banner">{error}</p>}

      {tab === "exceptions" && (
        <Exceptions
          storeFilter={storeFilter}
          products={products}
          onChanged={() => void loadProducts()}
        />
      )}

      {tab === "catalogue" && (
        <Catalogue
          stores={stores}
          products={products}
          onChanged={() => void loadProducts()}
        />
      )}

      {(tab === "overview" || tab === "sessions") && (
        <section className="card placeholder">
          <h2>{TABS.find((item) => item.id === tab)?.label}</h2>
          <p className="muted">
            This view is being completed in the next tickets. Nothing here
            pretends to have data yet.
          </p>
        </section>
      )}
    </main>
  );
}

import { useMemo, useState } from "react";
import { money } from "../api";
import {
  StaffError,
  staffGet,
  staffSend,
  staffUpload,
  type StaffProduct,
  type StaffStore,
} from "./staffApi";

type Props = {
  stores: StaffStore[];
  products: StaffProduct[];
  onChanged: () => void;
};

type FormState = {
  id: number | null;
  store: string;
  sku_code: string;
  name: string;
  category: string;
  price: string;
  tax_rate: string;
  barcodes: string;
  detector_classes: string;
  active: boolean;
};

const EMPTY: FormState = {
  id: null,
  store: "",
  sku_code: "",
  name: "",
  category: "",
  price: "",
  tax_rate: "0",
  barcodes: "",
  detector_classes: "",
  active: true,
};

function toForm(product: StaffProduct): FormState {
  return {
    id: product.id,
    store: product.store,
    sku_code: product.sku_code,
    name: product.name,
    category: product.category,
    price: (product.price_paise / 100).toFixed(2),
    tax_rate: product.tax_rate,
    barcodes: product.barcodes.join(", "),
    detector_classes: product.detector_classes.join(", "),
    active: product.active,
  };
}

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

export default function Catalogue({ stores, products, onChanged }: Props) {
  const managed = stores.filter((store) => store.can_manage);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState<FormState>({
    ...EMPTY,
    store: managed[0]?.slug ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [pricesFor, setPricesFor] = useState<number | null>(null);
  const [prices, setPrices] = useState<
    { price_paise: number; valid_from: string }[]
  >([]);
  const [importStore, setImportStore] = useState(managed[0]?.slug ?? "");
  const [importResult, setImportResult] = useState<{
    created: number;
    updated: number;
    errors: string[];
  } | null>(null);

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return products.filter(
      (product) =>
        !needle ||
        product.name.toLowerCase().includes(needle) ||
        product.sku_code.toLowerCase().includes(needle),
    );
  }, [products, search]);

  const startEdit = (product: StaffProduct) => {
    setForm(toForm(product));
    setErrors({});
    setNotice("");
  };

  const startNew = () => {
    setForm({ ...EMPTY, store: managed[0]?.slug ?? "" });
    setErrors({});
    setNotice("");
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.store) {
      setErrors({ store: "choose a store" });
      return;
    }
    const price = Number(form.price);
    if (!form.price.trim() || !Number.isFinite(price) || price < 0) {
      setErrors({ price: "a price in rupees is required" });
      return;
    }
    setBusy(true);
    setErrors({});
    setNotice("");
    const body = {
      store: form.store,
      sku_code: form.sku_code,
      name: form.name,
      category: form.category,
      price_paise: Math.round(price * 100),
      tax_rate: form.tax_rate || "0",
      barcodes: splitList(form.barcodes),
      detector_classes: splitList(form.detector_classes),
      active: form.active,
    };
    try {
      if (form.id === null) {
        await staffSend("/api/staff/products", "POST", body);
        setNotice(`Added ${form.sku_code}. New sessions will identify it.`);
      } else {
        await staffSend(`/api/staff/products/${form.id}`, "PATCH", body);
        setNotice(`Saved ${form.sku_code}.`);
      }
      setForm({ ...EMPTY, store: form.store });
      onChanged();
    } catch (reason) {
      if (reason instanceof StaffError) {
        const fields = (reason.body as { fields?: Record<string, string> } | null)
          ?.fields;
        if (fields) setErrors(fields);
        else setNotice(reason.detail);
      } else {
        setNotice(String(reason));
      }
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (product: StaffProduct) => {
    setBusy(true);
    setNotice("");
    try {
      await staffSend(`/api/staff/products/${product.id}`, "PATCH", {
        sku_code: product.sku_code,
        name: product.name,
        category: product.category,
        price_paise: product.price_paise,
        tax_rate: product.tax_rate,
        barcodes: product.barcodes,
        detector_classes: product.detector_classes,
        active: !product.active,
      });
      onChanged();
    } catch (reason) {
      setNotice(reason instanceof StaffError ? reason.detail : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const showPrices = async (product: StaffProduct) => {
    if (pricesFor === product.id) {
      setPricesFor(null);
      return;
    }
    try {
      const body = await staffGet<{
        prices: { price_paise: number; valid_from: string }[];
      }>(`/api/staff/products/${product.id}/prices`);
      setPrices(body.prices);
      setPricesFor(product.id);
    } catch (reason) {
      setNotice(reason instanceof StaffError ? reason.detail : String(reason));
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file || !importStore) return;
    setBusy(true);
    setImportResult(null);
    const data = new FormData();
    data.set("store", importStore);
    data.set("file", file);
    try {
      const body = await staffUpload<{
        created: number;
        updated: number;
        errors: string[];
      }>("/api/staff/products/import", data);
      setImportResult(body);
      onChanged();
    } catch (reason) {
      setNotice(reason instanceof StaffError ? reason.detail : String(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <h2>Catalogue</h2>
      <p className="muted small">
        Products belong to one store. Adding a SKU here needs no code change or
        restart; the next session builds its identifier from the active
        catalogue. Deactivating hides it from identification but keeps its
        history.
      </p>

      {notice && <p className="banner">{notice}</p>}
      {errors.store && <p className="bad">{errors.store}</p>}

      {managed.length > 0 ? (
        <form className="catalogue-form" onSubmit={(event) => void submit(event)}>
          <div className="row spread">
            <h3>{form.id === null ? "Add a product" : `Edit ${form.sku_code}`}</h3>
            {form.id !== null && (
              <button type="button" className="ghost" onClick={startNew}>
                New product
              </button>
            )}
          </div>
          <div className="form-grid">
            <label>
              Store
              <select
                value={form.store}
                onChange={(event) =>
                  setForm({ ...form, store: event.target.value })
                }
              >
                {managed.map((store) => (
                  <option key={store.slug} value={store.slug}>
                    {store.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              SKU code
              <input
                value={form.sku_code}
                onChange={(event) =>
                  setForm({ ...form, sku_code: event.target.value })
                }
              />
              {errors.sku_code && <span className="bad">{errors.sku_code}</span>}
            </label>
            <label>
              Name
              <input
                value={form.name}
                onChange={(event) =>
                  setForm({ ...form, name: event.target.value })
                }
              />
            </label>
            <label>
              Category
              <input
                value={form.category}
                onChange={(event) =>
                  setForm({ ...form, category: event.target.value })
                }
              />
            </label>
            <label>
              Price (INR)
              <input
                inputMode="decimal"
                value={form.price}
                onChange={(event) =>
                  setForm({ ...form, price: event.target.value })
                }
                placeholder="20.00"
              />
              {errors.price_paise && (
                <span className="bad">{errors.price_paise}</span>
              )}
              {errors.price && <span className="bad">{errors.price}</span>}
            </label>
            <label>
              Tax rate (%)
              <input
                inputMode="decimal"
                value={form.tax_rate}
                onChange={(event) =>
                  setForm({ ...form, tax_rate: event.target.value })
                }
              />
              {errors.tax_rate && (
                <span className="bad">{errors.tax_rate}</span>
              )}
            </label>
            <label>
              Barcodes (comma separated)
              <input
                value={form.barcodes}
                onChange={(event) =>
                  setForm({ ...form, barcodes: event.target.value })
                }
                placeholder="8901234567890"
              />
              {errors.barcodes && (
                <span className="bad">{errors.barcodes}</span>
              )}
            </label>
            <label>
              Detector classes (comma separated)
              <input
                value={form.detector_classes}
                onChange={(event) =>
                  setForm({ ...form, detector_classes: event.target.value })
                }
                placeholder="bottle"
              />
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={form.active}
                onChange={(event) =>
                  setForm({ ...form, active: event.target.checked })
                }
              />
              Active
            </label>
          </div>
          <div className="row">
            <button className="primary" disabled={busy}>
              {form.id === null ? "Add product" : "Save changes"}
            </button>
          </div>
        </form>
      ) : (
        <p className="muted">
          Your role can view this catalogue but not edit it.
        </p>
      )}

      <div className="row spread">
        <h3>Products</h3>
        <input
          aria-label="Search products"
          placeholder="Search by name or SKU"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      <table>
        <thead>
          <tr>
            <th>SKU</th>
            <th>Name</th>
            <th>Store</th>
            <th className="num">Price</th>
            <th>Active</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {visible.map((product) => (
            <tr key={product.id}>
              <td>{product.sku_code}</td>
              <td>
                {product.name}
                <span className="muted small">
                  {product.detector_classes.length > 0
                    ? ` · ${product.detector_classes.join(", ")}`
                    : ""}
                </span>
              </td>
              <td>{product.store}</td>
              <td className="num">{money(product.price_paise)}</td>
              <td>{product.active ? "yes" : "no"}</td>
              <td>
                {product.can_manage && (
                  <div className="row tight">
                    <button className="ghost" onClick={() => startEdit(product)}>
                      Edit
                    </button>
                    <button
                      className="ghost"
                      disabled={busy}
                      onClick={() => void toggleActive(product)}
                    >
                      {product.active ? "Deactivate" : "Activate"}
                    </button>
                    <button
                      className="ghost"
                      onClick={() => void showPrices(product)}
                    >
                      Prices
                    </button>
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {visible.length === 0 && <p className="muted">No products match.</p>}

      {pricesFor !== null && (
        <div className="banner">
          <strong>Price history</strong>
          <ul>
            {prices.map((record) => (
              <li key={record.valid_from}>
                {money(record.price_paise)} from{" "}
                {new Date(record.valid_from).toLocaleString()}
              </li>
            ))}
          </ul>
        </div>
      )}

      {managed.length > 0 && (
        <div className="import">
          <h3>CSV import</h3>
          <p className="muted small">
            Required columns: sku_code, name, price. Optional: category,
            tax_rate, barcode, detector_classes (separated by |). Rows that fail
            are reported by line.
          </p>
          <div className="row">
            <select
              aria-label="Import store"
              value={importStore}
              onChange={(event) => setImportStore(event.target.value)}
            >
              {managed.map((store) => (
                <option key={store.slug} value={store.slug}>
                  {store.name}
                </option>
              ))}
            </select>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => void upload(event.target.files?.[0])}
            />
          </div>
          {importResult && (
            <div className="banner">
              <p>
                Created {importResult.created}, updated {importResult.updated}.
              </p>
              {importResult.errors.length > 0 && (
                <ul>
                  {importResult.errors.map((line) => (
                    <li key={line} className="bad">
                      {line}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

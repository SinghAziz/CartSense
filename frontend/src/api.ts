/** Typed client for the device (shopper) API. The raw token stays in localStorage. */

const TOKEN_KEY = "cartsense.device-token";

export type Store = {
  slug: string;
  name: string;
  location: string;
  currency: string;
  active_products: number;
};

export type CatalogueProduct = {
  sku_code: string;
  name: string;
  category: string;
  price_paise: number;
  tax_rate: string;
  barcodes: string[];
  detector_classes: string[];
};

export type BillLine = {
  sku_code: string;
  name: string;
  qty: number;
  unit_price_paise: number | null;
  tax_paise: number | null;
  line_total_paise: number | null;
  total_paise: number | null;
};

export type Bill = {
  lines: BillLine[];
  subtotal_paise: number;
  tax_paise: number;
  total_paise: number;
  currency: string;
  status: "PROVISIONAL" | "CONFIRMED_UNPAID";
  warnings: string[];
  unresolved_events: string[];
};

export type ExceptionItem = {
  id: number;
  event_id: string;
  session_id: string;
  store: string;
  reason: string;
  status: string;
  resolution: string;
  resolved_sku_code: string | null;
  resolved_at: string | null;
  event_type: string;
  sku_code: string | null;
  detector_score: number | null;
  evidence: string;
  created_at: string;
  has_crop: boolean;
};

export type PaymentResult = {
  provider: string;
  amount_paise: number;
  status: string;
  provider_ref: string;
  created_at: string;
  placeholder: boolean;
};

export type SessionState = {
  session: {
    session_id: string;
    store: string;
    device_id: string;
    status: "OPEN" | "CLOSED";
    started_at: string;
    last_frame_at: string | null;
  };
  cart: {
    lines: {
      sku_code: string;
      name: string;
      qty: number;
      unit_price_paise: number;
      line_total_paise: number;
    }[];
    item_count: number;
  };
  bill: Bill;
  exceptions: ExceptionItem[];
  recent_events: {
    event_id: string;
    event_type: string;
    state: string;
    processing_status: string;
    sku_code: string | null;
    detector_score: number | null;
  }[];
  new_events?: {
    event_id: string;
    event_type: string;
    state: string;
    sku_code: string | null;
    applied: boolean;
  }[];
};

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public body: unknown,
  ) {
    super(detail);
  }
}

let registration: Promise<string> | null = null;

/** Register this browser as a device once; the token is reused across reloads. */
export function ensureDevice(): Promise<string> {
  if (registration) return registration;
  const existing = localStorage.getItem(TOKEN_KEY);
  if (existing) {
    registration = Promise.resolve(existing);
    return registration;
  }
  registration = fetch("/api/devices/register", {
    method: "POST",
    credentials: "omit",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ app_version: "0.1.0" }),
  }).then(async (response) => {
    if (!response.ok) {
      throw new Error(`device registration failed (${response.status})`);
    }
    const body = (await response.json()) as { token: string };
    localStorage.setItem(TOKEN_KEY, body.token);
    return body.token;
  });
  registration = registration.catch((reason: unknown) => {
    registration = null;
    throw reason;
  });
  return registration;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await ensureDevice();
  const headers = new Headers(init.headers);
  headers.set("X-Device-Token", token);
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers, credentials: "omit" });
  const body = (await response.json().catch(() => null)) as
    | { detail?: string }
    | null;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      body?.detail ?? response.statusText,
      body,
    );
  }
  return body as T;
}

export function money(paise: number | null | undefined): string {
  if (paise == null) return "—";
  return `₹${(paise / 100).toFixed(2)}`;
}

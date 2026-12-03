/** Staff client: Django session cookie plus the CSRF token Django sets. */

import type { ExceptionItem } from "../api";

export type StaffIdentity = {
  authenticated: boolean;
  username?: string;
  is_platform_admin?: boolean;
  roles?: { role: string; store: string | null }[];
  stores?: string[];
};

export type StaffStore = {
  slug: string;
  name: string;
  location: string;
  can_manage: boolean;
};

export type StaffOverview = {
  open_sessions: number;
  closed_sessions: number;
  open_exceptions: number;
  closed_transactions: number;
  failures_by_label: { label: string; count: number }[];
  recent_failures: {
    id: number;
    store: string;
    event_type: string;
    detector_label: string;
    detector_score: number | null;
    created_at: string;
  }[];
};

export type StaffSessionRow = {
  session_id: string;
  store: string;
  status: "OPEN" | "CLOSED";
  started_at: string;
  closed_at: string | null;
  total_paise: number;
  exception_count: number;
  payment_status: string;
};

export type StaffSessionDetail = {
  session: {
    session_id: string;
    store: string;
    status: string;
    started_at: string;
    closed_at: string | null;
  };
  bill: {
    subtotal_paise: number;
    tax_paise: number;
    total_paise: number;
    status: string;
    currency: string;
  };
  payment_status: string;
  events: {
    event_id: string;
    event_type: string;
    state: string;
    processing_status: string;
    sku_code: string | null;
    original_sku_code: string | null;
    detector_score: number | null;
    detector_label: string;
    evidence: string;
    resolution: string;
    created_at: string;
    exception: {
      id: number;
      status: string;
      resolution: string;
      resolved_at: string | null;
    } | null;
  }[];
  audit: {
    action: string;
    detail: Record<string, unknown>;
    created_at: string;
  }[];
};

export type StaffProduct = {
  id: number;
  store: string;
  sku_code: string;
  name: string;
  category: string;
  price_paise: number;
  tax_rate: string;
  active: boolean;
  barcodes: string[];
  detector_classes: string[];
  can_manage: boolean;
};

export type StaffException = ExceptionItem & {
  session_id: string;
  store: string;
};

export class StaffError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public body: unknown,
  ) {
    super(detail);
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

async function parse<T>(response: Response): Promise<T> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string }
    | null;
  if (!response.ok) {
    throw new StaffError(
      response.status,
      body?.detail ?? response.statusText,
      body,
    );
  }
  return body as T;
}

export async function staffGet<T>(path: string): Promise<T> {
  return parse<T>(await fetch(path, { credentials: "same-origin" }));
}

export async function staffSend<T>(
  path: string,
  method: "POST" | "PATCH",
  body: unknown,
): Promise<T> {
  return parse<T>(
    await fetch(path, {
      method,
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
      },
      body: JSON.stringify(body),
    }),
  );
}

export function staffLogin(
  username: string,
  password: string,
): Promise<StaffIdentity> {
  return staffSend<StaffIdentity>("/api/auth/login", "POST", {
    username,
    password,
  });
}

export function staffLogout(): Promise<unknown> {
  return staffSend("/api/auth/logout", "POST", {});
}

export async function staffUpload<T>(
  path: string,
  form: FormData,
): Promise<T> {
  return parse<T>(
    await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
      body: form,
    }),
  );
}

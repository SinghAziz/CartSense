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

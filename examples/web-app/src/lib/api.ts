// Every HTTP call goes through here: auth header, timeout and error shape in one place.
import { load } from "./storage";

const TIMEOUT_MS = 8000;

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`/api${path}`, {
      ...init,
      signal: ctrl.signal,
      headers: { Authorization: `Bearer ${load("token", "")}`, ...init.headers },
    });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

import { api } from "./lib/api";

export const flags = { newCheckout: false, darkMode: true };

export async function loadFlags(): Promise<void> {
  Object.assign(flags, await api<Partial<typeof flags>>("/flags"));
}

// Dates travel as UTC ISO strings. Turning them into text happens here, nowhere else.
const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function formatDate(iso: string): string {
  return fmt.format(new Date(iso));
}

// Vercount visitor counter (https://vercount.one): one async script
// fills #vercount_value_site_pv / #vercount_value_site_uv. It is a
// third-party enhancement only -- if it is slow, blocked, or down, the
// counter row simply stays hidden and the digest is unaffected.
export const VERCOUNT_SCRIPT = "https://events.vercount.one/js";

export function shouldLoadVercount(hostname: string, protocol: string): boolean {
  if (protocol !== "http:" && protocol !== "https:") return false;
  return hostname !== "localhost" && hostname !== "127.0.0.1" && hostname !== "";
}

export function isCountText(text: string | null | undefined): boolean {
  return !!text && /^[0-9][0-9,]*$/.test(text.trim());
}

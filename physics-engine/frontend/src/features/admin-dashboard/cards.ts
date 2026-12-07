// Formula card names for the "most asked by card" list. dashboard_most_asked returns card ids only;
// the names live in the engine (GET /cards, open to everyone, no token). Fetched once per page
// load and kept: the card list only changes when the engine is redeployed.

export type CardNames = Record<string, string>;

let cached: Promise<CardNames> | null = null;

export function fetchCardNames(): Promise<CardNames> {
  cached ??= fetch("/cards")
    .then((res) => {
      if (!res.ok) throw new Error(`GET /cards answered ${res.status}`);
      return res.json() as Promise<{ cards?: { id: string; name: string }[] }>;
    })
    .then((body) => Object.fromEntries((body.cards ?? []).map((c) => [c.id, c.name])))
    .catch((e: unknown) => {
      cached = null; // let a later try ask again
      throw e;
    });
  return cached;
}

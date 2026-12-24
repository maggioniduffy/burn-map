import { readFileSync } from "node:fs";
import path from "node:path";
import type { Overview, Stats, Validation } from "./types";

// DATA_DIR is relative to web/, where npm runs the scripts.
const root = path.resolve(/* turbopackIgnore: true */ process.cwd(), process.env.DATA_DIR ?? "../data");

function read<T>(...parts: string[]): T {
  return JSON.parse(readFileSync(path.join(/* turbopackIgnore: true */ root, ...parts), "utf8")) as T;
}

export const getOverview = () => read<Overview>("overview.json");
export const getStats = (slug: string) => read<Stats>("fires", slug, "stats.json");
export const getValidation = (slug: string) => read<Validation>("fires", slug, "validation.json");

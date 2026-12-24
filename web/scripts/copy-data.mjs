// Copies what the browser needs into public/: the images and severity shapes of
// each fire, and the MapLibre worker files. Figures are read at build time
// straight from the data folder (see lib/data.ts).
import { copyFileSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const web = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const data = path.resolve(web, process.env.DATA_DIR ?? "../data");
const files = ["pre_true_color.jpg", "post_true_color.jpg", "agreement.jpg", "severity.geojson"];

const { fires } = JSON.parse(readFileSync(path.join(data, "overview.json"), "utf8"));
rmSync(path.join(web, "public/data"), { recursive: true, force: true });
for (const { slug } of fires) {
  const to = path.join(web, "public/data", slug);
  mkdirSync(to, { recursive: true });
  for (const file of files) {
    copyFileSync(path.join(data, "fires", slug, file), path.join(to, file));
  }
}

const maplibre = path.join(web, "public/maplibre");
mkdirSync(maplibre, { recursive: true });
for (const file of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]) {
  copyFileSync(path.join(web, "node_modules/maplibre-gl/dist", file), path.join(maplibre, file));
}

console.log(`copy-data: ${fires.length} fires from ${data}`);

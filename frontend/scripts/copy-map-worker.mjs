// MapLibre loads its worker from a URL at runtime, which the Next.js bundler does not
// provide. Copy the files from the installed package so they always match its version.
import { cpSync, mkdirSync } from "node:fs";

const from = new URL("../node_modules/maplibre-gl/dist/", import.meta.url);
const to = new URL("../public/maplibre/", import.meta.url);

mkdirSync(to, { recursive: true });
for (const file of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]) {
  cpSync(new URL(file, from), new URL(file, to));
}

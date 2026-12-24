# Burn map website

Static site: Next.js (App Router, static export) and MapLibre GL. There is no backend, no
basemap and no external tile service; the maps draw this repository's own images.

## Run

Requires Node 22 or newer.

```bash
npm ci
npm run dev      # http://localhost:3000
npm run build    # writes the static site to out/
```

`scripts/copy-data.mjs` runs before both and copies the images and shapes from `../data` to
`public/data`. Figures are read from `../data` at build time, and headings that depend on them
are written in `lib/copy.ts`. A fire added to `data/overview.json` gets its page automatically.

## Deploy on Vercel

Import the repository and set **Root Directory** to `web`. Keep "Include files outside the root
directory in the Build Step" on, because the build reads `../data`. No environment variables are
needed. On another host, set `NEXT_PUBLIC_SITE_URL` to the public address to get social preview images.

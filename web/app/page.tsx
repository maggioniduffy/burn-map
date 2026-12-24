import type { Metadata } from "next";
import HomeFires from "@/components/HomeFires";
import { getOverview, getStats } from "@/lib/data";
import { capital, num, word, year } from "@/lib/format";
import { placeLabels } from "@/lib/labels";

const REPO = "https://github.com/maggioniduffy/burn-map";

export function generateMetadata(): Metadata {
  const { fires } = getOverview();
  const title = `${capital(word(fires.length))} Córdoba wildfires at the same scale`;
  const description = "Choose a fire to see the land before and after, how severely it burned, and how our area compares with the official one.";
  // Open Graph needs absolute URLs, so the image is only set when the site URL is known.
  const image = process.env.NEXT_PUBLIC_SITE_URL ? `/data/${fires.at(-1)!.slug}/post_true_color.jpg` : null;
  return { title, description, openGraph: { title, description, type: "website", ...(image ? { images: [image] } : {}) } };
}

export default function Home() {
  const { province, fires } = getOverview();
  const count = word(fires.length);
  const years = [...new Set(fires.map((f) => year(f.start_date)))].sort((a, b) => a - b);
  const first = years[0]!;
  const last = years.at(-1)!;
  const everyYear = years.length === last - first + 1;
  const imageYears = [...new Set(fires.map((f) => year(getStats(f.slug).fire.image_dates.post)))].sort((a, b) => a - b);
  // IDECOR files this fire under 2025 but dates it in 2024; see docs/validation.md.
  const condorito = fires.find((f) => f.slug === "quebrada-del-condorito-2025");

  return (
    <>
      <main>
        <HomeFires
          fires={fires}
          province={province}
          labels={placeLabels(fires, province.width_km, province.height_km)}
          mapLabel={`Map of Córdoba province with the ${count} fires. All are in the hills of the west and north.`}
          header={
            <header>
              <h1>{capital(count)} Córdoba wildfires at the same scale</h1>
              <p className="lead">Choose a fire to see the land before and after, how severely it burned, and how our area compares with the official one.</p>
            </header>
          }
          text={
            <div className="stack">
              <h2 className="title">All {count} burned in the hills of the west and north</h2>
              <p className="body">
                {everyYear
                  ? `There is at least one fire from each year between ${first} and ${last}.`
                  : `The fires are from ${first} to ${last}.`}{" "}
                Every one has clear satellite images from before and after.
              </p>
              <table className="t small">
                <thead>
                  <tr>
                    <th scope="col" style={{ width: "42%" }}>Fire</th>
                    <th scope="col" className="left" style={{ width: "34%" }}>Main cover</th>
                    <th scope="col" style={{ width: "24%" }}>Hectares</th>
                  </tr>
                </thead>
                <tbody>
                  {fires.map((fire) => (
                    <tr key={fire.slug}>
                      <th scope="row" className="strong">{fire.name}, {year(fire.start_date)}</th>
                      <td className="left">{fire.main_cover.label} {Math.round(fire.main_cover.percent)}%</td>
                      <td>{num(fire.idecor_ha)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="muted">
                Outlines, dates, cover and hectares on this page come from the official maps by IDECOR. Each fire page adds our own measurement.
                {condorito ? " One date is corrected: IDECOR lists the Quebrada del Condorito fire as October 2024, but NASA fire detections place it in October 2025." : ""}
              </p>
            </div>
          }
        />
      </main>
      <footer className="dark">
        <div className="wrap two">
          <div className="stack tight">
            <h2 className="title">One method for every fire</h2>
            <p className="body">The same open script processes all {count}, with the same rules and thresholds.</p>
            <a className="button" href={REPO}>View the code</a>
          </div>
          <div className="sources">
            <h3>Sources</h3>
            <p>
              Fire outlines: <span lang="es">Dirección Gestión de Riesgos (Gobierno de Córdoba)</span> and{" "}
              <a href="https://www.idecor.gob.ar" hrefLang="es">IDECOR</a>, CC BY-SA, simplified for this page.
            </p>
            <p>
              Satellite images on the fire pages: contains modified Copernicus Sentinel data{" "}
              {imageYears.length > 1 ? `${imageYears[0]} to ${imageYears.at(-1)}` : imageYears[0]}.
            </p>
          </div>
        </div>
      </footer>
    </>
  );
}

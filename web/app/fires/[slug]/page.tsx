import type { Metadata } from "next";
import Link from "next/link";
import Explorer from "@/components/Explorer";
import {
  SEVERITY, after, agreementHeading, areaHeading, before, classHa, edgeSentence, highSentence, hotspotSentence, severityHeading,
} from "@/lib/copy";
import { getOverview, getStats, getValidation } from "@/lib/data";
import { daysBetween, longDate, monthYear, num, pct, shortDate, year } from "@/lib/format";

const REPO = "https://github.com/maggioniduffy/burn-map";

export const dynamicParams = false;

export function generateStaticParams() {
  return getOverview().fires.map((fire) => ({ slug: fire.slug }));
}

type Props = { params: Promise<{ slug: string }> };

function headline(slug: string) {
  const stats = getStats(slug);
  const validation = getValidation(slug);
  const { fire } = stats;
  const sinceStart = before(daysBetween(fire.image_dates.pre, fire.start_date), "it");
  return {
    stats,
    validation,
    title: `${num(validation.our_total_ha)} hectares burned near ${fire.place}`,
    sub: `The ${monthYear(fire.start_date)} wildfire in Córdoba, Argentina, seen from space ${sinceStart} and ${after(daysBetween(fire.start_date, fire.image_dates.post))}.`,
  };
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const { title, sub } = headline(slug);
  const image = process.env.NEXT_PUBLIC_SITE_URL ? `/data/${slug}/post_true_color.jpg` : null;
  return {
    title: `${title} | Córdoba wildfires`,
    description: sub,
    openGraph: { title, description: sub, type: "article", ...(image ? { images: [image] } : {}) },
  };
}

// Where each threshold falls on the scale drawn below, which ends at 0.86.
const SCALE_END = 0.86;

export default async function FirePage({ params }: Props) {
  const { slug } = await params;
  const { stats, validation, title, sub } = headline(slug);
  const { fire, thresholds } = stats;
  const { fires } = getOverview();
  const next = fires[(fires.findIndex((f) => f.slug === slug) + 1) % fires.length]!;

  const [topLeft, , bottomRight] = stats.image_coordinates;
  const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
  const imageHeight = Math.round(
    (1600 * (mercator(topLeft[1]) - mercator(bottomRight[1]))) / (((bottomRight[0] - topLeft[0]) * Math.PI) / 180),
  );

  const { pre, post } = fire.image_dates;
  const shape = validation.shape_vs_idecor;
  const farAway = validation.firms_viirs_snpp.over_1km_from_our_scar.count;
  const { idecor, conae } = validation.published;
  const conaeDate = conae?.as_of ?? post;

  const ticks = [thresholds.low.min, thresholds.moderate_low.min, thresholds.moderate_high.min, thresholds.high.min];
  const widths = ticks.map((t, i) => (ticks[i + 1] ?? SCALE_END) - t);
  const d = (value: number) => value.toFixed(2);

  const rows = [
    { source: "IDECOR, Province of Córdoba", ha: idecor.ha },
    ...(conae ? [{ source: "CONAE, national space agency", ha: conae.ha }] : []),
  ];
  const signed = (value: number) => `${Math.round(value) > 0 ? "+" : Math.round(value) < 0 ? "−" : ""}${num(Math.abs(value))} ha`;

  return (
    <>
      <nav aria-label="Fires" className="fire-nav">
        <Link href="/">All fires</Link>
        <Link href={`/fires/${next.slug}/`}>Next: {next.name.replace(/^Quebrada del /, "")}, {year(next.start_date)}</Link>
      </nav>
      <main>
        <Explorer
          key={slug}
          header={
            <header className="open-head">
              <h1>{title}</h1>
              <p className="lead">{sub}</p>
            </header>
          }
          areas={SEVERITY.map((s) => ({ ...s, ha: classHa(stats, s.key), label: num(classHa(stats, s.key)) }))}
          map={{
            base: `/data/${slug}`,
            coordinates: stats.image_coordinates,
            localities: stats.localities,
            beforeLabel: `Before, ${shortDate(pre)}`,
            afterLabel: `After, ${shortDate(post)}`,
            alt: `Satellite image of the area near ${fire.place} on ${longDate(post)}, after the fire.`,
            credit: `Contains modified Copernicus Sentinel data ${year(post)}`,
          }}
        />

        <section className="light">
          <div className="wrap two">
            <h2 className="title">{severityHeading(stats)}</h2>
            <div className="stack">
              <p className="body">
                Severity here means how much the ground changed as seen by the satellite, not how much damage was found on site. The scale is
                called dNBR: the higher the value, the bigger the change.
              </p>
              <figure className="scale-figure">
                <div
                  className="bars"
                  role="img"
                  aria-label={`dNBR scale. Below ${d(ticks[0]!)} is unburned, ${d(ticks[0]!)} to ${d(ticks[1]!)} low, ${d(ticks[1]!)} to ${d(ticks[2]!)} moderate-low, ${d(ticks[2]!)} to ${d(ticks[3]!)} moderate-high, and ${d(ticks[3]!)} or more is high.`}
                >
                  <div style={{ flex: `${ticks[0]! * 100} 1 0`, background: "#cfd6d2" }} />
                  {SEVERITY.map((s, i) => (
                    <div key={s.key} style={{ flex: `${widths[i]! * 100} 1 0`, background: s.color }} />
                  ))}
                </div>
                <div className="ticks" aria-hidden="true">
                  {ticks.map((t) => (
                    <span key={t} style={{ left: `${((t! / SCALE_END) * 100).toFixed(2)}%` }}>{d(t!)}</span>
                  ))}
                </div>
                <figcaption className="muted">From unburned (grey) to high severity (dark purple). {highSentence(stats)}</figcaption>
              </figure>
            </div>
          </div>
        </section>

        <section className="dark">
          <div className="wrap two">
            <div className="stack">
              <h2 className="title">{agreementHeading(shape.iou)}</h2>
              <p className="body">Of all the land marked as burned by this map or by IDECOR, both agree on {pct(shape.iou)}.</p>
              <ul className="legend">
                <li><span aria-hidden="true" style={{ background: "#c49b3c" }} />Both maps, {num(shape.both_ha)} ha</li>
                <li><span aria-hidden="true" style={{ background: "#3a95dc" }} />Only this map, {num(shape.only_ours_ha)} ha</li>
                <li><span aria-hidden="true" style={{ background: "#d8458f" }} />Only IDECOR, {num(shape.only_idecor_ha)} ha</li>
                {farAway > 0 && (
                  <li><span aria-hidden="true" className="dot" />Fire detections over 1 km away, {num(farAway)}</li>
                )}
              </ul>
              <p className="body">
                {hotspotSentence(validation)}
                {farAway > 0 ? " Detections far from the scar can belong to other fires." : ""}
              </p>
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              className="agreement"
              src={`/data/${slug}/agreement.jpg`}
              width={1600}
              height={imageHeight}
              loading="lazy"
              alt={`Agreement map of the area near ${fire.place}: burned ground marked by both maps, only by this map, and only by IDECOR.`}
            />
          </div>
        </section>

        <section>
          <div className="wrap two">
            <h2 className="title">{areaHeading(validation)}</h2>
            <table className="t">
              <thead>
                <tr>
                  <th scope="col" style={{ width: "46%" }}>Source</th>
                  <th scope="col" style={{ width: "28%" }}>Area</th>
                  <th scope="col" style={{ width: "26%" }}>Difference</th>
                </tr>
              </thead>
              <tbody>
                <tr className="strong">
                  <th scope="row">This map</th>
                  <td>{num(validation.our_total_ha)} ha</td>
                  <td />
                </tr>
                {rows.map((row) => (
                  <tr key={row.source}>
                    <th scope="row">{row.source}</th>
                    <td>{num(row.ha)} ha</td>
                    <td>{signed(validation.our_total_ha - row.ha)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="light">
          <div className="wrap stack" style={{ gap: 40 }}>
            <h2 className="title">How the map was made</h2>
            <ol className="steps">
              <li>
                <h3>1. Compare two dates</h3>
                <p>Two Sentinel-2 images: {longDate(pre)}, {before(daysBetween(pre, fire.start_date), "the fire")}, and {longDate(post)}.</p>
              </li>
              <li>
                <h3>2. Measure the change</h3>
                <p>Plants reflect near-infrared light. Burned ground reflects shortwave infrared. The Normalized Burn Ratio (NBR) compares the two, and its drop between dates is called dNBR.</p>
              </li>
              <li>
                <h3>3. Leave out bad pixels</h3>
                <p>Clouds, shadows, snow and water on either date are removed, using the scene classification that comes with the images.</p>
              </li>
              <li>
                <h3>4. Add up the area</h3>
                <p>Each pixel is 20 by 20 metres. Pixels with a dNBR of {d(ticks[0]!)} or more count as burned, and patches under {stats.min_patch_ha} hectares are dropped.</p>
              </li>
            </ol>
          </div>
        </section>

        <section>
          <div className="wrap two">
            <h2 className="title">What this map cannot tell you</h2>
            <ul className="limits">
              <li><p className="body"><strong>Severity is not checked on the ground.</strong> The classes use general USGS thresholds that are not calibrated for the vegetation of Córdoba.</p></li>
              <li><p className="body"><strong>It measures change, not damage.</strong> Anything else that changed between the two dates, such as ploughing, would also count.</p></li>
              <li><p className="body"><strong>The official map is not fully independent.</strong> IDECOR&apos;s map also comes from satellite images, so both maps can share the same blind spots.</p></li>
              <li><p className="body"><strong>The edges are uncertain.</strong> {edgeSentence(validation)}</p></li>
              <li><p className="body"><strong>Fire far outside the official outline is not counted.</strong> The search area is the official perimeter plus 1.2 km, so this comparison is not blind to the official map.</p></li>
            </ul>
          </div>
        </section>
      </main>

      <footer className="dark">
        <div className="wrap two">
          <div className="stack tight">
            <h2 className="title">Run it yourself</h2>
            <p className="body">The scripts download the images and reproduce every number on this page.</p>
            <a className="button" href={REPO}>View the code</a>
          </div>
          <div className="sources">
            <h3>Sources</h3>
            <p>Contains modified Copernicus Sentinel data {year(post)}, from Earth Search by Element 84.</p>
            <p>
              Official perimeter: <span lang="es">Dirección Gestión de Riesgos (Gobierno de Córdoba)</span> and IDECOR, CC BY-SA.{" "}
              <a href={idecor.url} hrefLang="es">
                {idecor.url.endsWith(".pdf") ? `${year(fire.start_date)} fire report (PDF, in Spanish)` : "IDECOR (in Spanish)"}
              </a>
            </p>
            {conae && (
              <p>
                Burned area on {longDate(conaeDate)}: <a href={conae.url} hrefLang="es">CONAE (in Spanish)</a>
              </p>
            )}
            <p>Fire detections: <a href="https://firms.modaps.eosdis.nasa.gov/">NASA FIRMS</a>, VIIRS S-NPP 375&nbsp;m.</p>
          </div>
        </div>
      </footer>
    </>
  );
}

// Sentences and headings that depend on the data, so that each page stays true.
import { capital, num, pct, word } from "./format";
import type { Stats, Validation } from "./types";

export const SEVERITY = [
  { key: "low", name: "Low", color: "#F6D55C" },
  { key: "moderate_low", name: "Moderate-low", color: "#F08A24" },
  { key: "moderate_high", name: "Moderate-high", color: "#C8321B" },
  { key: "high", name: "High", color: "#6A0F3C" },
] as const;

export function classHa(stats: Stats, key: string) {
  return stats.classes.find((c) => c.class === key)?.area_ha ?? 0;
}

/** "The day before it started", with `subject` as "it" or "the fire". */
export function before(days: number, subject: string) {
  if (days <= 0) return `the day ${subject} started`;
  if (days === 1) return `the day before ${subject} started`;
  return `${days} days before ${subject} started`;
}

export const after = (days: number) => (days === 1 ? "1 day after" : `${days} days after`);

export function severityHeading(stats: Stats) {
  const total = SEVERITY.reduce((sum, s) => sum + classHa(stats, s.key), 0);
  const gentle = classHa(stats, "low") + classHa(stats, "moderate_low");
  const share = Math.round((gentle / total) * 100);
  return share >= 50 ? `${share}% burned at low or moderate-low severity` : `${100 - share}% burned at moderate-high or high severity`;
}

export function highSentence(stats: Stats) {
  const ha = classHa(stats, "high");
  const total = SEVERITY.reduce((sum, s) => sum + classHa(stats, s.key), 0);
  if (ha <= 0) return "No hectares reach the high level.";
  if (ha / total >= 0.05) {
    return `${num(ha)} hectares, ${pct(ha / total)} of the burned area, reach the high level.`;
  }
  const amount = ha < 1 ? "less than 1 hectare reaches" : num(ha) === "1" ? "1 hectare reaches" : `${num(ha)} hectares reach`;
  return `Only ${amount} the high level. That could be real, if mostly shrub and grass burned, or a sign that these thresholds do not fit the local vegetation.`;
}

export function agreementHeading(iou: number) {
  if (iou >= 0.9) return "The official map covers almost the same ground";
  if (iou >= 0.8) return "The official map mostly agrees";
  return "The official map differs in places";
}

export function areaHeading(validation: Validation) {
  const ours = validation.our_total_ha;
  const official = [validation.published.idecor, validation.published.conae].filter((p) => p !== undefined);
  // The official figure furthest from ours.
  const furthest = official.reduce((a, b) => (Math.abs(b.ha - ours) > Math.abs(a.ha - ours) ? b : a));
  const difference = (furthest.ha - ours) / ours;
  if (Math.abs(difference) > 0.05) {
    return `The official figure is ${pct(Math.abs(difference))} ${difference > 0 ? "higher" : "lower"}`;
  }
  const values = [ours, ...official.map((p) => p.ha)];
  const spread = ((Math.max(...values) - Math.min(...values)) / Math.min(...values)) * 100;
  // The smallest figure with one decimal that is strictly above the spread.
  const bound = (Math.floor(spread * 10 + 1e-9) + 1) / 10;
  return `${capital(word(values.length))} measurements, less than ${bound}% apart`;
}

/** Share of the disagreeing area that lies within 40 m of agreed burned ground. */
export function nearEdgeShare(validation: Validation) {
  const { only_ours: a, only_idecor: b } = validation.disagreement;
  const total = a.ha + b.ha;
  if (total <= 0) return null;
  return (a.ha * a.share_within_40m_of_agreed + b.ha * b.share_within_40m_of_agreed) / total;
}

export function edgeSentence(validation: Validation) {
  const share = nearEdgeShare(validation);
  if (share === null) return "Small differences in where the line falls can change the total.";
  const where = "within 40 metres of ground that both maps mark as burned";
  if (share >= 0.5) return `${pct(share)} of the area where this map and IDECOR disagree is ${where}.`;
  return `Only ${pct(share)} of the area where this map and IDECOR disagree is ${where}, so they also differ away from the edges.`;
}

export function hotspotSentence(validation: Validation) {
  const { count, within_375m } = validation.firms_viirs_snpp.in_aoi;
  if (count === 0) return "NASA satellites made no fire detections in the search area between the two dates.";
  return `NASA satellites made ${num(count)} fire ${count === 1 ? "detection" : "detections"} in the search area between the two dates. ${pct(within_375m)} ${count === 1 ? "is" : "are"} on the burn scar or within 375 metres of it, about one pixel of that sensor.`;
}

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];

export const num = (value: number) => Math.round(value).toLocaleString("en-US");

/** 0.956 -> "95.6%". Only a share of exactly 1 reads "100%"; smaller ones never round up to it. */
export const pct = (share: number) => (share === 1 ? "100%" : `${Math.min(share * 100, 99.9).toFixed(1)}%`);

export const word = (n: number) => WORDS[n] ?? String(n);
export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function parts(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  return { year: year!, month: month!, day: day! };
}

export const year = (iso: string) => parts(iso).year;

export function longDate(iso: string) {
  const d = parts(iso);
  return `${d.day} ${MONTHS[d.month - 1]} ${d.year}`;
}

export function shortDate(iso: string) {
  const d = parts(iso);
  return `${d.day} ${MONTHS[d.month - 1]!.slice(0, 3)} ${d.year}`;
}

export function monthYear(iso: string) {
  const d = parts(iso);
  return `${MONTHS[d.month - 1]} ${d.year}`;
}

export function daysBetween(from: string, to: string) {
  return Math.round((Date.parse(to.slice(0, 10)) - Date.parse(from.slice(0, 10))) / 86_400_000);
}

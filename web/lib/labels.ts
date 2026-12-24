// Places the fire names on the province map so that no two labels overlap.
import type { FireSummary } from "./types";

type Box = { x0: number; y0: number; x1: number; y1: number };
export type Label = { slug: string; name: string; x: number; y: number; anchor: "start" | "middle" | "end" };

const SIZE = 14;
const PAD = 6; // margin of the SVG view box around the province

const overlap = (a: Box, b: Box) =>
  Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) * Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));

function bounds(path: string): Box {
  const n = (path.match(/-?\d+(\.\d+)?/g) ?? []).map(Number);
  const xs = n.filter((_, i) => i % 2 === 0);
  const ys = n.filter((_, i) => i % 2 === 1);
  return { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) };
}

export function placeLabels(fires: FireSummary[], width: number, height: number): Label[] {
  const shapes = fires.map((f) => bounds(f.location.path));
  const placed: Box[] = [];
  return fires.map((fire, i) => {
    const s = shapes[i]!;
    const cx = (s.x0 + s.x1) / 2;
    const cy = (s.y0 + s.y1) / 2;
    const w = fire.name.length * SIZE * 0.6;
    let best: { label: Label; box: Box; cost: number } | undefined;
    for (let gap = 4; gap <= 64; gap += 6) {
      const candidates: Label[] = (
        [
          [s.x1 + gap, cy + 5, "start"],
          [s.x0 - gap, cy + 5, "end"],
          [cx, s.y0 - gap, "middle"],
          [cx, s.y1 + gap + 10, "middle"],
          [s.x1 + gap, s.y0 - gap + 4, "start"],
          [s.x1 + gap, s.y1 + gap + 8, "start"],
          [s.x0 - gap, s.y0 - gap + 4, "end"],
          [s.x0 - gap, s.y1 + gap + 8, "end"],
        ] as const
      ).map(([x, y, anchor]) => ({ slug: fire.slug, name: fire.name, x, y, anchor }));
      for (const label of candidates) {
        const x0 = label.anchor === "start" ? label.x : label.anchor === "end" ? label.x - w : label.x - w / 2;
        const box = { x0, y0: label.y - SIZE, x1: x0 + w, y1: label.y + 4 };
        const outside = box.x0 < -PAD || box.y0 < -PAD || box.x1 > width + PAD || box.y1 > height + PAD;
        // Labels on labels are ruled out first, labels on fires second, distance last.
        const cost =
          placed.reduce((sum, p) => sum + overlap(box, p), 0) * 1000 +
          shapes.reduce((sum, p) => sum + overlap(box, p), 0) * 10 +
          (outside ? 1e9 : 0) +
          gap;
        if (!best || cost < best.cost) best = { label, box, cost };
      }
    }
    placed.push(best!.box);
    return best!.label;
  });
}

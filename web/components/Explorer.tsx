"use client";

import { useCallback, useState } from "react";
import CompareMap, { type MapProps } from "./CompareMap";
import { SEVERITY } from "@/lib/copy";

export type ClassKey = (typeof SEVERITY)[number]["key"];
export type Hidden = Partial<Record<ClassKey, boolean>>;

type Props = {
  header: React.ReactNode;
  areas: { key: ClassKey; name: string; color: string; ha: number; label: string }[];
  map: Omit<MapProps, "pos" | "setPos" | "hidden" | "onFail">;
};

const VIEWS = [
  { label: "Before", pos: 100 },
  { label: "Compare", pos: 50 },
  { label: "After", pos: 0 },
];

/** Opening section of a fire page: headline, map and the severity key that drives it. */
export default function Explorer({ header, areas, map }: Props) {
  // pos is the share of the width, from the left, that shows the "before" image.
  const [pos, setPos] = useState(50);
  const [hidden, setHidden] = useState<Hidden>({});
  const [failed, setFailed] = useState(false);
  const onFail = useCallback(() => setFailed(true), []);

  const mode = pos >= 100 ? "Before" : pos <= 0 ? "After" : "Compare";
  const anyShown = areas.some((a) => !hidden[a.key]);
  const max = Math.max(...areas.map((a) => a.ha), 1);
  // There is no severity on the "before" image, so changing it goes back to comparing.
  const leaveBefore = () => setPos((p) => (p >= 100 ? 50 : p));

  return (
    <section className="open">
      {header}
      <div className="open-map">
        {!failed && (
          <div className="views" role="group" aria-label="Map view">
            {VIEWS.map((view) => (
              <button key={view.label} type="button" aria-pressed={mode === view.label} onClick={() => setPos(view.pos)}>
                {view.label}
              </button>
            ))}
            <button
              type="button"
              className="plain"
              onClick={() => {
                setHidden(anyShown ? Object.fromEntries(areas.map((a) => [a.key, true])) : {});
                leaveBefore();
              }}
            >
              {anyShown ? "Hide severity" : "Show severity"}
            </button>
          </div>
        )}
        <CompareMap {...map} pos={pos} setPos={setPos} hidden={hidden} onFail={onFail} />
      </div>
      <div className="open-key">
        <h2>Burn severity in hectares</h2>
        <div className="keys">
          {areas.map((area) => {
            const on = !hidden[area.key];
            return (
              <button
                key={area.key}
                type="button"
                className="keybtn"
                aria-pressed={on}
                disabled={failed}
                onClick={() => {
                  setHidden((h) => ({ ...h, [area.key]: !h[area.key] }));
                  leaveBefore();
                }}
              >
                <span aria-hidden="true" className="swatch" style={{ background: on ? area.color : "transparent" }} />
                <span className="key-name">
                  {area.name}
                  <span aria-hidden="true" className="key-bar" style={{ width: `${((area.ha / max) * 100).toFixed(1)}%`, background: area.color }} />
                </span>
                <span className="key-ha">{area.label}</span>
              </button>
            );
          })}
        </div>
        {!failed && <p className="muted">Select a level to hide it or show it on the map.</p>}
      </div>
    </section>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import type { Label } from "@/lib/labels";
import type { FireSummary, Shape } from "@/lib/types";
import { longDate, num } from "@/lib/format";

type Props = {
  header: React.ReactNode;
  text: React.ReactNode;
  fires: FireSummary[];
  province: Shape;
  labels: Label[];
  mapLabel: string;
};

/** The silhouettes and the province map share which fire is highlighted. */
export default function HomeFires({ header, text, fires, province, labels, mapLabel }: Props) {
  const [hover, setHover] = useState<string | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const active = hover ?? focus;

  return (
    <>
      <section className="home-open">
        {header}
        <div className="fires units">
          <ul className="strip">
            {fires.map((fire) => {
              const w = +(fire.silhouette.width_km * 10).toFixed(1);
              const h = +(fire.silhouette.height_km * 10).toFixed(1);
              return (
                <li key={fire.slug} style={{ width: `calc(var(--u)*${w})` }}>
                  <Link
                    className="f"
                    href={`/fires/${fire.slug}/`}
                    onMouseEnter={() => setHover(fire.slug)}
                    onMouseLeave={() => setHover(null)}
                    onFocus={() => setFocus(fire.slug)}
                    onBlur={() => setFocus(null)}
                  >
                    <svg aria-hidden="true" viewBox={`0 0 ${w} ${h}`} style={{ width: `calc(var(--u)*${w})`, height: `calc(var(--u)*${h})` }}>
                      <path fillRule="evenodd" d={fire.silhouette.path} />
                    </svg>
                    <span className="cap">
                      <span className="n">{fire.name}</span>{" "}
                      <span className="ha">{num(fire.idecor_ha)} ha</span>{" "}
                      <span className="date">{longDate(fire.start_date)}</span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
          <div className="ruler">
            <span aria-hidden="true" />
            10 km
          </div>
        </div>
      </section>
      <section className="light">
        <div className="wrap two">
          <svg className="province" role="img" aria-label={mapLabel} viewBox={`-6 -6 ${Math.ceil(province.width_km) + 12} ${Math.ceil(province.height_km) + 12}`}>
            <path d={province.path} fill="#dfe5e1" stroke="#7d8983" strokeWidth="1.5" strokeLinejoin="round" />
            {fires.map((fire) => (
              <path key={fire.slug} data-fire={fire.slug} className={active === fire.slug ? "on" : undefined} fillRule="evenodd" d={fire.location.path} fill="#c8321b" />
            ))}
            {labels.map((label) => (
              <text key={label.slug} className={active === label.slug ? "on" : undefined} x={label.x} y={label.y} textAnchor={label.anchor}>
                {label.name}
              </text>
            ))}
          </svg>
          {text}
        </div>
      </section>
    </>
  );
}

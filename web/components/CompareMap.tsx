"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Map as MapLibre, StyleSpecification } from "maplibre-gl";
import { SEVERITY } from "@/lib/copy";
import type { Corner, Locality } from "@/lib/types";
import type { Hidden } from "./Explorer";

export type MapProps = {
  base: string; // folder with this fire's files under public/
  coordinates: [Corner, Corner, Corner, Corner];
  localities: Locality[];
  beforeLabel: string;
  afterLabel: string;
  alt: string;
  credit: string;
  pos: number;
  setPos: (pos: number) => void;
  hidden: Hidden;
  onFail: () => void;
};

type Status = "loading" | "ready" | "failed";

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const inverseY = (y: number) => ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI;

function extent([topLeft, , bottomRight]: MapProps["coordinates"]) {
  const [west, north] = topLeft;
  const [east, south] = bottomRight;
  const width = (east - west) / 360; // share of the Mercator world
  const height = (mercatorY(north) - mercatorY(south)) / (2 * Math.PI);
  const center: [number, number] = [(west + east) / 2, inverseY((mercatorY(north) + mercatorY(south)) / 2)];
  return { west, south, east, north, width, height, center };
}

type Rect = { x0: number; y0: number; x1: number; y1: number };
const hits = (a: Rect, b: Rect) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;

export default function CompareMap(props: MapProps) {
  const { base, coordinates, localities, pos, setPos, hidden, onFail } = props;
  const box = useRef<HTMLDivElement>(null);
  const beforeEl = useRef<HTMLDivElement>(null);
  const afterEl = useRef<HTMLDivElement>(null);
  const maps = useRef<{ before: MapLibre; after: MapLibre } | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [severity, setSeverity] = useState<"waiting" | "added" | "failed">("waiting");
  const [scale, setScale] = useState<{ km: number; width: number } | null>(null);
  const geo = extent(coordinates);
  const wh = geo.width / geo.height;

  // Locality labels sit above both maps. Show the ones that fit without overlapping.
  const place = useCallback(() => {
    const map = maps.current?.after;
    const root = box.current;
    if (!map || !root) return;
    const frame = root.getBoundingClientRect();
    const taken: Rect[] = [...root.querySelectorAll<HTMLElement>("[data-obstacle]")].map((el) => {
      const r = el.getBoundingClientRect();
      return { x0: r.left - frame.left, y0: r.top - frame.top, x1: r.right - frame.left, y1: r.bottom - frame.top };
    });
    root.querySelectorAll<HTMLElement>(".place").forEach((el, i) => {
      const locality = localities[i]!;
      const p = map.project([locality.lon, locality.lat]);
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      const rect = [false, true]
        .map((left) => ({ left, x0: left ? p.x - w + 4 : p.x - 4, y0: p.y - h / 2, x1: left ? p.x + 4 : p.x - 4 + w, y1: p.y + h / 2 }))
        .find((r) => r.x0 >= 2 && r.y0 >= 2 && r.x1 <= frame.width - 2 && r.y1 <= frame.height - 2 && !taken.some((t) => hits(r, t)));
      el.style.visibility = rect ? "visible" : "hidden";
      if (!rect) return;
      el.style.flexDirection = rect.left ? "row-reverse" : "row";
      el.style.transform = `translate(${rect.x0}px, ${rect.y0}px)`;
      taken.push(rect);
    });
  }, [localities]);

  useEffect(() => {
    let disposed = false;
    let observer: ResizeObserver | undefined;
    const created: MapLibre[] = [];

    const fail = () => {
      if (disposed) return;
      setStatus("failed");
      onFail();
    };

    async function start() {
      if (!document.createElement("canvas").getContext("webgl2")) return fail();
      const maplibre = await import("maplibre-gl");
      if (disposed) return;
      maplibre.setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const touch = window.matchMedia("(pointer: coarse)").matches;
      const fitZoom = (el: HTMLElement) =>
        Math.log2(Math.max(el.clientWidth / (512 * geo.width), el.clientHeight / (512 * geo.height)));

      const create = (el: HTMLDivElement, image: string) => {
        const style: StyleSpecification = {
          version: 8,
          sources: { photo: { type: "image", url: `${base}/${image}`, coordinates } },
          layers: [
            { id: "background", type: "background", paint: { "background-color": "#4a443d" } },
            { id: "photo", type: "raster", source: "photo", paint: { "raster-fade-duration": 0 } },
          ],
        };
        const zoom = fitZoom(el);
        const map = new maplibre.Map({
          container: el,
          style,
          center: geo.center,
          zoom,
          minZoom: zoom,
          maxZoom: zoom + 3,
          maxBounds: [geo.west, geo.south, geo.east, geo.north],
          renderWorldCopies: false,
          attributionControl: false,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          maxPitch: 0,
          cooperativeGestures: touch,
          fadeDuration: reduced ? 0 : 200,
        });
        map.touchZoomRotate.disableRotation();
        map.keyboard.disableRotation();
        created.push(map);
        return map;
      };

      const afterNode = afterEl.current!;
      const after = create(afterNode, "post_true_color.jpg");
      const before = create(beforeEl.current!, "pre_true_color.jpg");
      maps.current = { before, after };
      after.getCanvas().setAttribute("aria-label", "Map. Arrow keys move it, plus and minus zoom.");
      // One tab stop is enough: both maps always move together.
      before.getCanvas().setAttribute("tabindex", "-1");
      before.getCanvas().setAttribute("aria-label", "Map before the fire");

      let syncing = false;
      const follow = (from: MapLibre, to: MapLibre) =>
        from.on("move", () => {
          if (syncing) return;
          syncing = true;
          to.jumpTo({ center: from.getCenter(), zoom: from.getZoom() });
          syncing = false;
        });
      follow(after, before);
      follow(before, after);

      const measure = () => {
        const metres = (Math.cos((after.getCenter().lat * Math.PI) / 180) * 40075016.686) / (512 * 2 ** after.getZoom());
        const room = afterNode.clientWidth * 0.3;
        const km = [20, 10, 5, 2, 1, 0.5, 0.2].find((k) => (k * 1000) / metres <= room) ?? 0.2;
        setScale({ km, width: (km * 1000) / metres });
      };
      after.on("move", () => {
        measure();
        place();
      });
      measure();

      observer = new ResizeObserver(() => {
        if (disposed || !afterNode.clientWidth) return;
        const fitted = after.getZoom() <= after.getMinZoom() + 0.01;
        const zoom = fitZoom(afterNode);
        for (const map of [after, before]) {
          map.resize();
          map.setMaxZoom(zoom + 3);
          map.setMinZoom(zoom);
          if (fitted) map.jumpTo({ center: geo.center, zoom });
        }
        measure();
        place();
      });
      observer.observe(box.current!);

      let loaded = 0;
      for (const map of [after, before]) {
        map.on("error", (event) => {
          const source = (event as { sourceId?: string }).sourceId;
          if (source === "severity") setSeverity("failed");
          else if (loaded < 2) fail();
          else console.warn(event.error);
        });
        map.once("load", () => {
          if (disposed || ++loaded < 2) return;
          setStatus("ready");
          place();
          // Severity is large, so it is fetched once the photos are on screen.
          after.addSource("severity", { type: "geojson", data: `${base}/severity.geojson` });
          for (const s of SEVERITY) {
            after.addLayer({
              id: s.key,
              type: "fill",
              source: "severity",
              filter: ["==", ["get", "class"], s.key],
              paint: { "fill-color": s.color, "fill-opacity": 0.9 },
            });
          }
          setSeverity("added");
        });
      }
      // A photo that fails to download does not always raise a map error.
      for (const image of ["pre_true_color.jpg", "post_true_color.jpg"]) {
        const probe = new Image();
        probe.onerror = fail;
        probe.src = `${base}/${image}`;
      }
    }

    start().catch((error) => {
      console.warn(error);
      fail();
    });

    return () => {
      disposed = true;
      observer?.disconnect();
      maps.current = null;
      created.forEach((map) => map.remove());
    };
    // The files and extent of a page never change while it is mounted.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, onFail, place]);

  useEffect(() => {
    const after = maps.current?.after;
    if (severity !== "added" || !after) return;
    for (const s of SEVERITY) after.setLayoutProperty(s.key, "visibility", hidden[s.key] ? "none" : "visible");
  }, [hidden, severity]);

  useEffect(place, [pos, status, scale, place]);

  const zoomBy = (step: number) => maps.current?.after.easeTo({ zoom: maps.current.after.getZoom() + step });

  const drag = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!event.currentTarget.hasPointerCapture(event.pointerId) || !box.current) return;
    const r = box.current.getBoundingClientRect();
    setPos(Math.round(Math.min(100, Math.max(0, ((event.clientX - r.left) / r.width) * 100))));
  };

  const keys = (event: React.KeyboardEvent) => {
    const next = {
      ArrowLeft: pos - 5,
      ArrowDown: pos - 5,
      ArrowRight: pos + 5,
      ArrowUp: pos + 5,
      PageDown: pos - 20,
      PageUp: pos + 20,
      Home: 0,
      End: 100,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setPos(Math.min(100, Math.max(0, next)));
  };

  const failed = status === "failed";

  return (
    <div ref={box} className="mapbox" style={{ "--wh": wh.toFixed(4) } as React.CSSProperties}>
      {status !== "ready" && (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="photo" src={`${base}/post_true_color.jpg`} alt={props.alt} style={{ zIndex: failed ? 2 : 0 }} />
      )}
      {!failed && (
        <>
          <div className="layer" style={{ zIndex: 1, visibility: status === "ready" ? "visible" : "hidden" }}>
            <div ref={afterEl} />
          </div>
          <div className="layer" style={{ zIndex: 2, clipPath: `inset(0 ${100 - pos}% 0 0)`, visibility: status === "ready" ? "visible" : "hidden" }}>
            <div ref={beforeEl} />
          </div>
        </>
      )}
      {status === "loading" && <p className="status loading" role="status">Loading map…</p>}
      {failed && <p className="status low" role="status">The map could not be shown. This is the satellite image after the fire.</p>}
      {severity === "failed" && !failed && <p className="status low" role="status">The severity layer could not be loaded.</p>}

      {!failed && status === "ready" && (
        <>
          <div className="overlay" aria-hidden="true">
            {localities.map((l) => (
              <span className="place" key={l.name} lang="es">
                <i />
                <b>{l.name}</b>
              </span>
            ))}
            <span className="tag" data-obstacle style={{ left: 12, opacity: pos > 30 ? 1 : 0 }}>{props.beforeLabel}</span>
            <span className="tag" data-obstacle style={{ right: 12, opacity: pos < 70 ? 1 : 0 }}>{props.afterLabel}</span>
            {scale && (
              <div className="scalebar" data-obstacle style={{ width: scale.width }}>
                {scale.km} km<span />
              </div>
            )}
          </div>
          <div className="zoom" data-obstacle role="group" aria-label="Zoom">
            <button type="button" aria-label="Zoom in" onClick={() => zoomBy(0.75)}>+</button>
            <button type="button" aria-label="Zoom out" onClick={() => zoomBy(-0.75)}>−</button>
          </div>
          <div className="divider" aria-hidden="true" style={{ left: `${pos}%` }} />
          <div
            className="handle"
            data-obstacle
            role="slider"
            tabIndex={0}
            aria-label="Compare before and after"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pos}
            aria-valuetext={`${pos}% before, ${100 - pos}% after`}
            style={{ left: `clamp(24px, ${pos}%, calc(100% - 24px))` }}
            onKeyDown={keys}
            onPointerDown={(e) => {
              e.preventDefault();
              e.currentTarget.focus({ preventScroll: true });
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerMove={drag}
          >
            <svg width="48" height="48" viewBox="0 0 48 48" aria-hidden="true">
              <circle cx="24" cy="24" r="22" fill="#fff" stroke="#1c2321" strokeWidth="2" />
              <path d="M19 16l-8 8 8 8M29 16l8 8-8 8" fill="none" stroke="#1c2321" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        </>
      )}
      <div className="overlay" style={{ zIndex: 4 }}>
        <div className="credit" data-obstacle>{props.credit}</div>
      </div>
      <noscript>
        <style>{".status.loading{display:none}"}</style>
      </noscript>
    </div>
  );
}

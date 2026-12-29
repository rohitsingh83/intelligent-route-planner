import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { Circle, MapContainer, Marker, Polyline, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { decode, type City, type LatLon, type Live } from "./api";
import type { RoadMap } from "./basemap";

export type Line = { key: string; line: string; color: string; strong?: boolean; onPick?: () => void };
export type Pin = { key: string; at: LatLon; text: string; tone: "from" | "to" | "stop" | "charge"; label?: string; onMove?: (p: LatLon) => void };
export type Dots = { order: number[]; upto: number; color: string } | null;
export type Tool = "point" | "close" | "jam" | "toll";

function Base({ roads, credit }: { roads: RoadMap; credit: string }) {
  const map = useMap();
  useEffect(() => { const l = roads.layer(credit); l.addTo(map); return () => { l.remove(); }; }, [map, roads, credit]);
  return null;
}

/** Junctions a search has finished with, painted in the order it reached them. */
function Explored({ roads, dots }: { roads: RoadMap; dots: Dots }) {
  const map = useMap();
  const canvas = useMemo(() => L.DomUtil.create("canvas", "explored") as HTMLCanvasElement, []);
  useEffect(() => { map.getPanes().overlayPane.appendChild(canvas); return () => canvas.remove(); }, [map, canvas]);
  useEffect(() => {
    const paint = () => {
      const size = map.getSize(), ratio = window.devicePixelRatio || 1;
      L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
      canvas.width = size.x * ratio; canvas.height = size.y * ratio;
      canvas.style.width = `${size.x}px`; canvas.style.height = `${size.y}px`;
      if (!dots) return;
      const c = canvas.getContext("2d")!, s = 2 ** map.getZoom(), o = map.getPixelBounds().min!;
      c.scale(ratio, ratio);
      const r = Math.max(1.3, map.getZoom() - 10.6), fresh = Math.max(0, dots.upto - Math.max(60, dots.order.length * 0.03));
      const put = (from: number, to: number, color: string, alpha: number) => {
        c.fillStyle = color; c.globalAlpha = alpha; c.beginPath();
        for (let i = from; i < to; i++) {
          const n = dots.order[i], x = roads.nodes[2 * n] * s - o.x, y = roads.nodes[2 * n + 1] * s - o.y;
          if (x > -9 && y > -9 && x < size.x + 9 && y < size.y + 9) c.rect(x - r / 2, y - r / 2, r, r);
        }
        c.fill();
      };
      put(0, Math.floor(fresh), dots.color, 0.55);
      put(Math.floor(fresh), dots.upto, "#16241e", 0.95);
    };
    paint();
    map.on("moveend zoomend resize", paint);
    return () => { map.off("moveend zoomend resize", paint); };
  }, [map, canvas, roads, dots]);
  return null;
}

function Clicks({ onClick }: { onClick: (at: L.LatLng, zoom: number) => void }) {
  const map = useMapEvents({ click: (e) => onClick(e.latlng, map.getZoom()) });
  return null;
}

export type FitTo = { id: string; lines: string[] };
function Fit({ to }: { to: FitTo }) {
  const map = useMap(), done = useRef("");
  useEffect(() => {
    if (done.current === to.id) return;
    const pts = to.lines.flatMap(decode);
    if (pts.length < 2) return;
    done.current = to.id;
    map.fitBounds(L.latLngBounds(pts), { paddingTopLeft: [32, 100], paddingBottomRight: [32, 32], maxZoom: 17 });
  });
  useEffect(() => {
    const o = new ResizeObserver(() => map.invalidateSize());
    o.observe(map.getContainer());
    return () => o.disconnect();
  }, [map]);
  return null;
}

function PinMarker({ p }: { p: Pin }) {
  const icon = useMemo(() => {
    const el = document.createElement("div");
    el.className = `pin ${p.tone}`;
    if (p.tone === "charge") el.innerHTML = '<svg viewBox="0 0 12 16" width="10"><path d="M7 0 1 9h4l-1 7 7-10H7z" fill="currentColor"/></svg>';
    else el.textContent = p.text;
    return L.divIcon({ className: "", iconSize: [0, 0], html: el });
  }, [p.tone, p.text]);
  return (
    <Marker position={[p.at.lat, p.at.lon]} icon={icon} draggable={!!p.onMove} alt={p.label ?? p.text}
      zIndexOffset={p.tone === "charge" ? 0 : 500}
      eventHandlers={{ dragend: (e) => { const q = e.target.getLatLng(); p.onMove?.({ lat: q.lat, lon: q.lng }); } }}>
      {p.label && <Tooltip direction="top" offset={[0, -34]}>{p.label}</Tooltip>}
    </Marker>
  );
}

export default function MapView({ city, roads, lines, pins, dots, live, fit, tool, onClick }: {
  city: City; roads: RoadMap; lines: Line[]; pins: Pin[]; dots: Dots; live: Live; fit: FitTo; tool: Tool;
  onClick: (at: L.LatLng, zoom: number) => void;
}) {
  const latlngs = (r: number) => {
    const a = roads.roads[r], out: L.LatLng[] = [];
    for (let i = 0; i < a.length; i += 2) out.push(L.CRS.EPSG3857.pointToLatLng(L.point(a[i], a[i + 1]), 0));
    return out;
  };
  const marked: [number, string][] = [
    ...live.closed.map((r): [number, string] => [r, "#c22f1d"]),
    ...Object.keys(live.jams).map((r): [number, string] => [+r, "#e06c00"]),
    ...Object.keys(live.tolls).map((r): [number, string] => [+r, "#7a3fb0"]),
  ];
  // Dotted link from a pin to the road where the drive begins or ends.
  const main = lines.filter((l) => l.strong && l.line).map((l) => decode(l.line)), ends: [string, [number, number], [number, number]][] = [];
  const a = pins.find((p) => p.tone === "from"), b = pins.find((p) => p.tone === "to");
  if (main.length && a) ends.push(["a", [a.at.lat, a.at.lon], main[0][0]]);
  if (main.length && b) ends.push(["b", [b.at.lat, b.at.lon], main[0][main[0].length - 1]]);
  return (
    <MapContainer center={city.center} zoom={city.zoom} minZoom={11} maxZoom={19} zoomControl={false}
      className={`map ${tool === "point" ? "" : "editing"}`} preferCanvas={false}>
      <Base roads={roads} credit={city.credit} />
      <Clicks onClick={onClick} />
      <Fit to={fit} />
      <Explored roads={roads} dots={dots} />
      {city.zone && live.zone_fee > 0 && (
        <Circle center={[city.zone.lat, city.zone.lon]} radius={city.zone.radius_m} interactive={false}
          pathOptions={{ color: "#7a3fb0", weight: 2, dashArray: "6 6", fillColor: "#7a3fb0", fillOpacity: 0.07 }} />
      )}
      {[...lines].sort((a, b) => +!!a.strong - +!!b.strong).map((l) => {
        const pts = decode(l.line), id = `${l.key}${l.strong ? "s" : ""}${l.onPick ? "p" : ""}${l.line.length}${l.line.slice(-12)}`;
        const on = l.onPick ? { click: (e: L.LeafletMouseEvent) => { L.DomEvent.stopPropagation(e); l.onPick!(); } } : {};
        return [
          <Polyline key={`${id}c`} positions={pts} interactive={!!l.onPick} eventHandlers={on}
            pathOptions={{ color: "#fff", weight: l.strong ? 10 : 7, opacity: l.strong ? 1 : 0.8 }} />,
          <Polyline key={id} positions={pts} interactive={!!l.onPick} eventHandlers={on}
            pathOptions={{ color: l.color, weight: l.strong ? 6 : 4, opacity: l.strong ? 1 : 0.6 }} />,
        ];
      })}
      {ends.map(([k, a, b]) => <Polyline key={k + b.join()} positions={[a, b]} interactive={false} pathOptions={{ color: "#16241e", weight: 3, dashArray: "1 7" }} />)}
      {marked.map(([r, color]) => (
        <Polyline key={`m${r}${color}`} positions={latlngs(r)} interactive={false}
          pathOptions={{ color, weight: 8, opacity: 0.9, dashArray: color === "#c22f1d" ? "4 9" : undefined, lineCap: "butt" }} />
      ))}
      {pins.map((p) => <PinMarker key={p.key} p={p} />)}
    </MapContainer>
  );
}

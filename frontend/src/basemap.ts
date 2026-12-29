import L from "leaflet";
import { decode, type Network } from "./api";

/** Draws the whole map from our own road data, so no tile server is needed. */

const STYLE: Record<string, [width: number, fill: string, rank: number]> = {
  living_street: [0.9, "#ffffff", 0], residential: [1, "#ffffff", 0], unclassified: [1.2, "#ffffff", 1],
  tertiary: [2, "#ffffff", 2], secondary: [2.6, "#fff3c4", 3], primary: [3.3, "#ffe08a", 4],
  trunk: [3.8, "#ffcf5c", 5], motorway: [4.2, "#ffbf3d", 6],
};
const CELL = 256 / 2 ** 14; // index cell: one zoom-14 tile, in zoom-0 pixels
const flat = (pts: [number, number][]) => {
  const out = new Float64Array(pts.length * 2);
  pts.forEach((p, i) => { const q = L.CRS.EPSG3857.latLngToPoint(L.latLng(p), 0); out[2 * i] = q.x; out[2 * i + 1] = q.y; });
  return out;
};
const box = (a: Float64Array) => {
  const b = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < a.length; i += 2) {
    b[0] = Math.min(b[0], a[i]); b[1] = Math.min(b[1], a[i + 1]); b[2] = Math.max(b[2], a[i]); b[3] = Math.max(b[3], a[i + 1]);
  }
  return b;
};
type Label = { x: number; y: number; angle: number; text: string; half: number };

export class RoadMap {
  roads: Float64Array[];
  nodes: Float64Array;
  private land: { kind: string; a: Float64Array; b: number[] }[];
  private cells = new Map<string, number[]>();
  private labels = new Map<number, Label[]>();

  constructor(private net: Network) {
    this.roads = net.lines.map((l) => flat(decode(l)));
    this.nodes = flat(net.nodes);
    this.land = net.land.map((s) => { const a = flat(decode(s.p)); return { kind: s.k, a, b: box(a) }; });
    this.roads.forEach((a, r) => {
      const b = box(a);
      this.eachCell(b, (k) => { const c = this.cells.get(k); if (c) c.push(r); else this.cells.set(k, [r]); });
    });
  }

  private eachCell(b: number[], f: (key: string) => void) {
    for (let x = Math.floor(b[0] / CELL); x <= Math.floor(b[2] / CELL); x++)
      for (let y = Math.floor(b[1] / CELL); y <= Math.floor(b[3] / CELL); y++) f(`${x},${y}`);
  }

  private near(b: number[]) {
    const found = new Set<number>();
    this.eachCell(b, (k) => this.cells.get(k)?.forEach((r) => found.add(r)));
    return found;
  }

  name(r: number) { return this.net.names[r]; }

  /** Is there a junction near enough to route from? Mirrors the server's 1.5 km limit. */
  covers(p: { lat: number; lon: number }) {
    return this.net.nodes.some(([a, b]) => Math.abs(a - p.lat) < 0.013 && L.latLng(a, b).distanceTo([p.lat, p.lon]) < 1450);
  }

  /** The road closest to a click, or null when none is within `px` screen pixels. */
  roadAt(at: L.LatLng, zoom: number, px = 14): number | null {
    const p = L.CRS.EPSG3857.latLngToPoint(at, 0), reach = px / 2 ** zoom;
    let best: number | null = null, bestD = reach * reach;
    for (const r of this.near([p.x - reach, p.y - reach, p.x + reach, p.y + reach])) {
      const a = this.roads[r];
      for (let i = 0; i + 3 < a.length; i += 2) {
        const dx = a[i + 2] - a[i], dy = a[i + 3] - a[i + 1], len = dx * dx + dy * dy;
        const t = len ? Math.max(0, Math.min(1, ((p.x - a[i]) * dx + (p.y - a[i + 1]) * dy) / len)) : 0;
        const d = (a[i] + t * dx - p.x) ** 2 + (a[i + 1] + t * dy - p.y) ** 2;
        if (d < bestD) { bestD = d; best = r; }
      }
    }
    return best;
  }

  private labelsAt(z: number) {
    let out = this.labels.get(z);
    if (out) return out;
    out = [];
    const s = 2 ** z, taken = new Map<string, true>(), names = new Map<string, [number, number][]>();
    const order = this.net.names.map((_, r) => r).filter((r) => this.net.names[r] && STYLE[this.net.class[r]][2] >= (z >= 16 ? 0 : z >= 15 ? 2 : 3));
    order.sort((a, b) => STYLE[this.net.class[b]][2] - STYLE[this.net.class[a]][2]);
    for (const r of order) {
      const a = this.roads[r], text = this.net.names[r], half = text.length * 3.1 + 4;
      let from = 0, longest = 0;
      for (let i = 0; i + 3 < a.length; i += 2) {
        const len = Math.hypot(a[i + 2] - a[i], a[i + 3] - a[i + 1]);
        if (len > longest) { longest = len; from = i; }
      }
      if (longest * s < half * 1.5) continue;
      const x = (a[from] + a[from + 2]) / 2 * s, y = (a[from + 1] + a[from + 3]) / 2 * s;
      if (names.get(text)?.some(([u, v]) => Math.hypot(u - x, v - y) < 420)) continue;
      let angle = Math.atan2(a[from + 3] - a[from + 1], a[from + 2] - a[from]);
      if (Math.abs(angle) > Math.PI / 2) angle += Math.PI;
      const spots: string[] = [];
      for (let t = -half; t <= half; t += 12) spots.push(`${Math.round((x + Math.cos(angle) * t) / 18)},${Math.round((y + Math.sin(angle) * t) / 18)}`);
      if (spots.some((k) => taken.has(k))) continue;
      spots.forEach((k) => taken.set(k, true));
      names.set(text, [...(names.get(text) ?? []), [x, y]]);
      out.push({ x, y, angle, text, half });
    }
    this.labels.set(z, out);
    return out;
  }

  draw(c: CanvasRenderingContext2D, tile: L.Coords, size: number) {
    const z = tile.z, s = 2 ** z, ox = tile.x * size, oy = tile.y * size, pad = 14;
    const view = [(ox - pad) / s, (oy - pad) / s, (ox + size + pad) / s, (oy + size + pad) / s];
    const trace = (a: Float64Array) => {
      c.moveTo(a[0] * s - ox, a[1] * s - oy);
      for (let i = 2; i < a.length; i += 2) c.lineTo(a[i] * s - ox, a[i + 1] * s - oy);
    };
    c.fillStyle = "#e6ebe4";
    c.fillRect(0, 0, size, size);
    for (const kind of ["park", "water"]) {
      c.beginPath();
      for (const l of this.land) if (l.kind === kind && l.b[0] < view[2] && l.b[2] > view[0] && l.b[1] < view[3] && l.b[3] > view[1]) trace(l.a);
      c.fillStyle = kind === "park" ? "#c9dfc0" : "#a9cfe0";
      c.fill();
    }
    const groups = new Map<string, number[]>();
    for (const r of this.near(view)) {
      const k = this.net.class[r];
      if (z < 13 && STYLE[k][2] < 2) continue;
      const g = groups.get(k); if (g) g.push(r); else groups.set(k, [r]);
    }
    const grow = Math.max(0.55, 1.32 ** (z - 13.2));
    const classes = [...groups.keys()].sort((a, b) => STYLE[a][2] - STYLE[b][2]);
    c.lineCap = c.lineJoin = "round";
    for (const casing of [true, false]) for (const k of classes) {
      const [w, fill, rank] = STYLE[k];
      if (casing && z < 14 && rank < 2) continue;
      c.beginPath();
      groups.get(k)!.forEach((r) => trace(this.roads[r]));
      c.lineWidth = w * grow + (casing ? 1.6 : 0);
      c.strokeStyle = casing ? "#b9c3b8" : fill;
      c.stroke();
    }
    if (z >= 17) this.arrows(c, view, s, ox, oy);
    if (z < 14) return;
    c.font = `600 ${z >= 16 ? 12 : 11}px Mukta, sans-serif`;
    c.textAlign = "center"; c.textBaseline = "middle"; c.lineWidth = 3; c.strokeStyle = "rgba(255,255,255,.9)"; c.fillStyle = "#43524b";
    for (const l of this.labelsAt(z)) {
      const x = l.x - ox, y = l.y - oy, m = l.half + 10;
      if (x < -m || y < -m || x > size + m || y > size + m) continue;
      c.save(); c.translate(x, y); c.rotate(l.angle); c.strokeText(l.text, 0, 0); c.fillText(l.text, 0, 0); c.restore();
    }
  }

  private arrows(c: CanvasRenderingContext2D, view: number[], s: number, ox: number, oy: number) {
    c.strokeStyle = "#5d6e66"; c.lineWidth = 1.4;
    for (const r of this.near(view)) {
      if (!this.net.one_way[r]) continue;
      const a = this.roads[r], i = Math.max(0, (a.length >> 2) * 2 - 2);
      const x = (a[i] + a[i + 2]) / 2 * s - ox, y = (a[i + 1] + a[i + 3]) / 2 * s - oy;
      c.save(); c.translate(x, y); c.rotate(Math.atan2(a[i + 3] - a[i + 1], a[i + 2] - a[i]));
      c.beginPath(); c.moveTo(-5, 0); c.lineTo(5, 0); c.moveTo(2, -3); c.lineTo(5, 0); c.lineTo(2, 3); c.stroke(); c.restore();
    }
  }

  layer(credit: string): L.GridLayer {
    const draw = this.draw.bind(this);
    const Layer = L.GridLayer.extend({
      createTile(this: L.GridLayer, coords: L.Coords) {
        const size = this.getTileSize().x, ratio = Math.min(3, window.devicePixelRatio || 1);
        const el = document.createElement("canvas");
        el.width = el.height = size * ratio;
        const c = el.getContext("2d")!;
        c.scale(ratio, ratio);
        draw(c, coords, size);
        return el;
      },
    });
    return new (Layer as unknown as new (o: L.GridLayerOptions) => L.GridLayer)({ attribution: credit, maxZoom: 19, keepBuffer: 3 });
  }
}

import { useEffect, useRef, useState } from "react";

export type LatLon = { lat: number; lon: number };
export type Place = LatLon & { name: string };
export type City = {
  id: string; title: string; center: [number, number]; zoom: number; from: string; to: string; credit: string;
  zone: (LatLon & { name: string; radius_m: number }) | null;
  nodes: number; roads: number; edges: number; places: Place[]; chargers: Place[];
};
export type Network = {
  nodes: [number, number][]; lines: string[]; class: string[]; one_way: number[]; names: string[];
  land: { k: "water" | "park"; p: string }[];
};
export type Live = {
  hour: number; traffic: boolean; turns: boolean; zone_fee: number;
  closed: number[]; jams: Record<number, number>; tolls: Record<number, number>;
};
export type Step = { turn: string; road: string; metres: number; at: [number, number] };
export type Route = {
  seconds: number; metres: number; rupees: number; tolls: number; co2_g: number; turn_seconds: number;
  line: string; steps?: Step[]; looked_at?: number; ms?: number;
};
export type Goal = "time" | "distance" | "money" | "eco";
export type Racer = { ms: number; seconds: number; count: number; settled: number[]; line: string };
export type Ev = Route & {
  vehicle: string; battery_kwh: number; charge_kw: number; charger: Place | null; charge_sec: number;
  total_sec: number; arrive: number; trace: [number, number][];
};
export type Tour = {
  order: number[]; seconds: number; greedy_seconds: number; typed_seconds: number;
  legs: { line: string; seconds: number; metres: number }[];
};

export async function call<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api/${path}`, body === undefined ? { signal } : {
      method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new Error("The route server is not answering. Check that it is running, then try again.");
  }
  if (!r.ok) {
    const detail = await r.json().then((j) => j.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : "The server could not handle that request.");
  }
  return r.json();
}

/** Ask the server again whenever the request changes; a newer request cancels the older one. */
export function useAnswer<T>(path: string, body: unknown | null) {
  const key = body === null ? null : JSON.stringify(body);
  const [state, set] = useState<{ data: T | null; error: string; busy: boolean }>({ data: null, error: "", busy: false });
  const bodyRef = useRef(body);
  bodyRef.current = body;
  useEffect(() => {
    if (key === null) return set({ data: null, error: "", busy: false });
    const stop = new AbortController();
    set((s) => ({ ...s, busy: true }));
    const wait = setTimeout(() => {
      call<T>(path, bodyRef.current, stop.signal).then(
        (data) => set({ data, error: "", busy: false }),
        (e: Error) => { if (e.name !== "AbortError") set({ data: null, error: e.message, busy: false }); },
      );
    }, 180);
    return () => { clearTimeout(wait); stop.abort(); };
  }, [path, key]);
  return state;
}

export function decode(text: string): [number, number][] {
  const out: [number, number][] = [];
  let i = 0, lat = 0, lon = 0;
  const next = () => {
    let shift = 0, value = 0, b: number;
    do { b = text.charCodeAt(i++) - 63; value |= (b & 31) << shift; shift += 5; } while (b >= 32);
    return value & 1 ? ~(value >> 1) : value >> 1;
  };
  while (i < text.length) { lat += next(); lon += next(); out.push([lat / 1e5, lon / 1e5]); }
  return out;
}

export const mins = (sec: number) => {
  if (sec < 60) return `${Math.round(sec)} sec`;
  const m = Math.round(sec / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`;
};
export const km = (m: number) => (m < 950 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
export const rs = (n: number) => `₹${Math.round(n)}`;
export const clock = (h: number) => {
  const t = Math.round(h * 60) % 1440, hh = Math.floor(t / 60);
  return `${hh % 12 || 12}:${String(t % 60).padStart(2, "0")} ${hh < 12 ? "am" : "pm"}`;
};

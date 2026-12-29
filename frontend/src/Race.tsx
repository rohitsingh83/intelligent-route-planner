import { useEffect, useMemo, useRef } from "react";
import { mins, type Racer } from "./api";
import type { RoadMap } from "./basemap";

export const RACERS: Record<string, { name: string; color: string; how: string }> = {
  dijkstra: { name: "Dijkstra", color: "#1f5fd0", how: "Spreads out evenly from the start and settles the nearest junction each time. Always right, but looks everywhere." },
  bidirectional: { name: "Two-way Dijkstra", color: "#00806a", how: "One search from each end. Two small circles cover less ground than one big one." },
  astar: { name: "A*", color: "#b85a00", how: "Adds a straight-line guess of the time left, so it leans towards the goal." },
  alt: { name: "A* with landmarks", color: "#8a35b5", how: "Uses times to 8 far-off landmarks, worked out in advance. The triangle inequality turns them into a sharper guess." },
  greedy: { name: "Greedy", color: "#c22f1d", how: "Follows the guess alone and ignores the time already spent. Very quick, usually wrong." },
};

/** Five little maps that fill in at the same speed: one step is one junction for every racer. */
function Mini({ roads, racer, upto, color, box }: { roads: RoadMap; racer: Racer; upto: number; color: string; box: number[] }) {
  const ref = useRef<HTMLCanvasElement>(null), drawn = useRef(0);
  useEffect(() => { drawn.current = Infinity; }, [racer, box]);
  useEffect(() => {
    const el = ref.current!, c = el.getContext("2d")!, s = Math.min(el.width / (box[2] - box[0]), el.height / (box[3] - box[1]));
    const n = Math.min(upto, racer.settled.length);
    if (n < drawn.current) { c.clearRect(0, 0, el.width, el.height); drawn.current = 0; }
    c.fillStyle = color;
    const ox = (el.width - (box[2] - box[0]) * s) / 2, oy = (el.height - (box[3] - box[1]) * s) / 2;
    for (let i = drawn.current; i < n; i++) {
      const k = racer.settled[i];
      c.fillRect((roads.nodes[2 * k] - box[0]) * s + ox - 0.8, (roads.nodes[2 * k + 1] - box[1]) * s + oy - 0.8, 1.6, 1.6);
    }
    drawn.current = n;
  }, [roads, racer, upto, color, box]);
  return <canvas ref={ref} width={152} height={176} aria-hidden="true" />;
}

export default function RaceBoard({ data, upto, picked, onPick, roads }: {
  data: Record<string, Racer>; upto: number; picked: string; onPick: (k: string) => void; roads: RoadMap;
}) {
  const box = useMemo(() => {
    const b = [Infinity, Infinity, -Infinity, -Infinity];
    for (const r of Object.values(data)) for (const n of r.settled) {
      const x = roads.nodes[2 * n], y = roads.nodes[2 * n + 1];
      if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
    }
    const pad = Math.max(b[2] - b[0], b[3] - b[1], 1e-6) * 0.03;
    return [b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad];
  }, [data, roads]);
  const best = data.dijkstra.seconds;
  return (
    <div className="racers">
      {Object.entries(RACERS).map(([k, r]) => {
        const d = data[k], done = upto >= d.count, late = d.seconds - best;
        return (
          <button key={k} className={`racer ${picked === k ? "on" : ""}`} aria-pressed={picked === k} onClick={() => onPick(k)}>
            <Mini roads={roads} racer={d} upto={upto} color={r.color} box={box} />
            <span className="racer-text">
              <b>{r.name}</b>
              <span>{Math.min(upto, d.count).toLocaleString("en-IN")} junctions</span>
              <span className={done ? (late > 1 ? "bad" : "good") : "soft"}>
                {!done ? "Searching" : late > 1 ? `${mins(late)} slower route` : "Fastest route"}
              </span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

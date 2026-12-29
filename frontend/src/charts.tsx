import type { KeyboardEvent, ReactNode } from "react";

const W = 344, H = 168, M = { l: 40, r: 12, t: 12, b: 30 };
const scale = (lo: number, hi: number, a: number, b: number) => (v: number) => a + ((v - lo) / (hi - lo || 1)) * (b - a);
const nice = (lo: number, hi: number, n = 4) => {
  const raw = (hi - lo || 1) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].map((k) => k * p).find((k) => k >= raw)!;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6));
  return out;
};
const press = (f: () => void) => (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); f(); } };

function Axes({ x, y, xt, yt, xl, yl, xf = String, yf = String, children, title }: {
  x: (v: number) => number; y: (v: number) => number; xt: number[]; yt: number[]; xl: string; yl: string;
  xf?: (v: number) => string; yf?: (v: number) => string; children: ReactNode; title: string;
}) {
  return (
    <figure className="chart">
      <figcaption>{yl}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={title}>
        {yt.map((v) => <g key={v}><line className="grid" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} /><text x={M.l - 6} y={y(v) + 4} textAnchor="end">{yf(v)}</text></g>)}
        {xt.map((v) => <text key={v} x={x(v)} y={H - 12} textAnchor="middle">{xf(v)}</text>)}
        {children}
      </svg>
      <p className="xlabel">{xl}</p>
    </figure>
  );
}

export function TradeOff({ points, picked, onPick }: { points: { min: number; rs: number }[]; picked: number; onPick: (i: number) => void }) {
  const xs = points.map((p) => p.min), ys = points.map((p) => p.rs);
  const px = Math.max(1, (Math.max(...xs) - Math.min(...xs)) * 0.15), py = Math.max(4, (Math.max(...ys) - Math.min(...ys)) * 0.15);
  const x0 = Math.min(...xs) - px, x1 = Math.max(...xs) + px, y0 = Math.max(0, Math.min(...ys) - py), y1 = Math.max(...ys) + py;
  const x = scale(x0, x1, M.l, W - M.r), y = scale(y0, y1, H - M.b, M.t);
  const step = points.map((p, i) => (i ? `H${x(p.min)}V${y(p.rs)}` : `M${x(p.min)} ${y(p.rs)}`)).join("");
  return (
    <Axes title="Each point is a route" x={x} y={y} xt={nice(x0, x1)} yt={nice(y0, y1)} xl="Minutes" yl="Fuel and tolls, ₹">
      <path d={step} className="step" />
      {points.map((p, i) => (
        <g key={i} role="button" tabIndex={0} aria-pressed={i === picked} aria-label={`Route ${i + 1}: ${p.min.toFixed(0)} minutes, ${p.rs.toFixed(0)} rupees`}
          onClick={() => onPick(i)} onKeyDown={press(() => onPick(i))} className={`dot ${i === picked ? "on" : ""}`}>
          <circle cx={x(p.min)} cy={y(p.rs)} r={16} fill="transparent" />
          <circle cx={x(p.min)} cy={y(p.rs)} r={i === picked ? 7 : 5} className="mark" />
        </g>
      ))}
    </Axes>
  );
}

export function Departures({ data, hour, onPick, clock }: { data: { hour: number; seconds: number }[]; hour: number; onPick: (h: number) => void; clock: (h: number) => string }) {
  const top = Math.max(...data.map((d) => d.seconds)) / 60 * 1.1;
  const x = scale(5.75, 23.25, M.l, W - M.r), y = scale(0, top, H - M.b, M.t), w = (x(1) - x(0)) / 2 - 2;
  const least = Math.min(...data.map((d) => d.seconds));
  return (
    <Axes title="Trip time for each departure" x={x} y={y} xt={[6, 9, 12, 15, 18, 21]} yt={nice(0, top)} xf={(h) => clock(h).replace(":00", "")} xl="Leave at" yl="Trip time, minutes">
      {data.map((d) => (
        <g key={d.hour} role="button" tabIndex={0} aria-label={`Leave at ${clock(d.hour)}: ${Math.round(d.seconds / 60)} minutes`}
          onClick={() => onPick(d.hour)} onKeyDown={press(() => onPick(d.hour))} className="bar">
          <title>{`${clock(d.hour)}: ${Math.round(d.seconds / 60)} min`}</title>
          <rect x={x(d.hour) - w / 2 - 1} y={M.t} width={w + 2} height={H - M.b - M.t} fill="transparent" />
          <rect x={x(d.hour) - w / 2} y={y(d.seconds / 60)} width={w} height={H - M.b - y(d.seconds / 60)} rx={1.5}
            className={Math.abs(d.hour - hour) < 0.25 ? "now" : d.seconds === least ? "least" : "rest"} />
        </g>
      ))}
    </Axes>
  );
}

export function Battery({ trace }: { trace: [number, number][] }) {
  const far = Math.max(trace[trace.length - 1][0] / 1000, 0.1);
  const x = scale(0, far, M.l, W - M.r), y = scale(0, 1, H - M.b, M.t);
  const d = trace.map(([m, b], i) => `${i ? "L" : "M"}${x(m / 1000).toFixed(1)} ${y(b).toFixed(1)}`).join("");
  return (
    <Axes title="Battery level along the route" x={x} y={y} xt={nice(0, far)} yt={[0, 0.25, 0.5, 0.75, 1]} yf={(v) => `${v * 100}%`} xl="Kilometres from the start" yl="Battery">
      <rect x={M.l} width={W - M.l - M.r} y={y(0.05)} height={y(0) - y(0.05)} className="reserve" />
      <path d={`${d}V${y(0)}H${x(0)}Z`} className="area" />
      <path d={d} className="line" />
    </Axes>
  );
}

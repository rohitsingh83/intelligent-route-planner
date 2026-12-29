import type L from "leaflet";
import { useEffect, useMemo, useState } from "react";
import {
  call, clock, km, mins, rs, useAnswer,
  type City, type Ev, type Goal, type LatLon, type Live, type Network, type Place, type Racer, type Route, type Step, type Tour,
} from "./api";
import { RoadMap } from "./basemap";
import { Battery, Departures, TradeOff } from "./charts";
import MapView, { type Dots, type Line, type Pin, type Tool } from "./MapView";
import RaceBoard, { RACERS } from "./Race";

type Tab = "route" | "race" | "options" | "electric" | "deliveries";
const TABS: [Tab, string][] = [["route", "Route"], ["race", "Race"], ["options", "Options"], ["electric", "Electric"], ["deliveries", "Deliveries"]];
const GOALS: [Goal, string, string][] = [["time", "Fastest", "#1f5fd0"], ["distance", "Shortest", "#00806a"], ["money", "Cheapest", "#7a3fb0"], ["eco", "Least fuel", "#b85a00"]];
const CALM: Live = { hour: 9, traffic: true, turns: true, zone_fee: 0, closed: [], jams: {}, tolls: {} };
const TOOLS: [Tool, string, string][] = [
  ["point", "Set points", "Click the map to set your destination."],
  ["close", "Close a road", "Click a road to close it. Click again to reopen it."],
  ["jam", "Add a jam", "Click a road to make it 4 times slower. Click again to clear it."],
  ["toll", "Add a toll", "Click a road to charge ₹50 on it. Click again to remove the toll."],
];

export default function App() {
  const [cities, setCities] = useState<City[]>([]);
  const [cityId, setCityId] = useState("delhi");
  const [roads, setRoads] = useState<{ id: string; map: RoadMap } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { call<City[]>("cities").then(setCities, (e) => setError(e.message)); }, []);
  useEffect(() => {
    let live = true;
    setRoads(null);
    Promise.all([call<Network>(`network/${cityId}`), document.fonts.load("600 12px Mukta")])
      .then(([n]) => live && setRoads({ id: cityId, map: new RoadMap(n) }), (e) => live && setError(e.message));
    return () => { live = false; };
  }, [cityId]);

  const city = cities.find((c) => c.id === cityId);
  if (error) return <main className="opening"><p role="alert">{error}</p><button className="go" onClick={() => location.reload()}>Try again</button></main>;
  if (!city || !roads || roads.id !== cityId) return <main className="opening"><p>Loading the road network</p></main>;
  return <Planner key={cityId} city={city} cities={cities} roads={roads.map} onCity={setCityId} />;
}

function Planner({ city, cities, roads, onCity }: { city: City; cities: City[]; roads: RoadMap; onCity: (id: string) => void }) {
  const named = (n: string) => city.places.find((p) => p.name === n)!;
  const [tab, setTab] = useState<Tab>("route");
  const [start, setStart] = useState<Place>(named(city.from));
  const [goal, setGoal] = useState<Place>(named(city.to));
  const [aim, setAim] = useState<"start" | "goal">("goal");
  const [live, setLive] = useState<Live>(CALM);
  const [tool, setTool] = useState<Tool>("point");
  const [note, setNote] = useState("");

  const trip = { city: city.id, live, start: pt(start), goal: pt(goal) };
  const on = (t: Tab) => tab === t;

  // Route tab
  const [want, setWant] = useState<Goal | "mix">("time");
  const [mix, setMix] = useState({ alpha: 5, beta: 5, gamma: 5 });
  const all = useAnswer<Record<Goal, Route>>("compare", on("route") ? trip : null);
  const mixed = useAnswer<Route>("route", on("route") && want === "mix" && mix.alpha + mix.beta + mix.gamma > 0 ? { ...trip, objective: "weighted", ...mix } : null);
  const [planning, setPlanning] = useState(false);
  const leave = useAnswer<{ hour: number; seconds: number }[]>("departures", on("route") && planning ? { ...trip, live: { ...live, hour: 9 } } : null);

  // Race tab
  const race = useAnswer<Record<string, Racer>>("race", on("race") ? trip : null);
  const [racer, setRacer] = useState("dijkstra");
  const [upto, setUpto] = useState(0);
  const [running, setRunning] = useState(false);
  const laps = race.data ? Math.max(...Object.values(race.data).map((r) => r.count)) : 0;
  useEffect(() => { setUpto(0); setRunning(!!race.data); }, [race.data]);
  useEffect(() => {
    if (!running || !laps) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { setUpto(laps); setRunning(false); return; }
    let id = 0, last = performance.now();
    const step = (t: number) => {
      const add = Math.max(1, Math.round((laps / 7000) * Math.min(t - last, 60)));
      last = t;
      setUpto((n) => Math.min(laps, n + add));
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [running, laps]);
  useEffect(() => { if (running && laps && upto >= laps) setRunning(false); }, [running, upto, laps]);

  // Options tab
  const [method, setMethod] = useState<"pareto" | "diverse" | "yen">("pareto");
  const options = useAnswer<{ method: string; complete: boolean; routes: Route[] }>("alternatives", on("options") ? { ...trip, method, k: method === "pareto" ? 6 : 4 } : null);
  const [choice, setChoice] = useState(0);
  useEffect(() => setChoice(0), [options.data]);

  // Electric tab
  const [vehicle, setVehicle] = useState<"scooter" | "car">("scooter");
  const [battery, setBattery] = useState(0.15);
  const ev = useAnswer<Ev>("ev", on("electric") ? { ...trip, vehicle, battery } : null);

  // Deliveries tab
  const [stops, setStops] = useState<Place[]>(() => (city.id === "delhi"
    ? ["Connaught Place", "Nehru Place", "Hauz Khas Village", "Karol Bagh", "Lajpat Nagar", "India Gate"].map(named)
    : ["N0_4", "N4_0", "N2_2", "N3_3"].map(named)));
  const [back, setBack] = useState(true);
  const tour = useAnswer<Tour>("tour", on("deliveries") && stops.length ? { city: city.id, live, stops: [start, ...stops].map(pt), round_trip: back } : null);

  const solved = tour.data?.order.length === stops.length + 1 ? tour.data : null;

  const nameFor = (p: LatLon): Place => ({ ...p, name: `Point at ${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}` });
  /** Use a point from the map, unless it is off the edge of the road network. */
  const place = (p: LatLon, use: (p: Place) => void) => {
    if (roads.covers(p)) { setNote(""); use(nameFor(p)); } else setNote("That spot is outside the road map. Choose one nearer to the roads.");
  };
  const click = (at: L.LatLng, zoom: number) => {
    setNote("");
    if (tool === "point") {
      if (on("deliveries") && stops.length >= 10) return setNote("That is the limit: 10 stops. Remove one to add another.");
      return place({ lat: at.lat, lon: at.lng }, (p) => {
        if (on("deliveries")) setStops([...stops, p]);
        else if (aim === "start") { setStart(p); setAim("goal"); } else setGoal(p);
      });
    }
    const r = roads.roadAt(at, zoom);
    if (r === null) return setNote("No road there. Zoom in and click closer to one.");
    if (tool === "close") setLive({ ...live, closed: live.closed.includes(r) ? live.closed.filter((x) => x !== r) : [...live.closed, r] });
    else {
      const key = tool === "jam" ? "jams" : "tolls", next = { ...live[key] };
      if (next[r]) delete next[r]; else next[r] = tool === "jam" ? 4 : 50;
      setLive({ ...live, [key]: next });
    }
  };

  // What the sign and the map show
  const best = want === "mix" ? mixed.data : all.data?.[want] ?? null;
  const picked = options.data?.routes[choice] ?? null;
  const active = { route: { data: best, error: want === "mix" ? mixed.error || all.error : all.error, busy: all.busy || mixed.busy }, race, options, electric: ev, deliveries: tour }[tab];
  const lines: Line[] = [];
  if (on("route") && all.data) {
    GOALS.forEach(([g, , color]) => { if (g !== want && all.data) lines.push({ key: g, line: all.data[g].line, color, onPick: () => setWant(g) }); });
    if (best) lines.push({ key: "best", line: best.line, color: want === "mix" ? "#16241e" : GOALS.find(([g]) => g === want)![2], strong: true });
  }
  if (on("race") && race.data && upto >= race.data[racer].count) lines.push({ key: "race", line: race.data[racer].line, color: RACERS[racer].color, strong: true });
  if (on("options")) options.data?.routes.forEach((r, i) => lines.push({ key: `o${i}`, line: r.line, color: "#1f5fd0", strong: i === choice, onPick: () => setChoice(i) }));
  if (on("electric") && ev.data) lines.push({ key: "ev", line: ev.data.line, color: "#00806a", strong: true });
  if (on("deliveries")) solved?.legs.forEach((l, i) => l.line && lines.push({ key: `t${i}`, line: l.line, color: "#1f5fd0", strong: true }));

  if (tool !== "point") lines.forEach((l) => { delete l.onPick; }); // clicks must reach the road underneath

  const pins: Pin[] = [{ key: "a", at: start, text: "A", tone: "from", label: start.name, onMove: (p) => place(p, setStart) }];
  if (!on("deliveries")) pins.push({ key: "b", at: goal, text: "B", tone: "to", label: goal.name, onMove: (p) => place(p, setGoal) });
  else stops.forEach((s, i) => {
    const pos = solved ? solved.order.indexOf(i + 1) : 0;
    pins.push({ key: `s${i}`, at: s, text: pos > 0 ? String(pos) : "", tone: "stop", label: s.name, onMove: (p) => place(p, (q) => setStops(stops.map((x, j) => (j === i ? q : x)))) });
  });
  if (on("electric")) city.chargers.forEach((c, i) => pins.push({ key: `c${i}`, at: c, text: "", tone: "charge", label: c.name }));

  const dots: Dots = useMemo(
    () => (tab === "race" && race.data ? { order: race.data[racer].settled, upto: Math.min(upto, race.data[racer].count), color: RACERS[racer].color } : null),
    [tab, race.data, racer, upto],
  );
  // Refit the map for a new trip, but not when a road is closed: the person may be zoomed in on it.
  const shown = on("deliveries") ? tour.data?.legs.map((l) => l.line) : on("electric") ? ev.data && [ev.data.line] : on("options") ? options.data?.routes.map((r) => r.line) : on("race") ? race.data && [race.data.dijkstra.line] : all.data && [all.data.time.line, all.data.money.line];
  const fit = { id: JSON.stringify([tab, trip.start, on("deliveries") ? stops.map(pt) : trip.goal]), lines: active.busy ? [] : shown ?? [] };

  const sign = on("electric") && ev.data ? { time: ev.data.total_sec, dist: ev.data.metres }
    : on("deliveries") ? solved && { time: solved.seconds, dist: solved.legs.reduce((s, l) => s + l.metres, 0) }
    : on("options") && picked ? { time: picked.seconds, dist: picked.metres }
    : on("race") && race.data ? { time: race.data.dijkstra.seconds, dist: 0 }
    : on("route") && best ? { time: best.seconds, dist: best.metres } : null;
  const changes = [
    ...live.closed.map((r) => ({ r, text: `Closed: ${roadName(r)}`, undo: () => setLive({ ...live, closed: live.closed.filter((x) => x !== r) }) })),
    ...Object.keys(live.jams).map((r) => ({ r: +r, text: `Jam: ${roadName(+r)}`, undo: () => setLive({ ...live, jams: without(live.jams, +r) }) })),
    ...Object.keys(live.tolls).map((r) => ({ r: +r, text: `₹50 toll: ${roadName(+r)}`, undo: () => setLive({ ...live, tolls: without(live.tolls, +r) }) })),
  ];
  function roadName(r: number) { return roads.name(r) || "unnamed road"; }

  return (
    <div className="app">
      <section className="panel" aria-label="Planner">
        <header className="sign">
          <div className="sign-top">
            <h1>Marg <span lang="hi">मार्ग</span></h1>
            <label className="city"><span className="hide">City</span>
              <select value={city.id} onChange={(e) => onCity(e.target.value)}>{cities.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
            </label>
          </div>
          <div className="sign-trip" aria-live="polite">
            <svg viewBox="0 0 40 48" aria-hidden="true"><path d="M20 45V8M7 20 20 6l13 14" /></svg>
            <div>
              <p className="sign-goal">{on("deliveries") ? `${stops.length} ${stops.length === 1 ? "stop" : "stops"}` : goal.name}</p>
              <p className="sign-time">{sign ? <>{mins(sign.time)}{sign.dist > 0 && <span>{km(sign.dist)}</span>}</> : active.busy ? "Working it out" : on("deliveries") && !stops.length ? "Add a stop to begin" : "No route"}</p>
            </div>
          </div>
        </header>

        <div className="ends">
          <PlaceField label={on("deliveries") ? "Depot" : "From"} letter="A" value={start} places={city.places} onChange={setStart} armed={!on("deliveries") && tool === "point" && aim === "start"} onArm={() => { setAim("start"); setTool("point"); }} />
          {!on("deliveries") && <>
            <PlaceField label="To" letter="B" value={goal} places={city.places} onChange={setGoal} armed={tool === "point" && aim === "goal"} onArm={() => { setAim("goal"); setTool("point"); }} />
            <button className="plain swap" onClick={() => { setStart(goal); setGoal(start); }}>Swap A and B</button>
          </>}
        </div>

        <nav className="tabs" aria-label="What to plan">
          {TABS.map(([t, name]) => <button key={t} aria-current={tab === t ? "page" : undefined} onClick={() => setTab(t)}>{name}</button>)}
        </nav>

        <div className={`body ${active.busy ? "busy" : ""}`} aria-busy={active.busy}>
          {active.error && <p className="problem" role="alert">{active.error}{changes.length > 0 && active.error.startsWith("No route") && ". Reopen a road to continue."}</p>}

          {on("route") && all.data && <>
            <table className="goals">
              <thead><tr><th scope="col">Goal</th><th scope="col">Time</th><th scope="col">Distance</th><th scope="col">Cost</th><th scope="col">CO₂</th></tr></thead>
              <tbody>
                {GOALS.map(([g, name, color]) => { const r = all.data![g]; return (
                  <tr key={g} className={want === g ? "on" : ""} onClick={() => setWant(g)}>
                    <th scope="row"><button aria-pressed={want === g} onClick={() => setWant(g)}><i style={{ background: color }} />{name}</button></th>
                    <td>{mins(r.seconds)}</td><td>{km(r.metres)}</td><td>{rs(r.rupees)}</td><td>{(r.co2_g / 1000).toFixed(1)} kg</td>
                  </tr>); })}
                <tr className={want === "mix" ? "on" : ""} onClick={() => setWant("mix")}>
                  <th scope="row"><button aria-pressed={want === "mix"} onClick={() => setWant("mix")}><i style={{ background: "#16241e" }} />My mix</button></th>
                  {want === "mix" && mixed.data ? <><td>{mins(mixed.data.seconds)}</td><td>{km(mixed.data.metres)}</td><td>{rs(mixed.data.rupees)}</td><td>{(mixed.data.co2_g / 1000).toFixed(1)} kg</td></> : <td colSpan={4} className="soft">Weigh time, distance and money yourself</td>}
                </tr>
              </tbody>
            </table>
            {want === "mix" && <div className="mix">
              <Slide label="Minutes matter" value={mix.alpha} max={10} onChange={(alpha) => setMix({ ...mix, alpha })} />
              <Slide label="Kilometres matter" value={mix.beta} max={10} onChange={(beta) => setMix({ ...mix, beta })} />
              <Slide label="Rupees matter" value={mix.gamma} max={10} onChange={(gamma) => setMix({ ...mix, gamma })} />
              {mix.alpha + mix.beta + mix.gamma === 0 && <p className="problem">Raise at least one slider so there is something to aim for.</p>}
            </div>}
            {best && <p className="note">{why(best, all.data, want)}</p>}
            {!planning ? <button className="go" onClick={() => setPlanning(true)}>Find the best time to leave</button> : <>
              <h2>Best time to leave</h2>
              {leave.data ? <><Departures data={leave.data} hour={live.hour} clock={clock} onPick={(hour) => setLive({ ...live, hour })} />
                <p className="note">{bestLeave(leave.data)}</p></> : <p className="soft">{leave.error || "Planning 35 departures"}</p>}
            </>}
            {best?.steps && <Steps steps={best.steps} />}
          </>}

          {on("race") && race.data && <>
            <p className="note">Five searches look for the same fastest route. Each takes one junction per step. Pick one to watch it on the map.</p>
            <RaceBoard data={race.data} upto={upto} picked={racer} onPick={setRacer} roads={roads} />
            <div className="row">
              <button className="go" onClick={() => { if (upto >= laps) setUpto(0); setRunning(!running); }}>{running ? "Pause" : upto >= laps ? "Race again" : "Start"}</button>
              <label className="scrub"><span className="hide">Race progress</span><input type="range" min={0} max={laps} value={upto} onChange={(e) => { setRunning(false); setUpto(+e.target.value); }} /></label>
            </div>
            <p className="note"><b>{RACERS[racer].name}.</b> {RACERS[racer].how} It checked {race.data[racer].count.toLocaleString("en-IN")} of {city.nodes.toLocaleString("en-IN")} junctions in {race.data[racer].ms} ms.</p>
            <p className="soft">The race uses traffic at departure and leaves out turn delays, so its time differs a little from the Route tab.</p>
          </>}

          {on("options") && <>
            <div className="switch" role="group" aria-label="Kind of options">
              {([["pareto", "Time or money"], ["diverse", "Different roads"], ["yen", "Next fastest"]] as const).map(([m, n]) => <button key={m} aria-pressed={method === m} onClick={() => setMethod(m)}>{n}</button>)}
            </div>
            {options.data && options.data.method === method && <>
              <p className="note">{{
                pareto: "Every route here is a fair deal: no other route is both quicker and clearly cheaper.",
                diverse: "Each route shares at most 60% of its length with the others.",
                yen: "The next fastest routes in order. On a dense map they often differ by one side street.",
              }[method]}</p>
              {method === "pareto" && options.data.routes.length > 1 && <TradeOff picked={choice} onPick={setChoice} points={options.data.routes.map((r) => ({ min: r.seconds / 60, rs: r.rupees }))} />}
              {method === "pareto" && options.data.routes.length === 1 && <div className="hint">
                <p>One route is both the quickest and the cheapest, so there is nothing to trade.</p>
                {city.zone && live.zone_fee === 0 && <button className="go" onClick={() => setLive({ ...live, zone_fee: 60 })}>Try a ₹60 charge to enter {city.zone.name}</button>}
              </div>}
              <ol className="cards">
                {options.data.routes.map((r, i) => <li key={i}><button className={i === choice ? "on" : ""} aria-pressed={i === choice} onClick={() => setChoice(i)}>
                  <b>{mins(r.seconds)}</b><span>{km(r.metres)}</span><span>{rs(r.rupees)}{r.tolls > 0 && ` with ${rs(r.tolls)} tolls`}</span>
                  {i > 0 && <em>{versus(r, options.data!.routes[0])}</em>}
                </button></li>)}
              </ol>
              {!options.data.complete && <p className="soft">The search hit its limit, so a few options may be missing.</p>}
            </>}
          </>}

          {on("electric") && <>
            <div className="switch" role="group" aria-label="Vehicle">
              {([["scooter", "Scooter, 3 kWh"], ["car", "Hatchback, 24 kWh"]] as const).map(([v, n]) => <button key={v} aria-pressed={vehicle === v} onClick={() => setVehicle(v)}>{n}</button>)}
            </div>
            <Slide label="Battery at the start" value={Math.round(battery * 100)} min={5} max={100} unit="%" onChange={(b) => setBattery(b / 100)} />
            {ev.data && <>
              <p className="note">{ev.data.charger
                ? <>Stop at <b>{ev.data.charger.name}</b> for {mins(ev.data.charge_sec)}. Drive {mins(ev.data.seconds)}, {mins(ev.data.total_sec)} in all.</>
                : <>No stop needed. You arrive with {Math.round(ev.data.arrive * 100)}% left.</>}</p>
              <Battery trace={ev.data.trace} />
              <p className="soft">The red band is the 5% the planner never uses. Charger places are real map data. Charging speed ({ev.data.charge_kw} kW) and energy use are assumed.</p>
            </>}
          </>}

          {on("deliveries") && <>
            {solved && <p className="note">{saved(solved)}</p>}
            <ol className="stops">
              {(solved ? solved.order.slice(1).map((n) => n - 1) : stops.map((_, i) => i)).map((s, i) => <li key={s}><span>{stops[s].name}</span>
                <span className="soft">{solved && mins(solved.legs[i].seconds)}</span>
                <button className="plain" aria-label={`Remove ${stops[s].name}`} onClick={() => setStops(stops.filter((_, j) => j !== s))}>Remove</button></li>)}
            </ol>
            {!stops.length && <p className="note">Click the map or pick a place to add your first stop.</p>}
            <div className="row">
              <label className="add"><span className="hide">Add a stop</span><select value="" disabled={stops.length >= 10} onChange={(e) => setStops([...stops, named(e.target.value)])}>
                <option value="" disabled>{stops.length >= 10 ? "10 stops is the limit" : "Add a stop"}</option>
                {city.places.filter((p) => p.name !== start.name && !stops.some((s) => s.name === p.name)).map((p) => <option key={p.name}>{p.name}</option>)}
              </select></label>
              <label className="check"><input type="checkbox" checked={back} onChange={(e) => setBack(e.target.checked)} />Return to depot</label>
            </div>
          </>}
        </div>

        <section className="live" aria-label="Road conditions">
          <Slide label={`Leave at ${clock(live.hour)}`} value={live.hour} min={0} max={23.5} step={0.5} show={false} onChange={(hour) => setLive({ ...live, hour })} />
          {city.zone && <Slide label={live.zone_fee ? `Charge to enter ${city.zone.name}: ₹${live.zone_fee}` : `Charge to enter ${city.zone.name}: none`} value={live.zone_fee} max={200} step={10} show={false} onChange={(zone_fee) => setLive({ ...live, zone_fee })} />}
          <div className="row">
            <label className="check"><input type="checkbox" checked={live.traffic} onChange={(e) => setLive({ ...live, traffic: e.target.checked })} />Rush-hour traffic</label>
            <label className="check"><input type="checkbox" checked={live.turns} onChange={(e) => setLive({ ...live, turns: e.target.checked })} />Turn delays</label>
          </div>
          <p className="soft">Traffic follows a simulated daily pattern, not a live feed.</p>
        </section>
      </section>

      <main className="stage">
        <MapView city={city} roads={roads} lines={lines} pins={pins} dots={dots} live={live} fit={fit} tool={tool} onClick={click} />
        <div className="tools">
          <div role="group" aria-label="Map tools">{TOOLS.map(([t, name]) => <button key={t} aria-pressed={tool === t} onClick={() => { setTool(t); setNote(""); }}>{name}</button>)}</div>
          <p role="status">{note || (tool === "point" ? (on("deliveries") ? "Click the map to add a stop." : aim === "start" ? "Click the map to set your start." : TOOLS[0][2]) : TOOLS.find(([t]) => t === tool)![2])}</p>
          {changes.length > 0 && <ul className="changes">
            {changes.map((c) => <li key={c.text + c.r}>{c.text}<button className="plain" aria-label={`Undo ${c.text}`} onClick={c.undo}>Undo</button></li>)}
          </ul>}
        </div>
      </main>
    </div>
  );
}

const pt = (p: LatLon) => ({ lat: p.lat, lon: p.lon });
const without = (o: Record<number, number>, r: number) => { const n = { ...o }; delete n[r]; return n; };

function PlaceField({ label, letter, value, places, onChange, armed, onArm }: { label: string; letter: string; value: Place; places: Place[]; onChange: (p: Place) => void; armed: boolean; onArm: () => void }) {
  const known = places.some((p) => p.name === value.name);
  return (
    <div className={`end ${armed ? "armed" : ""}`}>
      <i aria-hidden="true">{letter}</i>
      <label><span>{label}</span>
        <select value={value.name} onChange={(e) => onChange(places.find((p) => p.name === e.target.value)!)}>
          {!known && <option value={value.name}>{value.name}</option>}
          {places.map((p) => <option key={p.name}>{p.name}</option>)}
        </select></label>
      <button className="plain" aria-pressed={armed} aria-label={`Set ${label} on the map`} onClick={onArm}>On map</button>
    </div>
  );
}

function Slide({ label, value, min = 0, max, step = 1, unit = "", show = true, onChange }: { label: string; value: number; min?: number; max: number; step?: number; unit?: string; show?: boolean; onChange: (n: number) => void }) {
  return <label className="slide"><span>{label}{show && <b>{value}{unit}</b>}</span><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} /></label>;
}

const TURN: Record<string, string> = { start: "Start on", straight: "Continue on", left: "Turn left onto", right: "Turn right onto", "u-turn": "Make a U-turn onto" };
function Steps({ steps }: { steps: Step[] }) {
  return <details className="steps"><summary>{steps.length} {steps.length === 1 ? "step" : "steps"}</summary>
    <ol>{steps.map((s, i) => <li key={i}><span>{TURN[s.turn]} {s.road}</span><span className="soft">{km(s.metres)}</span></li>)}</ol></details>;
}

function versus(r: Route, first: Route) {
  const t = r.seconds - first.seconds, m = first.rupees - r.rupees;
  const time = Math.abs(t) < 30 ? "About as quick" : `${mins(Math.abs(t))} ${t > 0 ? "slower" : "quicker"}`;
  return Math.abs(m) < 1 ? time : `${time}, ₹${Math.abs(m) < 10 ? Math.abs(m).toFixed(1) : Math.round(Math.abs(m))} ${m > 0 ? "cheaper" : "dearer"}`;
}

function why(r: Route, all: Record<Goal, Route>, want: Goal | "mix") {
  const f = all.time, extra = r.turn_seconds >= 60 ? ` ${mins(r.turn_seconds)} of this trip goes on turning at junctions.` : "";
  if (want === "time") {
    const s = all.distance, gain = s.seconds - r.seconds, more = r.metres - s.metres;
    return (gain < 30 ? "The shortest route is just as quick today." : `It saves ${mins(gain)} over the shortest route by driving ${km(Math.max(0, more))} further.`) + extra;
  }
  const late = r.seconds - f.seconds, less = f.rupees - r.rupees;
  if (late < 30 && Math.abs(less) < 1) return "It matches the fastest route here." + extra;
  return `Compared with the fastest route it takes ${late < 30 ? "about the same time" : `${mins(late)} longer`} and costs ${Math.abs(less) < 1 ? "the same" : `₹${Math.round(Math.abs(less)) || 1} ${less > 0 ? "less" : "more"}`}.` + extra;
}

function bestLeave(d: { hour: number; seconds: number }[]) {
  const day = d.filter((x) => x.hour >= 7 && x.hour <= 21);
  const lo = day.reduce((a, b) => (b.seconds < a.seconds ? b : a)), hi = day.reduce((a, b) => (b.seconds > a.seconds ? b : a));
  return `Between 7 am and 9 pm, leaving at ${clock(lo.hour)} is quickest (${mins(lo.seconds)}). Leaving at ${clock(hi.hour)} takes ${mins(hi.seconds)}.`;
}

function saved(t: Tour) {
  const a = t.typed_seconds - t.seconds, b = t.greedy_seconds - t.seconds;
  if (a < 30 && b < 30) return "This is the best possible order, and your own order was just as good.";
  return `This is the best possible order. It saves ${a < 30 ? "nothing" : mins(a)} over the order you added them in, and ${b < 30 ? "nothing" : mins(b)} over always driving to the nearest stop.`;
}

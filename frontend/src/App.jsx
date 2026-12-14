import { useCallback, useEffect, useRef, useState } from "react";
import MapView from "./MapView";
import { analyzeRoutes, fetchHeatmap } from "./api";
import { daysNeeded, fetchWeather } from "./weather";
import { COLORS, LEVELS, ROUTE_COLORS, fmtDuration, fmtTime } from "./risk";

const defaultDeparture = () => {
  const d = new Date(Date.now() + 3600e3);
  d.setMinutes(0, 0, 0);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export default function App() {
  const [form, setForm] = useState({ origin: "", destination: "", departure: defaultDeparture(), load: 35000, interval: 25 });
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState(null);
  const [heat, setHeat] = useState(null);
  const [heatState, setHeatState] = useState("idle"); // idle | loading | error
  const [hour, setHour] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const abort = useRef(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    abort.current?.abort();
    const ctl = (abort.current = new AbortController());
    setLoading(true); setError(""); setResult(null); setHeat(null); setHour(0);
    const common = { departure: new Date(form.departure).toISOString(), load_lb: Number(form.load) };
    try {
      const req = { ...common, origin: form.origin, destination: form.destination, interval_mi: Number(form.interval) };
      let res = await analyzeRoutes(req, ctl.signal);
      if (res.needs_weather) {  // server lists the points; the browser fetches forecasts itself
        const wx = await fetchWeather(res.weather_points, res.weather_days, ctl.signal);
        res = await analyzeRoutes({ ...req, weather: wx }, ctl.signal);
      }
      setResult(res); setSelected(res.recommended_id); setLoading(false);
      setHeatState("loading");
      const heatUntil = Math.floor(new Date(common.departure).getTime() / 3600e3) * 3600e3 + 49 * 3600e3;
      fetchWeather(res.corridor_points, daysNeeded(heatUntil), ctl.signal)
        .then((wx) => fetchHeatmap({ ...common, points: res.corridor_points, weather: wx }, ctl.signal))
        .then((h) => { setHeat(h); setHeatState("idle"); })
        .catch((err) => err.name !== "AbortError" && setHeatState("error"));
    } catch (err) {
      if (err.name === "AbortError") return;
      setError(err.message); setLoading(false);
    }
  };

  const select = useCallback((id) => setSelected(id), []);
  const heatTime = heat ? new Date(new Date(heat.start).getTime() + hour * 3600e3) : null;

  return (
    <div className="app">
      <aside className="panel">
        <h1>Weather-aware truck routing</h1>
        <form onSubmit={submit} className="form">
          <label>Origin<input required value={form.origin} onChange={set("origin")} placeholder="Chicago, IL" /></label>
          <label>Destination<input required value={form.destination} onChange={set("destination")} placeholder="Denver, CO" /></label>
          <label>Departure<input required type="datetime-local" value={form.departure} onChange={set("departure")} /></label>
          <div className="row">
            <label>Load (lb)<input required type="number" min="0" max="200000" step="500" value={form.load} onChange={set("load")} /></label>
            <label>Checkpoint every
              <select value={form.interval} onChange={set("interval")}>
                <option value={10}>10 mi</option><option value={25}>25 mi</option><option value={50}>50 mi</option>
              </select>
            </label>
          </div>
          <button disabled={loading}>{loading ? "Analyzing routes…" : "Find safest route"}</button>
        </form>

        {error && <div className="error" role="alert">{error}</div>}
        {loading && <div className="skeleton">Fetching routes and forecasts at each ETA…</div>}

        {result && (
          <>
            <div className="reco">
              <strong>Recommended: {result.routes.find((r) => r.recommended).name}</strong>
              <p>{result.explanation}</p>
            </div>
            <p className="muted">Times shown in your local time zone. {result.origin.name.split(",")[0]} → {result.destination.name.split(",")[0]}</p>
            <ul className="routes">
              {[...result.routes].sort((a, b) => a.rank - b.rank).map((r) => (
                <li key={r.id}>
                  <button className={`card ${selected === r.id ? "on" : ""}`} onClick={() => select(r.id)} style={{ "--rc": ROUTE_COLORS[r.id % 3] }}>
                    <div className="card-head">
                      <span className="name">{r.name}</span>
                      {r.recommended && <span className="tag">Recommended</span>}
                      {r.stats.blocked && <span className="tag bad">No Travel zone</span>}
                      <span className="pill" style={{ background: COLORS[r.stats.max_level] }}>Worst: {LEVELS[r.stats.max_level]}</span>
                    </div>
                    <div className="muted">{r.summary}</div>
                    <dl>
                      <div><dt>Distance</dt><dd>{Math.round(r.distance_mi)} mi</dd></div>
                      <div><dt>Drive time</dt><dd>{fmtDuration(r.duration_s)}</dd></div>
                      <div><dt>Arrive</dt><dd>{fmtTime(r.arrival)}</dd></div>
                      <div><dt>Avg risk</dt><dd>{r.stats.avg_risk} / 4</dd></div>
                      <div><dt>No Travel mi</dt><dd>{r.stats.no_travel_miles}</dd></div>
                      <div><dt>Severe mi</dt><dd>{r.stats.severe_miles}</dd></div>
                      <div><dt>High mi</dt><dd>{r.stats.high_miles}</dd></div>
                    </dl>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </aside>

      <main className="stage">
        <MapView result={result} selectedId={selected} onSelect={select} heat={heat} hour={hour} />
        <div className="legend" aria-label="Risk legend">
          {LEVELS.map((l, i) => <span key={l}><i style={{ background: COLORS[i] }} />{l}</span>)}
        </div>
        {result && (
          <div className="slider">
            <div className="slider-top">
              <strong>Weather heatmap</strong>
              <span>
                {heatState === "loading" && "Loading forecast…"}
                {heatState === "error" && "Heatmap unavailable. Try again."}
                {heat && `+${hour}h · ${heatTime.toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}`}
              </span>
            </div>
            <input type="range" min="0" max="48" step="1" value={hour} disabled={!heat}
              onChange={(e) => setHour(Number(e.target.value))} aria-label="Forecast hour, 0 to 48" />
          </div>
        )}
      </main>
    </div>
  );
}

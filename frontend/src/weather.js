// Fetches hourly forecasts directly from Open-Meteo in the user's browser, so
// requests come from the visitor's own IP rather than a shared server IP.
const URL_ = "https://api.open-meteo.com/v1/forecast";
const CHUNK = 50;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const keyOf = (p) => `${p.lat.toFixed(1)},${p.lon.toFixed(1)}`;

// Number of forecast days needed to cover `untilMs` (Open-Meteo days start at 00:00 GMT today).
export const daysNeeded = (untilMs) =>
  Math.max(1, Math.min(16, Math.floor(untilMs / 864e5) - Math.floor(Date.now() / 864e5) + 1));

async function fetchChunk(points, days, signal) {
  const q = new URLSearchParams({
    latitude: points.map((p) => p.lat.toFixed(1)).join(","),
    longitude: points.map((p) => p.lon.toFixed(1)).join(","),
    hourly: "wind_speed_10m,rain,snowfall",
    wind_speed_unit: "mph", timezone: "GMT", forecast_days: String(days),
  });
  for (let attempt = 0; attempt < 3; attempt++) {
    const res = await fetch(`${URL_}?${q}`, { signal });
    if (res.status === 429) { await sleep(1500 * (attempt + 1)); continue; }
    if (!res.ok) throw new Error(`Weather service error (${res.status}).`);
    const json = await res.json();
    return Array.isArray(json) ? json : [json];
  }
  throw new Error("The weather service is rate-limiting your network. Wait a minute and try again.");
}

/** Returns { "lat,lon": { start, wind[mph], rain[in/hr], snow[in/hr] } } */
export async function fetchWeather(points, days, signal) {
  const out = {};
  for (let i = 0; i < points.length; i += CHUNK) {
    const chunk = points.slice(i, i + CHUNK);
    const items = await fetchChunk(chunk, days, signal);
    items.forEach((item, j) => {
      const h = item.hourly;
      out[keyOf(chunk[j])] = {
        start: `${h.time[0]}:00Z`,
        wind: h.wind_speed_10m.map((v) => +(v || 0).toFixed(1)),
        rain: h.rain.map((v) => +((v || 0) / 25.4).toFixed(3)),     // mm/h -> in/hr
        snow: h.snowfall.map((v) => +((v || 0) / 2.54).toFixed(3)), // cm/h -> in/hr
      };
    });
  }
  return out;
}

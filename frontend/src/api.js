const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function post(path, body, signal) {
  let res;
  try {
    res = await fetch(`${API}${path}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error("Cannot reach the server. Check your connection and try again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

export const analyzeRoutes = (body, signal) => post("/api/analyze", body, signal);
export const fetchHeatmap = (body, signal) => post("/api/heatmap", body, signal);

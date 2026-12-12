export const LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"];
export const COLORS = ["#2f9e5e", "#e3c11b", "#ee8a1f", "#d4322a", "#5b1020"];
export const ROUTE_COLORS = ["#1d6fd8", "#7a3fc4", "#0f8a8a"];

export const fmtDuration = (s) => {
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return `${h}h ${String(m).padStart(2, "0")}m`;
};
export const fmtTime = (iso) =>
  new Date(iso).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });

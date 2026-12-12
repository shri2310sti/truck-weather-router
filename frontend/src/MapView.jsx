import { useEffect, useRef } from "react";
import L from "./leafletSetup";
import "leaflet.heat";
import { COLORS, LEVELS, ROUTE_COLORS, fmtTime } from "./risk";

const HEAT_GRADIENT = { 0.25: "#e3c11b", 0.5: "#ee8a1f", 0.75: "#d4322a", 1: "#5b1020" };

const pin = (t) => L.divIcon({ className: "pin", html: t, iconSize: [26, 26] });

function popup(route, c) {
  const driver = c.driver ? ` (${c.driver})` : "";
  return `<div class="pop"><strong>${route.name} · mile ${c.mile}</strong><br/>
    ETA ${fmtTime(c.eta)}<br/>
    Wind ${c.wind_mph} mph · Rain ${c.rain_in_hr} in/hr · Snow ${c.snow_in_hr} in/hr<br/>
    <span class="pill" style="background:${COLORS[c.level]}">${c.risk}${driver}</span>
    ${c.load_rule ? `<br/><em>${c.load_rule}</em>` : ""}
    ${c.beyond_forecast ? "<br/><em>Beyond forecast range; last value used</em>" : ""}</div>`;
}

export default function MapView({ result, selectedId, onSelect, heat, hour }) {
  const el = useRef(null);
  const map = useRef(null);
  const routeLayer = useRef(null);
  const heatLayer = useRef(null);

  useEffect(() => {
    map.current = L.map(el.current, { preferCanvas: true, zoomControl: true }).setView([39.5, -98.35], 4);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors", maxZoom: 18,
    }).addTo(map.current);
    routeLayer.current = L.layerGroup().addTo(map.current);
    heatLayer.current = L.heatLayer([], { radius: 38, blur: 30, max: 1, minOpacity: 0.35, gradient: HEAT_GRADIENT }).addTo(map.current);
    return () => map.current.remove();
  }, []);

  // Routes, checkpoints, endpoints
  useEffect(() => {
    const g = routeLayer.current;
    g.clearLayers();
    if (!result) return;
    const sorted = [...result.routes].sort((a, b) => (a.id === selectedId) - (b.id === selectedId)); // selected on top
    sorted.forEach((r) => {
      const sel = r.id === selectedId;
      const color = ROUTE_COLORS[r.id % 3];
      const line = L.polyline(r.geometry, { color, weight: sel ? 6 : 4, opacity: sel ? 0.95 : 0.45, dashArray: sel ? null : "8 8" });
      line.on("click", () => onSelect(r.id)).addTo(g);
      r.checkpoints.forEach((c) => {
        L.circleMarker([c.lat, c.lon], {
          radius: sel ? 7 : 4, color: "#fff", weight: sel ? 2 : 1, fillColor: COLORS[c.level], fillOpacity: sel ? 1 : 0.7,
        }).bindPopup(popup(r, c)).addTo(g);
      });
    });
    const o = result.origin, d = result.destination;
    L.marker([o.lat, o.lon], { icon: pin("A") }).bindTooltip("Origin").addTo(g);
    L.marker([d.lat, d.lon], { icon: pin("B") }).bindTooltip("Destination").addTo(g);
  }, [result, selectedId, onSelect]);

  useEffect(() => {
    if (result) map.current.fitBounds(L.latLngBounds(result.routes.flatMap((r) => r.geometry)), { padding: [40, 40] });
  }, [result]);

  // Heat layer: only setLatLngs on slider change (no layer re-creation)
  useEffect(() => {
    const pts = heat ? heat.points.map((p) => [p.lat, p.lon, p.scores[hour] / 4]).filter((p) => p[2] > 0) : [];
    heatLayer.current.setLatLngs(pts);
  }, [heat, hour]);

  return <div ref={el} className="map" role="region" aria-label="Route map" />;
}

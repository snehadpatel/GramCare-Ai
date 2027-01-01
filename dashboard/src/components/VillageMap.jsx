import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

/**
 * Interactive Leaflet map plotting monitored villages, active window counts,
 * and highlighted potential hotspot / cluster areas.
 */
export default function VillageMap({ villages = [], clusters = [] }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [19.24, 72.98],
      zoom: 10,
      scrollWheelZoom: false,
    });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;
    layer.clearLayers();

    const clusterVillages = new Set(clusters.flatMap((c) => c.villages || []));
    const bounds = [];

    for (const v of villages) {
      if (v.lat == null || v.lng == null) continue;
      const lat = Number(v.lat);
      const lng = Number(v.lng);
      bounds.push([lat, lng]);

      const isHotspot = Boolean(v.is_potential_hotspot);
      const inCluster = clusterVillages.has(v.village_id);
      const color = isHotspot ? "#dc2626" : inCluster ? "#d97706" : "#0f766e";
      const radius = Math.max(9, Math.min(28, 7 + (v.active_window_cases || 0) * 1.8));

      const marker = L.circleMarker([lat, lng], {
        radius,
        color,
        weight: 2.5,
        fillColor: color,
        fillOpacity: 0.35,
      });

      marker.bindPopup(
        `<strong>${v.name || v.village_id}</strong><br/>` +
          `Active 7d cases: <strong>${v.active_window_cases}</strong><br/>` +
          `Total tracked: ${v.total_tracked_cases}<br/>` +
          `Baseline avg: ${v.baseline_avg_cases}<br/>` +
          `Status: ${isHotspot ? "Potential Hotspot" : inCluster ? "Cluster Neighbor" : "Normal Activity"}`
      );
      marker.addTo(layer);
    }

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 12 });
    }
  }, [villages, clusters]);

  return (
    <div
      ref={containerRef}
      className="village-map"
      aria-label="Village hotspot map"
    />
  );
}

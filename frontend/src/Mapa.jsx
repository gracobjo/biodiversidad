import { useEffect } from "react";
import L from "leaflet";
import { CircleMarker, GeoJSON, LayersControl, MapContainer, Popup, WMSTileLayer, useMap } from "react-leaflet";

export const COLORES = {
  critica: "#EF4444",
  protegida: "#F59E0B",
  invasora: "#8B5CF6",
  revision: "#2563EB",
  general: "#9CA3AF",
};

function Encuadrar({ resultado }) {
  const mapa = useMap();
  useEffect(() => {
    if (resultado) {
      const bounds = L.geoJSON(resultado.buffer).getBounds();
      if (bounds.isValid()) mapa.fitBounds(bounds, { padding: [30, 30], maxZoom: 16 });
    }
  }, [mapa, resultado]);
  return null;
}

export default function Mapa({ resultado, mostrarGeneral }) {
  return (
    <MapContainer center={[40.1, -3.7]} zoom={6} className="mapa" aria-label="Mapa del cribado ambiental">
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Ortofoto PNOA">
          <WMSTileLayer url="https://www.ign.es/wms-inspire/pnoa-ma" layers="OI.OrthoimageCoverage"
            format="image/jpeg" attribution="© Instituto Geográfico Nacional de España (PNOA)" />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Mapa topográfico">
          <WMSTileLayer url="https://www.ign.es/wms-inspire/mapa-raster" layers="mtn_rasterizado"
            format="image/jpeg" attribution="© Instituto Geográfico Nacional de España" />
        </LayersControl.BaseLayer>
      </LayersControl>
      {resultado && <>
        <Encuadrar resultado={resultado} />
        <GeoJSON key={`buffer-${resultado.id}`} data={resultado.buffer}
          style={{ color: "#2563eb", weight: 2, dashArray: "8 7", fillColor: "#60a5fa", fillOpacity: 0.06 }} />
        <GeoJSON key={`parcela-${resultado.id}`} data={resultado.parcela}
          style={{ color: "#00bfff", weight: 3, fillColor: "#00bfff", fillOpacity: 0.2 }} />
        {resultado.ocurrencias.features.filter((f) => mostrarGeneral || f.properties.prioridad !== "general").map((f) => {
          const p = f.properties;
          const [lon, lat] = f.geometry.coordinates;
          return <CircleMarker key={p.key} center={[lat, lon]} radius={5}
            pathOptions={{ color: COLORES[p.prioridad] || COLORES.general, fillOpacity: 0.85, weight: 1 }}>
            <Popup>
              <strong>{p.species || p.scientificName}</strong><br />
              {p.estatus_legal?.join(", ") || (p.estatus_pendiente?.length || p.coincidencias_legales?.length
                ? "Sin estatus aplicado" : "Sin coincidencia legal")}<br />
              {!!p.estatus_pendiente?.length && <>Pendiente de revisión: {p.estatus_pendiente.join(", ")}<br /></>}
              {!!p.estatus_fuera_ambito?.length && <>Fuera de ámbito: {p.estatus_fuera_ambito.join(", ")}<br /></>}
              {p.taxonomia_incompleta && <>Taxonomía GBIF incompleta.<br /></>}
              Distancia: {Number(p.distancia_m).toFixed(0)} m<br />
              <a href={p.url_gbif} target="_blank" rel="noreferrer">Ver registro GBIF</a>
            </Popup>
          </CircleMarker>;
        })}
      </>}
    </MapContainer>
  );
}

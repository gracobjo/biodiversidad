import { useMemo, useState } from "react";
import Mapa, { COLORES } from "./Mapa.jsx";

const CATEGORIAS = [
  ["critica", "Críticas"], ["protegida", "Protegidas"],
  ["invasora", "Invasoras"], ["revision", "Pendientes de revisión"], ["general", "General"],
];
const ANIO = new Date().getFullYear();
const EJEMPLOS_REFERENCIA = ["3662001TF3136S", "3663610TF3136D", "11039A02800024"];

async function errorRespuesta(respuesta) {
  const data = await respuesta.json().catch(() => null);
  if (typeof data?.detail === "string") return data.detail;
  return data?.detail ? JSON.stringify(data.detail) : `Error HTTP ${respuesta.status}`;
}

function descargar(blob, nombre) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  try {
    enlace.click();
  } finally {
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

function DetalleLegal({ coincidencias }) {
  if (!coincidencias?.length) return null;
  const estados = { pendiente_revision: "Pendiente de revisión", aplicada: "Coincidencia aplicada",
    fuera_ambito: "Fuera de ámbito", excepcion: "Excluida por excepción" };
  return <details><summary>Detalles del catálogo</summary>
    {coincidencias.map((c, i) => <div key={i}>
      <strong>{c.rango}: {c.nombre || "Sin nombre"} — {c.estatus.join(", ")}</strong>
      <small>{estados[c.estado] || `Estado: ${c.estado}`}</small>
      {c.motivos?.map((motivo) => <small key={motivo}>{motivo}</small>)}
      {c.ambito && <small>Ámbito: {c.ambito}</small>}
      {c.region_aproximada && <small>Región aproximada: {c.region_aproximada}</small>}
      {c.nota && <small>Nota: {c.nota}</small>}
      {c.texto_original && <small>Texto original: {c.texto_original}</small>}
      {c.origen && <small>Origen: {c.origen}</small>}
      {c.taxon_id_mite != null && <small>ID MITECO: {c.taxon_id_mite}</small>}
      {c.nombre_comun_catalogo && <small>Nombre común del catálogo: {c.nombre_comun_catalogo}</small>}
      {c.grupo_catalogo && <small>Grupo del catálogo: {c.grupo_catalogo}</small>}
      {c.poblaciones?.map((p, indice) => <small key={indice}>Población: {p.poblacion} ({p.estatus})</small>)}
    </div>)}
  </details>;
}

export default function App() {
  const [tipo, setTipo] = useState("referencia");
  const [referencia, setReferencia] = useState("");
  const [archivo, setArchivo] = useState(null);
  const [radio, setRadio] = useState(1000);
  const [desde, setDesde] = useState(ANIO - 14);
  const [resultado, setResultado] = useState(null);
  const [mostrarGeneral, setMostrarGeneral] = useState(false);
  const [busqueda, setBusqueda] = useState("");
  const [orden, setOrden] = useState("asc");
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");

  const especies = useMemo(() => {
    if (!resultado) return [];
    return resultado.especies.filter((e) => e.nombre_cientifico.toLowerCase().includes(busqueda.toLowerCase()))
      .slice().sort((a, b) => orden === "asc"
        ? a.distancia_minima_m - b.distancia_minima_m : b.distancia_minima_m - a.distancia_minima_m);
  }, [resultado, busqueda, orden]);

  async function analizar(evento) {
    evento.preventDefault();
    setError("");
    if (tipo === "referencia" && !/^(?:[A-Za-z0-9]{14}|[A-Za-z0-9]{20})$/.test(referencia.trim())) {
      setError("Introduzca una referencia de 14 o 20 caracteres alfanuméricos."); return;
    }
    if (tipo === "archivo" && !archivo) { setError("Seleccione un archivo."); return; }
    if (!Number.isInteger(Number(desde)) || desde < ANIO - 99 || desde > ANIO) {
      setError("El año debe estar dentro de los últimos 100 años."); return;
    }
    const periodo = ANIO - Number(desde) + 1;
    setResultado(null);
    setOcupado(true);
    try {
      let respuesta;
      if (tipo === "archivo") {
        const formulario = new FormData();
        formulario.append("archivo", archivo);
        formulario.append("radio_m", radio);
        formulario.append("periodo_anios", periodo);
        respuesta = await fetch("/api/cribados/archivo", { method: "POST", body: formulario });
      } else {
        respuesta = await fetch("/api/cribados", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ referencia_catastral: referencia.trim(), radio_m: Number(radio), periodo_anios: periodo }),
        });
      }
      if (!respuesta.ok) throw new Error(await errorRespuesta(respuesta));
      setResultado({ ...await respuesta.json(), id: Date.now() });
    } catch (e) {
      setError(e.message);
    } finally { setOcupado(false); }
  }

  async function exportar(formato) {
    setError("");
    setOcupado(true);
    try {
      const respuesta = await fetch(`/api/exportar/${formato}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(resultado),
      });
      if (!respuesta.ok) throw new Error(await errorRespuesta(respuesta));
      descargar(await respuesta.blob(), `cribado.${formato === "excel" ? "xlsx" : "pdf"}`);
    } catch (e) {
      setError(e.message);
    } finally { setOcupado(false); }
  }

  function descargarNombres() {
    setError("");
    try {
      const nombres = [...new Set(resultado.especies.map((e) => e.nombre_cientifico.replace(/[\r\n]+/g, " ").trim()))]
        .filter(Boolean).sort((a, b) => a.localeCompare(b, "es"));
      descargar(new Blob([nombres.join("\n") + "\n"], { type: "text/plain;charset=utf-8" }), "especies_detectadas.txt");
    } catch (e) {
      setError(`No se pudo descargar la lista de nombres: ${e.message}`);
    }
  }

  return <main className="aplicacion">
    <aside className="panel">
      <header><span className="marca">BIODIVERSIDAD / GIS</span><h1>Cribado ambiental</h1>
        <p>Consulta preliminar de biodiversidad para una parcela.</p></header>
      <form onSubmit={analizar}>
        <h2>Área de estudio</h2>
        <label htmlFor="tipo">Origen de la parcela</label>
        <select id="tipo" value={tipo} onChange={(e) => { setTipo(e.target.value); setArchivo(null); }}>
          <option value="referencia">Referencia catastral</option><option value="archivo">Subir archivo</option>
        </select>
        {tipo === "referencia" ? <>
          <label htmlFor="referencia">Referencia catastral</label>
          <input key="referencia" id="referencia" value={referencia} onChange={(e) => setReferencia(e.target.value)}
            placeholder="14 o 20 caracteres" maxLength={20} autoComplete="off" />
          <small>Ejemplos de prueba: selecciona uno y pulsa «Analizar parcela».</small>
          <div className="ejemplos" aria-label="Referencias catastrales de ejemplo">
            {EJEMPLOS_REFERENCIA.map((ejemplo) => <button key={ejemplo} type="button" disabled={ocupado}
              onClick={() => setReferencia(ejemplo)}>{ejemplo}</button>)}
          </div>
          <small>Con un catálogo vacío, activa «Mostrar citas generales en el mapa» después del análisis.</small>
        </> : <>
          <label htmlFor="archivo">Archivo vectorial</label>
          <input key="archivo" id="archivo" type="file" accept=".geojson,.kml,.zip" onChange={(e) => setArchivo(e.target.files[0] || null)} />
          <small>GeoJSON, KML o ZIP con SHP, SHX, DBF y PRJ. Máximo 20 MiB.</small>
        </>}
        <div className="fila">
          <div><label htmlFor="radio">Radio</label>
            <select id="radio" value={radio} onChange={(e) => setRadio(Number(e.target.value))}>
              <option value={1000}>1 km</option><option value={5000}>5 km</option><option value={10000}>10 km</option>
            </select></div>
          <div><label htmlFor="desde">Año desde</label>
            <input id="desde" type="number" min={ANIO - 99} max={ANIO} value={desde}
              onChange={(e) => setDesde(e.target.value)} required /></div>
        </div>
        <button className="principal" type="submit" disabled={ocupado}>{ocupado ? "Procesando…" : "Analizar parcela"}</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {resultado && <section>
        <div className="cabecera"><div><h2>Resultados</h2><p>{resultado.ocurrencias.features.length} citas con nombre</p></div>
          <span className="etiqueta">PRELIMINAR</span></div>
        <div className="metricas">
          {CATEGORIAS.map(([clave, nombre]) => <div className="metrica" key={clave}>
            <span><i style={{ backgroundColor: COLORES[clave] }} />{nombre}</span>
            <strong>{resultado.especies.filter((e) => e.prioridad === clave).length}</strong>
          </div>)}
        </div>
        <label className="casilla"><input type="checkbox" checked={mostrarGeneral}
          onChange={(e) => setMostrarGeneral(e.target.checked)} /> Mostrar citas generales en el mapa</label>
        <div className="acciones">
          <button type="button" disabled={ocupado} onClick={() => exportar("excel")}>Exportar Excel</button>
          <button type="button" disabled={ocupado} onClick={() => exportar("pdf")}>Exportar PDF</button>
        </div>
        <h2>Cómo contrastar los resultados</h2>
        <ol className="pasos">
          <li>Exporta el Excel: «Resumen_Especies» contiene los nombres y las citas.</li>
          <li>Descarga también la lista de nombres para revisarlos. Incluye todos los nombres, aunque filtres la tabla.</li>
          <li>Contrasta cada taxón con el <a href="https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-proteccion-especial/ce-proteccion-listado-situacion.html" target="_blank" rel="noreferrer">LESRPE y CEEA</a> y el <a href="https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-exoticas-invasoras/ce-eei-catalogo.html" target="_blank" rel="noreferrer">catálogo de invasoras</a>; revisa normativa y ámbito aplicable.</li>
          <li>Prepara o actualiza el catálogo JSON con las categorías verificadas. Detén el cribado en Streamlit, selecciona el nuevo catálogo y vuelve a analizar.</li>
        </ol>
        <p>Un catálogo vacío o incompleto no identifica toda la protección; la lista de citas no es un catálogo legal.</p>
        <p>Las coincidencias pendientes no se incorporan al estatus aplicado; requieren revisión experta.</p>
        <p>Las regiones calculadas mediante cajas geográficas son aproximadas y requieren comprobación.</p>
        {resultado.catalogo_metadata?.fuente && <p>Fuente del catálogo: {resultado.catalogo_metadata.fuente}.</p>}
        {resultado.catalogo_metadata?.aviso && <p className="aviso">{resultado.catalogo_metadata.aviso}</p>}
        <div className="acciones">
          <button type="button" disabled={ocupado || resultado.especies.length === 0} onClick={descargarNombres}>Descargar nombres (.txt)</button>
        </div>
        {resultado.especies.length === 0 && <p>No se han detectado nombres para descargar.</p>}
        <h2>Especies detectadas</h2>
        <label htmlFor="buscar">Filtrar por nombre científico</label>
        <input id="buscar" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Buscar especie" />
        <div className="tabla-contenedor"><table><thead><tr><th>Especie</th><th>Citas</th><th>
          <button className="orden" type="button" onClick={() => setOrden(orden === "asc" ? "desc" : "asc")}>
            Distancia {orden === "asc" ? "↑" : "↓"}</button></th></tr></thead>
          <tbody>{especies.map((e) => <tr key={e.speciesKey ?? e.nombre_cientifico}>
            <td><i style={{ backgroundColor: COLORES[e.prioridad] }} /><em>{e.nombre_cientifico}</em>
              <small>{e.estatus_legal.join(", ") || (e.estatus_pendiente?.length || e.coincidencias_legales?.length
                ? "Sin estatus aplicado" : "Sin coincidencia legal")}</small>
              {!!e.coincidencias_legales?.some((c) => c.rango === "genero" || c.rango === "familia") &&
                <small>Taxones superiores: {[...new Set(e.coincidencias_legales
                  .filter((c) => c.rango === "genero" || c.rango === "familia")
                  .map((c) => `${c.rango}: ${c.nombre}`))].join(", ")}</small>}
              {!!e.estatus_pendiente?.length && <small>Pendiente de revisión: {e.estatus_pendiente.join(", ")}</small>}
              {!!e.estatus_fuera_ambito?.length && <small>Fuera de ámbito: {e.estatus_fuera_ambito.join(", ")}</small>}
              {e.taxonomia_incompleta && <small>Taxonomía GBIF incompleta para el catálogo.</small>}
              <DetalleLegal coincidencias={e.coincidencias_legales} /></td>
            <td>{e.registros}</td><td>{e.distancia_minima_m.toFixed(0)} m</td></tr>)}</tbody></table></div>
        <p className="aviso">La ausencia de coincidencias no demuestra ausencia de especies o protección. Requiere revisión experta.</p>
        {resultado.registros_sin_nombre > 0 && <p className="aviso">{resultado.registros_sin_nombre} registros sin nombre no se muestran.</p>}
        {resultado.registros_taxonomia_incompleta > 0 && <p className="aviso">
          {resultado.registros_taxonomia_incompleta} citas sin género o familia necesarios para revisar todos los taxones superiores.
        </p>}
      </section>}
    </aside>
    <div className="mapa-contenedor"><Mapa resultado={resultado} mostrarGeneral={mostrarGeneral} /></div>
  </main>;
}

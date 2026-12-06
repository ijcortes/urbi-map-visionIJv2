# Auditoría 2026-12-04 — Persona: comprador/arrendatario (colombiano y extranjero/nómada, en inglés)

Método: lectura de código + pruebas reales contra API local (:8012, UA `Mozilla/5.0` pasa el anti-scrape, ver `api/utils/anti_scrape.py:36-45`) y web local (:8082, navegador con `medellin-social.lang=en`). Datos de prueba `AUDIT-*` borrados al final.
No se repiten los hallazgos de `AUDITORIA_2026-11-21.md` ni de `MAPA_PROCESOS_FALTANTES.md`; se mencionan solo si siguen vigentes.

Limitación de entorno (no son bugs de la app): en la DB local faltan `raw.obras_publicas_planeadas`, `analytics.barrios_trafico_perfil`, `raw.indices_precio_vivienda` (además de `pot_usos` ya conocido) y `analytics.barrios_score_consolidado/mercado` están vacías. Por eso dan 500 local: `GET /barrios`, `/barrios?fields=map`, `/barrios/{id}`, `/barrios/comparar`, `/listings/{id}/entorno`, `POST /calculadora/simular`. En el navegador el 500 de `/barrios?fields=map` se ve como error CORS (los 500 no llevan cabecera `Access-Control-Allow-Origin`), lo que dificulta diagnosticar. El mapa igual renderiza.

## 1. Journey

| Paso | Qué probé | Res. | Evidencia |
|---|---|---|---|
| Home (EN) | Carga `/` con lang=en | ⚠ | Funciona, pero es revista de barrio, no buscador: el CTA al mapa está al final ("Explore investment map"). Cifras inventadas hardcodeadas "$1.4M/mes" y "7.2% EA" (`src/routes/index.tsx:553,561`). `<title>` queda "Your city. Your neighborhood. **Tu Historia.**" (`index.tsx:29`). Loader "LOADING EL MAP" (mala traducción de "Cargando el mapa"). |
| Mapa: carga | `/map` | ✔ | Mapa y lista cargan; modal Residential/Commercial antes de ver nada. Título de pestaña "Map de real Estate y barrios". |
| Filtros | Panel Filters en EN | ⚠ | Hay tipo, precio (COP/USD), hab., baños, estado, piso, más filtros (área, estrato, amenidades, amoblado). NO hay mascotas, administración, estacionamiento como filtro, ni "disponible desde". `listings.py:733-754`, `MapFilterBar.tsx:815`. Placeholders/labels en español en algunos puntos. |
| Tarjeta/popup | Click en pin | ✔ | Popup con precio USD y ~COP, ft². "1 semana" sin traducir en tarjeta. |
| Ficha (drawer) | `/listing/235043935` → redirige a `/map?listing=` | ⚠ | Textos rotos en EN: "Not yet hay cambios de price registrados para este property." (`ListingDrawer.tsx:1895`), "visto en 2 portales" (`:1701`), "Agent de la zone", "Con Realtor Test", "El Poblado · El Poblado · Medellin" duplicado. Candado "Sign up free to unlock neighborhood detail" (`:1965`). Propio sin foto muestra hueco vacío. |
| Contactar (WhatsApp) | Enlace `wa.me` | ⚠ | Sin login, funciona. Mensaje prellenado siempre en español ("Hola X, me interesa este inmueble") aunque la UI esté en EN (href del botón Contact). |
| Solicitar visita | Modal Schedule a visit, enviar | ✘ | Muestra "Visit requested!" pero NO hace POST ni guarda fila (DB: 0 filas, red: 0 requests a `/visitas`) para listings propios. `ListingDrawer.tsx:1097` `if (listingUrl) {POST}`; `listing.url` es null en propios (`GET /listings/235043935` → `"url":null`). Ver B1. |
| Visita por API | POST `/visitas` | ⚠ | Acepta fecha en 2020 y cuerpo sin nombre ni teléfono (201); dedupe 1 h por teléfono descarta el 2º mensaje silenciosamente. Sin campo email del comprador (`visitas.py:117-128`). |
| Barrio | `/barrio/el-poblado` | ⚠ | Página de revista (eventos, noticias, negocios, Realtor Preferido ✔). Cero datos de mercado/seguridad/precio por m²/yield (eso solo está en el mapa y gated por registro). "No listings here yet" aunque `/listings?barrio_id=236` devuelve 1: `GET /barrios/236/listings` → `total:1, listings:[]` (count y lista usan SQL distintos, y no incluye propios; `barrios.py:1203,1300`). |
| Comparador | `/comparador` logueado como comprador | ✘ | Redirige a `/planes?audiencia=agente` (precios para agentes). `beforeLoad` en `comparador.tsx:36-46`; el botón "Comparar" de la ficha (`ListingDrawer.tsx:1778`) y `ComparadorBadge.tsx:169` llevan ahí. Sin login → `/login`. |
| Calculadora/simulador | `/calculadora` → `/simulador` | ✘ | Igual: redirige a planes de agente (`simulador.tsx:69-82`), pero la tarjeta del mapa tiene botón "Simular" (`MLSPanel.tsx:589`). Además el simulador es de inversión/renta, no de costo de compra o de vivir. `POST /calculadora/simular` 500 local (env). |
| Favoritos | POST/GET `/favoritos/listings` | ⚠ | Con login ✔ y enriquecido para listings scrapeados. Para propios (agente verificado) devuelve todo NULL y enlace "ver en el mapa" con id md5 → 404 (`favoritos.py:34-64`; `GET /listings/1136372955` 404). Invitado: solo toast "Inicia sesión para guardar", sin botón ni guardado local (`ListingDrawer.tsx:1717`). |
| Alertas | Código + API | ✘ | Botón oculto (`ALERTAS_NOTIFIER_READY=false`, `ListingDrawer.tsx:51`). API crea alertas ✔ pero no hay UI para listar/borrar (`alertasMis` sin uso). Promete "si baja de precio" pero el cron solo avisa de listings NUEVOS ≤ precio (`alertas_notificar.py:34-46`); ignora propios; email con voseo argentino ("Recibís", "Podés"). |
| Historial | POST/GET `/historial` | ⚠ | API ✔; perfil tab Historial existe. Registro de vistas solo si el front lo llama (no verificado en UI). |
| Registro email | `POST /auth/register` | ⚠ | Exige habeas_data ✔, teléfono obligatorio en UI (`register.tsx:50`, placeholder "300 123 4567"). Email ya existente → misma respuesta "te enviamos un enlace" y no llega nada (callejón). Cuenta sin verificar entra igual (`REQUIRE_EMAIL_VERIFICATION=false`, sigue vigente). |
| Login email | UI + API | ✔ | OK; errores genéricos. Rate limit 5/min por IP. Placeholder "tu@email.com" no traducido. |
| Magic link | `POST /magic-link`, código verificar | ⚠ | Respuesta genérica ✔. Al verificar crea cuenta SIN `habeas_data` (`auth.py:~755`) y siempre redirige a `/map` (`login_.verificar.tsx:38`), perdiendo la ficha/`?redirect`. Email solo en español. |
| Google | `POST /auth/google` | ⚠ | Token inválido → 401 ✔. Botón no aparece sin `VITE_GOOGLE_CLIENT_ID` (esperado local). No probado de punta a punta. |
| Perfil | `/perfil` | ⚠ | Tabs Cuenta/Inmuebles/Búsqueda/Inversor/Favoritos/Historial. En EN: "Tus real Estate", "BARRIOS SAVES", "ACTIVIDAD RECENT" (mezcla). Favoritos solo en COP (`perfil.tsx` `formatCOP`). Perfil "Inversor" para un comprador/arrendatario. |
| i18n general | Recorrido EN | ⚠ | Traducción por diccionario regex sobre el DOM (`i18n.tsx`): produce Spanglish donde la frase no está. Emails y respuestas de API (ej. 404 en inglés vs alertas en español) sin idioma; `usuarios` no tiene columna `idioma`. |

## 2. Bugs y riesgos por severidad

**B1 (Crítico) — "Visita solicitada" falsa para listings propios.** Repro: abrir `/map?listing=235043935` → Schedule a visit → hora, nombre, teléfono → Request visit. UI confirma; no hay POST ni fila. Causa: `listing.url` null en propios y el guard `if (listingUrl)` (`ListingDrawer.tsx:1097`) salta el envío y aun así hace `setEnviado`. Son justo los listings de agente verificado (los que más pagan). El backend sí acepta `listing.id::text` (`visitas.py:162`), basta mandar `listing_uid` sin `_ls`/id. Lead perdido + comprador cree que quedó agendado.

**B2 (Alto) — Comparador y simulador son callejones para el comprador.** Botones "Comparar" y "Simular" visibles a todos llevan a la página de precios de agentes. Contradice MISION_VISION (todo gratis al usuario). Repro: login como comprador → ficha → Comparar, o tarjeta → Simular.

**B3 (Alto) — Magic link crea cuenta sin consentimiento de tratamiento de datos (Ley 1581)** mientras `/register` y Google lo exigen. `auth.py` insert en `verify_magic_link`.

**B4 (Alto) — Cifras falsas como prueba social:** home "$1.4M/mes", "7.2% EA" (`index.tsx:553-561`); login "100K+ propiedades, 606 barrios, 12K+ negocios" (`login.tsx:287`; BD tiene 271 barrios). Riesgo de confianza/legal.

**B5 (Alto, extranjero) — Zona horaria de la visita.** `fecha.setHours(...)` y `toISOString()` usan la zona del navegador (`ListingDrawer.tsx:~1084`); quien reserva desde fuera de Bogotá guarda otra hora UTC. Además permite elegir "Hoy 8:00 AM" cuando ya son las 4 PM (probado) y el API acepta fechas pasadas.

**B6 (Medio) — Visita sin datos de contacto del comprador:** API acepta sin nombre/teléfono ni email; sin país/idioma; teléfono solo con placeholder colombiano; sin email de confirmación al comprador; dedupe descarta el segundo mensaje/fecha sin avisar (`visitas.py:166-177`).

**B7 (Medio) — i18n roto en puntos de decisión** (ficha, "Con", "visto en N portales", `<title>` con "Tu Historia", "LOADING EL MAP", tarjeta "1 semana"). WhatsApp prellenado y todos los emails transaccionales solo en español.

**B8 (Medio) — Favoritos de propios en blanco y enlace 404** (`favoritos.py:34-64`); invitado no puede guardar y pierde la intención tras loguear.

**B9 (Medio) — Alertas:** botón oculto, sin gestión, promesa ≠ lógica (nuevos vs bajada de precio), solo barrio+precio (sin hab./amoblado), no cubre propios, voseo.

**B10 (Medio) — Registro con email existente** responde igual y no envía nada; usuario Google/magic previo se queda esperando. Registro pide teléfono obligatorio (fricción para extranjero sin línea local).

**B11 (Bajo) — `/barrios/{id}/listings`**: `total` ≠ longitud (count/lista distintos) y excluye propios → "No listings here yet" falso.

**B12 (Bajo) — Los 500 salen sin CORS** → consola muestra "CORS" en vez del error real; textos de error de API mezclan inglés/español.

Confirmado que sigue vigente de la auditoría previa: verificación de email no obligatoria (`dependencies.py:29`).

## 3. LO QUE NO ESTAMOS CONSIDERANDO

1. **Filtros y datos de arriendo reales: administración, mascotas, depósito, duración mínima, servicios incluidos, internet (Mbps), disponible desde.** Hoy ni el schema ni el filtro los tienen (`administracion` llega null). Para arrendatario/nómada es decisivo. Esfuerzo: M (L si hay que extraerlos de los portales).
2. **Estancias de 1 a 6 meses amobladas ("nómada mode"):** filtro "apto nómada" (amoblado + internet + contrato flexible + mensual en USD). Hay datos Airbnb en analytics pero no en la búsqueda. M.
3. **Guía "cómo arrendar/comprar siendo extranjero":** requisitos de contrato (fiador/codeudor, depósito, cédula de extranjería/pasaporte), compra (inversión extranjera en Banco de la República, notaría, impuestos, costos de cierre). Checklist bilingüe en la ficha. S contenido, M con calculadora.
4. **Calculadora de costo total para el comprador/arrendatario** (mensual + admin + servicios + depósito + costos de cierre) con COP/USD y TRM; el simulador actual es solo de rentabilidad y está bloqueado. M.
5. **Contenido de listings en inglés:** descripción traducida, títulos y enums del API en EN, WhatsApp/emails según idioma; guardar `idioma` y `país` en `usuarios`/visita para que el agente sepa que atiende un extranjero. M.
6. **Visita virtual/videollamada y "Tour remoto":** opción de videollamada en el modal (el nómada llega después). Más calendario con zona horaria explícita (hora de Medellín, mostrando la local del usuario) e invitación .ics por email al comprador. S-M.
7. **Confianza del aviso:** badge "visto hace N horas / verificado disponible", reporte de precio real vs publicado, alerta de estafa (anticipo antes de ver), agente verificado con reseñas visibles en la ficha. Ya hay `report-broken-link`, falta exponer frescura y consejos antiestafa. S-M.
8. **Búsquedas guardadas y alertas por filtros** (zona + hab. + amoblado + presupuesto), con resumen semanal en el idioma del usuario y push/WhatsApp; hoy solo "alerta por barrio". M.
9. **Favoritos de invitado (localStorage) que se fusionan al login**, y volver exactamente a la ficha tras magic link/Google (`?redirect`). Sube conversión a registro. S.
10. **Comparador libre para el usuario** (2-4 inmuebles lado a lado, precio/m², barrio, tiempo al trabajo/coworking) o retirar los botones; hoy solo agentes. M.
11. **Datos de vida diaria del barrio para el nómada:** coworkings, gimnasios, supermercados, velocidad de internet real, ruido, seguridad nocturna, transporte (Metro, tiempos) en el barrio y en la ficha SIN pedir registro (la misión promete "información de barrio sin fricción"). Hoy el detalle está tras muro de registro y la página de barrio es solo revista. M-L.
12. **Seguimiento post-contacto al comprador:** email/WhatsApp de confirmación "tu agente X recibió tu solicitud", estado de la visita (pendiente/confirmada/realizada) visible en su perfil, y encuesta de resultado. Cierra el vacío ya anotado (no se guarda país ni resultado) y da prueba de valor. M.

## Notas de prueba / limpieza
- Entorno actualizado (301 listings) permitió probar favoritos con listing scrapeado ✔, visitas con URL real ✔, filtros de `/listings` ✔ (129 arriendos sembrados). Seguían en 500 los endpoints de barrio/entorno/simular por tablas ausentes (ver arriba).
- Creados y luego borrados: usuario `audit-comprador@example.com` y sus tokens/alerta/historial/favoritos; 2 visitas de prueba; favorito de `extranjero.dev`. No se tocó el puerto 8011, `.env` ni medellinsocial.com. No se editó código fuente.

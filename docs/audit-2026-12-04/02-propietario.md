# Auditoría 2026-12-04 — Persona: Propietario/vendedor

Entorno: API local :8012, web :8082, DB local. Datos de prueba `AUDIT-` / `audit-prop-*` (borrados al final; pgcrypto temporal también). No se editó código. Hallazgos ya conocidos de `AUDITORIA_2026-11-21.md` (modelo de ingresos 3 % vs "sin comisión", webhooks, slots sin idempotencia) no se repiten; el 3 % en `vender.tsx:248,1066` sigue vigente.

Limitaciones: `admin.dev@example.com` (rol admin) recibe 403 en `/admin/listings/*` porque `require_admin` exige `email == ADMIN_EMAIL` (`api/routers/admin.py:28-42`): aprobar/rechazar se verificó por lectura de código, no en vivo. `realtor.dev@example.com` no tiene fila en `agent` (403 "no es un agente") → aceptar/tomar del pool se verificó por código + estado de DB. SMTP vaciado: no se pudo ver ningún email, pero se verificó por código qué emails existen.

## 1. Journey

| Paso | Qué probé | Res. | Evidencia |
|---|---|---|---|
| /vender (landing) | Lectura | ⚠ | Promete "Activo en <24h" y "3 % comisión" (`vender.tsx:248,1171`); "Publicar con destacado" ($1.000 USD) es un `<a href="/publicar">` sin pago (`vender.tsx:1028-1046`) |
| Registro/login | Login con usuario creado | ✔ | rate-limit 3/min registro, 5/min login (compartido por IP) |
| OTP teléfono | `POST /verificar-telefono/enviar` con teléfono `abcdefg` + confirmar | ⚠ | Verificó "abcdefg". El código va por **email**, no al teléfono (`listings_propios.py:160-190`); queda en claro en `owner.otp_codigo`. No prueba posesión del teléfono |
| /publicar sin OTP | POST crear | ✔ | 403 `telefono_no_verificado` (`:298-303`) |
| /publicar validaciones | venta sin matrícula; sin fotos; precio -5; barrio 999999 | ✔ | 400 en cada caso (`:268-347`) |
| Fotos: tipo/tamaño | HTML y SVG renombrados .jpg; 11 MB | ✔ | 415 / 413 (sniff magic bytes, `storage.py:50-110`) |
| Fotos: cantidad | 25 fotos | ✘ | 201, 25 filas en `listing_media`. UI dice máx 20 y 5 MB (`publicar.tsx:639`), backend 10 MB y sin tope |
| Publicar arriendo sin declaraciones | Sin JSON declaraciones, descripción "corta" | ⚠ | 201. Front exige 50 chars descripción (`publicar.tsx:1715`), backend no |
| Duplicados | Misma matrícula 2 veces | ✘ | 201 ambos, mismo `matricula_inmobiliaria` (sin unique ni chequeo ORIP) |
| Precio extremo | 1 COP y 1e18 COP | ✘ | 201 ambos (backend solo exige >0; front ≥100.000) |
| Coordenadas | lat/lon 0,0 con barrio_id=1 | ✘ | 201; `ST_MakePoint` no se valida contra el barrio ni contra Medellín |
| listings_propios → listing | Estado resultante | ✔ | `en_revision`, `verificado=false`, `destacado=false` |
| Límite por usuario | 8 publicaciones en <1 min | ✘ | Sin `@limiter` ni tope por owner en `crear_listing` |
| intake/asignador | Intakes creados al publicar | ✔/⚠ | 7 intakes `asignado` al único agente con slot gratis (round-robin sin carga). Email al realtor se intenta (`asignador_service.py:~100`) |
| Timeout 24h | Forcé `updated_at -25h` y llamé `GET /pool` | ✔ | Volvió a `en_pool`, `agent_id` NULL. Es "sweep al leer" + cron horario (`Dockerfile.cron:155`); el dueño no recibe aviso |
| Pool visible | `/pool` como usuario no agente | ⚠ | 200, lista leads (zona, tipo, operación) a cualquier logueado (`asignador.py:50`) |
| Aceptar/tomar | Como no agente | ✔ | 403; flujo "adoptar listing" por código (`intake.py:192-250`) |
| Moderación | Código | ⚠ | Solo admin; aprobar pone `verificado=TRUE` siempre (`moderacion_service.py:~28`) aunque DD no esté verificada; sin email al dueño; rechazo con motivo no se muestra al dueño |
| mis-propiedades | Código + `GET /mis-listings` | ⚠ | Solo lectura. No muestra `estado` (en_revision/rechazado/cerrado), sin editar/pausar/bajar/destacar. Etiqueta "Un agente de tu zona la está revisando" también sale en listings `cerrado` |
| PATCH/DELETE owner | Propio, ajeno | ⚠ | Ajeno → 403 ✔. Pero ver bug S1 |
| Reclamar existente | `POST /listings/{id}/reclamar` con 3 usuarios sobre el mismo inmueble | ✘ | 3 reclamos + 3 intakes asignados al mismo realtor; teléfono "abc" aceptado; sin OTP ni verificación; `listing_reclamo` nunca se resuelve ni se lee |
| Reclamar propio/inexistente | | ✔ | 400 / 404 |
| Planes / destacado owner | Lectura + `/suscripciones/planes` | ✘ | Solo existen `pro` y `agente` (`api/config/planes.py`). `planes_.listing-member` es para agentes, `planes_.deal` para negocios; no hay producto "Listing Destacado" para propietario |
| Contactos/visitas | `POST /visitas` sobre listings del dueño | ⚠ | 201 también sobre `en_revision` y `cerrado`; `agent_id` NULL; el dueño no recibe email ni push; solo ve contadores en mis-propiedades |
| Conectar agente (legacy) | `POST /listings-propios/solicitudes` | ✘ | Flujo muerto: espera `listing_id` int de `listings_propios` (0 filas), tabla `agente_solicitudes` sin migración en el árbol actual |

## 2. Bugs y riesgos por severidad

### S1 — Crítico
1. **El propietario se auto-aprueba y salta la moderación.** `PATCH /listings-propios/{id}` acepta `estado=publicado` sin consultar la máquina de estados (`listings_propios.py:~555-575`, `TRANSICIONES_VALIDAS` en `listing_service.py:8-15` no se usa).
   Repro: publicar → `curl -X PATCH .../listings-propios/<id> -F estado=publicado` → 200, `estado=publicado`, `verificado=false`. `cache.py:259,289` mete en el mapa todo `publicado` aunque no esté verificado. Funciona también sobre `rechazado` y sobre `cerrado` (resucitar un listing "vendida"). Anula todo el valor de moderación, due diligence y intake.
2. **PATCH sin validación**: `precio_cop=-500` aceptado sobre un listing `en_revision` (repro: PATCH precio_cop=-500 → 200, DB `precio=-500`). Los edits de precio/descripción de un publicado no se re-moderan (se puede publicar con precio razonable y luego cambiar a 1 o meter teléfonos/URLs externas en descripción).
3. **Reclamos sin verificación y sin resolver.** Cualquier logueado reclama cualquier inmueble scrapeado; varios usuarios sobre el mismo inmueble generan varios intakes/leads al realtor; teléfono basura aceptado; `notify_admin_reclamo` (`email.py:127`) existe pero **nunca se llama** (solo tests); no hay endpoint ni UI admin que lea `listing_reclamo`; el modal dice "admin verifica" (`ReclamarListingModal.tsx:7`). Un impostor puede quedar como "dueño" ante el realtor.

### S2 — Alto
4. **Promesas rotas al dueño**: success page dice "Recibirás un email cuando esté activa, <24 h" (`publicar.tsx:1493`); `aprobar()`/`rechazar()` no envían email. Sin SLA de moderación (nadie escala los `en_revision` viejos) y el rechazo no muestra `motivo` en `mis-listings`.
5. **Dueño nunca ve lo que se le creó desde el realtor**: `aceptar_intake` inserta el listing sin `owner_id` (`intake_service.py:211-226`) → listings nacidos de reclamo o de `POST /intake` no aparecen en `mis-propiedades` (en DB hay un `borrador` con owner NULL).
6. **Visitas/contactos del dueño se pierden**: listing de owner tiene `agent_id` NULL hasta que el realtor acepta; `crear_visita` no valida `estado` del listing (visitas a `en_revision`/`cerrado` aceptadas) y no notifica al dueño (`visitas.py:~150-210`). Solo el contador sube.
7. **Cierre no propaga**: `DELETE` marca `cerrado` pero (a) el intake queda `asignado` al realtor (repro: intake `asignado` + listing `cerrado`), (b) no hay `remove_from_cache` (solo existe `insert_listing_into_cache`, `cache.py:729`) → sigue en el mapa hasta el refresh horario; lo mismo con pausar y con edits de precio.
8. **Duplicados/fraude**: sin unique en `matricula_inmobiliaria`/`cedula_catastral`, sin chequeo contra scrapeados ni contra otros owners; sin tope por usuario ni rate limit en crear; precios 1 / 1e18; coordenadas fuera de Medellín o fuera del barrio; 25+ fotos. OTP por email con teléfono no validado: el teléfono publicado (`telefono` del paso 4) ni siquiera es el verificado.
9. **UI de éxito apunta a flujo muerto**: `SuccessPropietario` y `vender.tsx:1197` enlazan `/conectar-agente` ("Tu propiedad se activa de inmediato" — falso, está en revisión); POST `/solicitudes` con UUID → 422; el `except Exception` genérico devolvería 409 "ya enviaste" ante cualquier fallo (`listings_propios.py:~735`).

### S3 — Medio
10. "Listing Destacado $1.000 USD" (MISION_VISION.md:20) no tiene producto, precio en `PLANES`, endpoint ni flag de pago; `destacado` solo lo pone `es_agente` o el legacy. "Publicar con destacado" es un link a /publicar.
11. Aprobación admin marca `verificado=TRUE` sin DD completa; el sello "Verificada" pierde significado.
12. `/pool` visible para cualquier usuario autenticado.
13. Timeout 24h: vuelve al pool sin re-notificar ni avisar al dueño; sweep depende de cron + lecturas.
14. Subida de fotos antes de la transacción: si falla el insert o una foto posterior es inválida, quedan objetos huérfanos en el bucket.
15. Errores engañosos: enum inválido (`tipo_inmueble`) o UUID inválido en PATCH → 422 "valor numérico fuera de rango" (handler genérico `main.py:150`).
16. `modo_manual` en `/suscripciones/iniciar` devuelve `ADMIN_EMAIL` personal a cualquier logueado.
17. Sin borrador persistente: formulario de 5 pasos solo en estado React (sin localStorage); un refresh pierde todo. `acepta_comision` se exige en venta pero el backend no lo persiste.

## 3. LO QUE NO ESTAMOS CONSIDERANDO

| # | Idea | Esfuerzo |
|---|---|---|
| 1 | **Verificación real de dueño**: OTP por SMS/WhatsApp al teléfono publicado + cruce matrícula/cédula contra catastro/ORIP (y bloquear 2 owners con la misma matrícula) | M |
| 2 | **Máquina de estados única en servidor** para PATCH/DELETE/moderación (usar `transition()`), + `remove_from_cache` al cerrar/pausar/rechazar | S |
| 3 | **Avisos de estado al dueño** (email/WhatsApp): recibido, asignado a agente X, aprobado, rechazado con motivo, visita nueva, 14 días sin movimiento | M |
| 4 | **Panel real en mis-propiedades**: estado y motivo de rechazo, editar, pausar, "vendida/arrendada", renovar, ver quién (agente) lo gestiona, bandeja de contactos y visitas | M |
| 5 | **Plantillas y guía de precio**: sugerir rango con el modelo $/m² del barrio al escribir el precio, alertar si se desvía >30 %, plantillas de título y descripción | S |
| 6 | **Producto "Listing Destacado" para propietario**: SKU en `PLANES`, checkout, flag con vencimiento, reporte de precio+analítica prometido en /vender | M |
| 7 | **Tour/fotos asistidas**: pedido de fotógrafo/tour 360 como upsell, orden/recorte de fotos, detección de fotos duplicadas o robadas de otros avisos (hash perceptual) | M |
| 8 | **Contrato y cierre**: plantilla de promesa/arriendo, checklist de documentos (certificado de tradición, paz y salvo), firma electrónica y estado "en negociación" | L |
| 9 | **Resolución de reclamos**: cola admin con evidencia (matrícula, foto de factura predial), competencia entre reclamantes, marca "Reclamado" en el scrapeado y fusión con el listing nuevo (evitar duplicado en mapa) | M |
| 10 | **Calidad antifraude automática**: tope de listings por usuario, rate limit, rangos de precio/área por tipo y barrio, geocheck punto-en-barrio, descripción sin teléfonos/URLs | S |
| 11 | **Recordatorio y relevo del realtor**: aviso a las 12 h, reasignación a las 24 h con notificación al dueño, métrica de tiempo-a-primer-contacto por agente | S |
| 12 | **Guardar borrador y retomar** (localStorage + `POST` borrador), WhatsApp del dueño como canal de seguimiento ("responde SÍ para renovar") | S |

# Auditoría 04 — Recorrido del negocio local (2026-12-04)

Persona: dueño de restaurante/café/gym. Probado contra API local :8012 y web :8082, DB local. Datos `AUDIT-*` borrados al final (tiendas, leads, deals, user_events, user_sessions). Código fuente sin tocar.
Nota: el prefijo real es `/api/v1/business/*` (no `/negocios/*`). Hallazgos de AUDITORIA_2026-11-21 no se repiten salvo confirmación.

## 1. Journey

| # | Paso | Qué probé | Estado | Evidencia |
|---|---|---|---|---|
| 1 | Landing `/local-business` y `/negocios` | GET web | ✘ | Ambos dan 404 (no existe `src/routes/negocios/index.tsx` ni `local-business/index`; solo `$barrio_slug`, `crear`, `unirse`). `/stores` solo redirige con JS a `/local-business/el-poblado` (`src/routes/stores.tsx:9`). No hay landing para un dueño que llega por Google. |
| 2 | `/negocios/unirse` (lead) → `POST /business/aplicar` | lead normal, dup, XSS, barrio/plan inválidos, spam | ⚠ | Lead OK (200). Ver bugs B1-B4. `business.py:75-111` |
| 3 | Lead → tienda (puente) | grep `leads_negocio` | ✘ | Solo `business.py` y `ghl_client.py:1139` tocan la tabla. Sin admin, sin conversión. Confirmado: sigue siendo callejón sin salida. |
| 4 | `POST /business/mi-negocio` logueado | ok, duplicado, categoría/barrio inexistente, XSS, `javascript:`, mass-assignment | ⚠ | 201 pendiente; dup aceptado (ids 1 y 2 idénticos); categoría `zzz` y barrio 99999999 → **500**; `<script>` y `javascript:` → 422 OK; campos extra `activo/destacado/plan` ignorados OK (quedó `activo=f, plan=free`). `business.py:406-442` |
| 5 | Aprobación admin | `GET /admin/tiendas/pendientes`, `POST .../aprobar` | ⚠ | Con usuarios dev (rol admin) → 403: `require_admin` exige `email == ADMIN_EMAIL` (`admin.py:28-42`), no solo rol. No se pudo probar por HTTP; aprobé por SQL (mismo UPDATE que `admin.py:1439`). Sí confirmé 403 para usuarios normales. Código: aprobar es idempotente (`AND activo=false`). |
| 6 | Aparece en directorio del barrio | `GET /comunidad/1/tiendas` tras aprobar | ⚠ | Aparece (2 filas duplicadas). `lat/lon = NULL` → sin pin en el mapa (`$barrio_slug.tsx:428` filtra `t.lat && t.lon`). Nadie geocodifica (ni en submit ni en aprobar; admin no puede editar lat/lon, `DestacadoPatch` solo destacado). Tienda sin `barrio_id` (barrio opcional) no sale en ningún barrio. |
| 7 | `/business/directorio` (home) | tras aprobar | ✘ | Exige `rating_google >= 4.8` (`business.py:325`): un negocio subido por su dueño (rating NULL) **nunca** entra. Solo sirve a negocios con rating Google. |
| 8 | Deals `/business/deals` | insert SQL + GET | ✔ | Sale con `lat/lon null`. Pero `planes_.deal` solo manda a `mailto:hola@...` (`planes_.deal.tsx:157`); sin endpoint para que el dueño cree deal. |
| 9 | Hotspots `/business/hotspots` | insert SQL | ⚠ | `hotspots.suscripcion_id` es NOT NULL y nada en el código crea filas en `suscripciones_negocio` (0 filas; solo `business.py` menciona la tabla/planes). Hotspot/deal pagado no puede existir sin SQL manual. |
| 10 | Analítica | `POST /track`, `/track/impressions` | ⚠ | Se registran (`user_events`) pero **ningún endpoint ni pantalla** entrega esos números al negocio (solo `admin.py` agregados globales ~l.431). Poisoning: ver B3. |
| 11 | Plan de pago / destacado | `/business/planes`, `/suscripciones/*` | ✘ | `/suscripciones/planes` es de usuarios (MLS Pro), no de negocios. `/business/planes` es solo lista. Nada cobra ni activa `tiendas.plan/destacado`; destacado solo por `PATCH /admin/tiendas/{id}` manual. |
| 12 | Renovación / vencimiento | grep | ✘ | `tiendas` sin `fecha_fin`; `deals.fecha_fin` solo filtra; sin cron de aviso/cobro/expiración de destacados. |
| 13 | Editar/borrar mi negocio | grep `subido_por` | ✘ | No existe endpoint de edición ni "mis negocios". `subido_por` solo se usa en admin. (Por eso "editar el de otro" no es explotable: tampoco puedes editar el tuyo.) |

## 2. Bugs y riesgos

**ALTA**
- **B1. Dedup de leads se traga negocios distintos.** Mismo email en 24 h devuelve el lead anterior con 200 aunque cambien nombre/plan/barrio (`business.py:79-84`). Un dueño con 2 locales, o que corrige su plan, pierde la segunda solicitud sin aviso. Repro: POST `/business/aplicar` con `audit-lead1@x` y nombre A; repetir con nombre B y plan `hotspot` → `lead_id` igual, no se guarda B.
- **B2. Negocio aprobado queda invisible en mapa y en home.** Sin geocodificar (lat/lon NULL) + `directorio` exige rating ≥4.8 + barrio opcional. El dueño ve "aparecerá en 24 h" (`crear.tsx` éxito) pero nunca verá pin ni aparición en home.
- **B3. Métricas B2B envenenables sin autenticación.** (a) `/track/impressions` acepta 100 items idénticos por request, sin dedupe: 100 impresiones falsas de `negocio:1` en 1 request (60 req/min → 6.000/min/IP). (b) `entity_id`/`barrio_id` sin validar (entidad 99999 y barrio 99999999 aceptados; `entity_id="1<script>"` guardado). (c) El throttle de `/track` usa IP y acepta `X-Forwarded-For` falsos: 10 `negocio_wa_click` a la misma entidad en <5 s con XFF distintos → 10 filas (`tracking.py:54`, `limiter.client_ip`, depende de `TRUSTED_PROXY_COUNT`). Esto es la "prueba de valor" que se piensa vender → un competidor infla/desinfla o un negocio se auto-infla. (Ya conocido que `/track` envenena; aquí se cuantifica y se agrega impressions.)
- **B4. Modelo de precios incoherente.** Página `/negocios/unirse` dice Featured "$199 USD lanzamiento" y "+$200/mes" (l.53, 284, 287, 523); DB `planes_negocio` = featured USD 99 / COP 410.000, hotspot 29 USD/120.000 COP. `/business/planes` publica 99.

**MEDIA**
- **B5. Errores 500 por validación faltante** (se ve "Error interno" y logs con stack): `/aplicar` con `barrio_id` inexistente o `plan_tipo` fuera de free/hotspot/featured; `/mi-negocio` con categoría fuera de las 29 del CHECK o barrio inexistente. Debe ser 422. La UI usa selects, pero cualquier cliente directo (o el mismo formulario con barrio cambiado) cae al 500.
- **B6. XSS almacenado en `/aplicar`.** `nombre_negocio`, `mensaje`, `telefono`, `categoria` no pasan por `require_plain_text`: `AUDIT-<script>alert(1)</script>` guardado (lead id 4). Hoy solo se muestra en email al admin/GHL/nota (`notify_admin_negocio`): riesgo de HTML injection en el correo interno y en el panel GHL. `mi-negocio` sí lo bloquea (422).
- **B7. Duplicados sin control en `mi-negocio`** y sin límite por usuario: 2 filas idénticas aprobadas salen ambas en el directorio; el rate limit es 5/min/IP, no por usuario → un usuario puede dejar cientos de pendientes. Sin unique por (nombre, barrio) ni `google_place_id`.
- **B8. SSRF/contenido no verificado en `foto_url`/`website`:** aceptó `http://169.254.169.254/x.jpg` y `http://localhost:8011` (`require_safe_url` solo exige http(s)). No hay fetch del servidor hoy (solo `<img>` en navegador), así que es riesgo bajo, pero: hotlink de imágenes de terceros, tracking pixel de terceros y mixed content con `http://`. No hay subida de imágenes real; `crear.tsx` pide pegar una URL (un dueño de local no tiene URL de su foto).
- **B9. Admin solo por `ADMIN_EMAIL`:** `usuarios.rol='admin'` no basta (a menos que `ADMIN_REQUIRE_DB_ROLE`). Para operar la cola de aprobación hay una sola persona; no hay moderador. (Decisión de diseño, riesgo operativo.)
- **B10. `mensaje` del lead prefijado "Contacto: {nombre}. " puede pasar 1000 chars** → 422 con mensaje genérico "Error al enviar" (`unirse.tsx:108`, `AplicarIn.mensaje max 1000`).

**BAJA**
- B11. `pendientes` no muestra lat/lon ni duplicados potenciales; aprobar no permite editar nada ni rechazar con motivo (no existe `rechazar`; el negocio rechazado queda pendiente para siempre o hay que borrarlo en SQL).
- B12. `/stores` redirige con JS (`window.location.replace`), sin 301: sin valor SEO y flash en blanco.
- B13. `foto_url` googleapis se oculta (`_sanitize_foto`) sin reemplazo: negocios sembrados sin foto.

Confirmado que sigue igual (de 2026-11-21): lead sin puente a tienda; sin cobro→destacado; sin alta de deals por el dueño; sin dashboard de prueba de valor; `/track` anónimo envenenable.

## 3. LO QUE NO ESTAMOS CONSIDERANDO

| # | Idea | Por qué importa | Esfuerzo |
|---|---|---|---|
| 1 | **Landing real `/negocios`** (hoy 404): qué ganas, precios, ejemplo de reporte, prueba social, CTA único | El dueño que llega de Google/WhatsApp cae en 404 | S |
| 2 | **"Reclama tu negocio"**: tiendas ya sembradas (Google Places) con botón reclamar + verificación por código a WhatsApp/teléfono; hoy `verificado` nunca lo gana nadie | Cientos de negocios existentes sin dueño; evita duplicados vs. crear de cero | M |
| 3 | **Dashboard del negocio** `/negocios/mi-negocio`: impresiones, clics WA/Maps/Web, tasa, vs. promedio de su categoría/barrio (los eventos ya existen) | Es el producto que vende el plan (Funnel B2B). Requiere antes deduplicar/validar impresiones (B3) | M |
| 4 | **Edición del negocio por su dueño** (+ "mis negocios", pausar, borrar) con re-moderación solo si cambia nombre/foto | Hoy no puede ni corregir un teléfono | M |
| 5 | **Horarios y "abierto ahora"** (columna `horario jsonb` ya existe, el formulario no la pide) + horario especial festivos/feria | Es lo primero que busca el usuario; filtro "abierto ahora" | S |
| 6 | **Click-to-WhatsApp con mensaje prellenado y UTM** ("Hola, te vi en Medellín Social") + contador mensual al dueño | Medible, barato, el canal real de contacto en Colombia | S |
| 7 | **Cupones/deals auto-servicio**: dueño crea oferta (vigencia, cupo, código), QR/código canjeable que cuenta redenciones | Prueba de ROI real (venta, no vista); cierra "alta de deals" | L |
| 8 | **Cobro y activación automática** (Stripe/Nequi/PSE o link de pago GHL) → `suscripciones_negocio` → `plan/destacado` con `fecha_fin`, aviso a 7 días y expiración por cron | Hoy cero ingresos de negocios; también habilita renovación | L |
| 9 | **Reseñas/recomendaciones de vecinos** (verificadas por cuenta, 1 por usuario, respuesta del dueño) con moderación | Diferencia vs. Google; da contenido y motivo de volver | L |
| 10 | **Geocodificar al aprobar** (Google/Mapbox geocode desde dirección, pin editable por admin) + detección de duplicados (nombre normalizado + 100 m) en la cola | Arregla B2 y B7 | S |
| 11 | **Email/WhatsApp de estado**: aprobado, rechazado con motivo, "tu primera semana: N vistas", y reporte mensual a negocios (ya existe `reporte_mensual_service` para realtors) | Reutiliza infra; baja churn | S |
| 12 | **Subida de foto real** (a CDN/R2 con límite y reescalado) + hasta 5 fotos y logo | Los dueños no tienen URL de foto; mejora conversión del listado | M |

Prioridad sugerida: B3 y B5 (S), luego 1+10+4, después 3 (dashboard) → 8 (cobro).

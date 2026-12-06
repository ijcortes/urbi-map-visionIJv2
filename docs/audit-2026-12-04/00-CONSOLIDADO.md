# Auditoría Medellín Social — Consolidado (2026-12-04)

Fuentes: reportes `01-comprador`, `02-propietario`, `03-realtor`, `04-negocio-local`, `05-comunidad-crecimiento`, `06-admin-plataforma` (misma carpeta). Entorno: DEV local aislado (API :8012, web :8082, DB docker :5433). No se tocó :8011, prod ni `.env`; no se editó código de la app; nada committeado.

Leyenda de verificación: **V-vivo** = reproducido a mano en esta sesión contra la API local · **V-código** = confirmado leyendo el código citado · **R** = solo reportado por el subagente (con repro en su informe).

---

## 1. P0 — arreglar antes de cobrar / abrir tráfico

| # | Hallazgo | Dónde | Repro corto | Verif. |
|---|---|---|---|---|
| P0-1 | **El propietario salta la moderación**: `PATCH /listings-propios/{id}` con `estado=publicado` publica sin pasar por la máquina de estados; funciona también desde `en_revision`, `rechazado` y `cerrado` (resucita un "vendida"). `TRANSICIONES_VALIDAS` (`listing_service.py:8-15`) no se usa. | `api/routers/listings_propios.py:583-585` | Login propietario → listing `en_revision` → `PATCH … -F estado=publicado` → 200, DB `publicado, verificado=f`. Con `cerrado` → también 200. | **V-vivo** |
| P0-2 | **PATCH sin validación**: `precio_cop=-500` guardado (DB `precio=-500`); ediciones de precio/descripción de un publicado no se re-moderan. | `listings_propios.py:579-582` | `PATCH … -F precio_cop=-500` → 200. | **V-vivo** |
| P0-3 | **"Visita solicitada" falsa**: en listings propios `listingUrl` es null, el `if (listingUrl)` salta el POST y igual ejecuta `setEnviado`. Son los listings de agentes verificados (los que más pagan). Backend ya acepta `listing.id` (`visitas.py:162`). | `src/components/ListingDrawer.tsx:1097` (guard) y `:1121` (`setEnviado`) | `/map?listing=<id propio>` → Agendar visita → confirmar: UI dice OK, 0 filas en `visita`. | **V-código** (+R: 0 filas en DB) |
| P0-4 | **Pago aprobado → 500 `UniqueViolation`**: `slots_activos` filtra por `agent.estado='activo'` (suspendido "libera" la posición en el cálculo) pero el índice `uq_realtor_preferido_pos` sigue contando su slot `activo`. `asignar_slot` elige esa posición y revienta; el cliente ya pagó. Rompe también renovaciones. | `api/services/realtor_preferido_service.py:67-72, 111-112`; índice `alembic/versions/0129_realtor_preferido.py:44` | A..D llenan un barrio; suspender uno; vencer otro y renovar → `duplicate key (barrio,2,3)`. | **V-código** (+R repro en sim) |
| P0-5 | **Zona exclusiva pagada (USD 200-1000/mes) pierde leads frente al slot gratis de la casa**: `asignar_intake` rutea primero por slots (incluye `tipo='gratis'`, y `seed_gratis` llena todos los barrios); el paso de patrocinadores nunca se alcanza. Sponsorship de comuna (tier más caro) nunca recibe intakes. Visitas hacen lo contrario (sponsor primero). | `api/services/asignador_service.py:161-176` (paso "1b" `siguiente_realtor` antes de patrocinadores) | Barrio con sponsorship + slot gratis → intake `via: realtor_preferido`. | **V-código** (+R) |
| P0-6 | **Dinero sin rastro**: (a) cobro sin cupo solo `logger.error` + 409 (`ghl_webhook.py:352-354`, sin tabla de huérfanos); (b) `procesar_pago_zona` sin `pago_ref`: cada reenvío extiende 30 d; (c) `realtor_preferido_precio` mezcla USD y COP y el API no devuelve `moneda`; (d) `admin_asignar`/`admin_liberar` sin `_audit`; (e) `asignar_zona_admin` acepta `meses`/`precio_mensual` ≤0. | `ghl_webhook.py:352`; `zona_sponsor_service.py`; `realtor_preferido.py:131,145` (0 llamadas a `_audit`); `admin_agentes.py:143-144` | Ver informes 03 §B3-B4, 06 B-02..B-04. | (d)(e) **V-código**; (a)(b)(c) R |
| P0-7 | **Newsletter inoperante + sin consentimiento**: `POST /usuario/suscribirse` con `habeas_data:true` → 200 pero DB `newsletter_activo=f, habeas_data_aceptado=f`; sin confirmación, sin envío, sin baja. Ley 1581. | `api/routers/usuario.py:211-260` | POST con `nombre,email,habeas_data:true` → `success:true`; `select newsletter_activo,habeas_data_aceptado` → `f|f`. | **V-vivo** |
| P0-8 | **Prod no reconstruible**: `refresh_listings_cache` falla sin `raw.pot_usos_medellin`/`raw.estratos_manzana` (geojson fuera de git, loader sin cron/alembic). Más 11 loaders sin cron y 3 tablas sin origen. Viola la regla DEV→PROD de CLAUDE.md. | `api/services/cache.py:444`; `scripts/load_estratos_pot.py` | `select 1 from raw.pot_usos_medellin` en DB limpia → no existe. Lo vivimos al armar el DEV (hubo que sembrar stubs). | **V** (vivido al montar DEV) + R |
| P0-9 | **Datos personales sin habeas data**: forms `/embajador`, `/afiliado`, `/pasantias`, `/blog` sin casilla ni link a política; magic link crea cuenta sin consentimiento (`auth.py` `verify_magic_link`); política con "POR COMPLETAR" publicada. | `src/routes/embajador.tsx`, `afiliado`, `pasantias`, `blog`; `api/routers/auth.py` | `grep -i "habeas\|Consent"` en esos .tsx = 0. | R |
| P0-10 | **Cifras inventadas como prueba social**: "$1.4M/mes", "7.2% EA" en home; "100K+ propiedades, 606 barrios, 12K+ negocios" en login (BD: 271 barrios). Riesgo de confianza/legal (publicidad engañosa). | `src/routes/index.tsx:553,561`; `login.tsx:287` | Abrir `/` y `/login`. | R |

---

## 2. P1 — alto (semana siguiente)

| # | Hallazgo | Dónde | Verif. |
|---|---|---|---|
| P1-1 | `GET /listings/agentes/{id}` → **500** para todos (`agent.verificado` no existe, sin migración). Perfil público de realtor caído. | `api/routers/listings.py` (`_AGENTE_PERFIL_*` SQL, referencia `agent.verificado`) | **V-vivo** |
| P1-2 | Directorio público `/listings/agentes` **expone `email`** del agente (el perfil dice que nunca). Además `zona_codigo::int` sobre filas basura puede tumbar el directorio (zonas sin validar en `zonas/checkout` y `admin /zonas`). | `AgenteDirectorio` | **V-vivo** (campo `email` presente) |
| P1-3 | **500 por validación faltante** (debe ser 422): `embajadores/aplicar` y `comunidad/posts` con `barrio_id` inexistente; `business/aplicar` con `plan_tipo`/`barrio_id` inválido; `mi-negocio` con categoría/barrio inexistente. Los 500 salen sin CORS (se ven como error CORS en consola). | routers embajadores, comunidad, business | **V-vivo** (embajador y plan_tipo) |
| P1-4 | **Métricas B2B envenenables sin auth**: `/track/impressions` acepta 100 items idénticos por request (6.000/min/IP), `entity_id` sin validar, throttle por IP falsificable con `X-Forwarded-For`. Bloquea cualquier dashboard de ROI para negocios. | `api/routers/tracking.py:138+` | **V-vivo** (n=100 → 200) |
| P1-5 | Dedup de leads por email 24 h **descarta el 2º negocio sin avisar** (`business.py:79-84`); `<script>` guardado en `/aplicar` (HTML injection en email a admin/GHL). | `api/routers/business.py` | R |
| P1-6 | **Negocio aprobado invisible**: sin lat/lon (sin pin) y `/business/directorio` exige rating ≥4.8 → negocios nuevos nunca entran. `/negocios` y `/local-business` dan 404; precios Featured $199 (página) vs $99 (DB). Sin cobro→destacado (`suscripciones_negocio` 0 filas; `hotspots.suscripcion_id NOT NULL`). | `business.py`, `src/routes/negocios/` | R |
| P1-7 | Propietario: avisos prometidos ("recibirás un email <24 h") nunca se envían; `aceptar_intake` crea listing **sin `owner_id`** (no sale en mis-propiedades); `DELETE` no quita del mapa (no hay `remove_from_cache`) ni cierra el intake; reclamos sin resolver (`notify_admin_reclamo` jamás se llama; 3 reclamos = 3 intakes). | `intake_service.py:211-226`; `cache.py:729`; `email.py:127` | R |
| P1-8 | Realtor: permisos entre agencias en visitas (sponsor de otra agencia cancela visita ajena); `agent_id` del cliente se honra con cualquier slot vigente (steering de leads); `/realtor-preferido/siguiente` público avanza el puntero; suspender un agente no cancela/pausa slots ni sponsorships. | `PATCH /realtor/visitas/{id}`; `realtor_preferido.py` | R |
| P1-9 | Comprador: botones Comparar/Simular llevan a `/planes?audiencia=agente` (callejón, contradice "todo gratis"); hora de visita en TZ del navegador, acepta pasadas y visitas sin contacto; alertas prometen "baja de precio" y solo avisan nuevos. | `ListingDrawer.tsx:~1084`; `visitas.py:166-177` | R |
| P1-10 | Embajador/afiliado **sin back-end**: aplicar no genera código, aprobación, atribución ni comisión (`referidos` 0 filas; `_upsert_referidor_from_ghl` = `NotImplementedError`, `ghl_webhook.py:299`). La UI promete "código en 24 h" y comisiones concretas. | `ghl_webhook.py:299` | R |
| P1-11 | Admin: audit log sin inmutabilidad y `_audit` con `except: pass` después del commit; `quitar_zona` es DELETE duro sin snapshot; admin Google/magic no puede aprobar agentes (exige password); un único admin; webhook GHL con secreto estático (sin HMAC/nonce); **sin backups** versionados; `get_nivel_zona` 500 si dbt no corrió. | `admin.py:75`; `admin_agentes.py:170`; `zona_sponsor_service.py:36` | R (audit-log GET sí responde 200: **V-vivo** acceso admin) |

## 3. P2 — medio/bajo (backlog)

- i18n: Spanglish por diccionario regex, emails/WhatsApp solo en español, sin columna `idioma`; `<title>` con "Tu Historia"; "LOADING EL MAP".
- Favoritos de propios en blanco y enlace 404 (`favoritos.py:34-64`); invitado pierde intención tras login; registro con email existente sin aviso; teléfono obligatorio (fricción extranjero).
- `/barrios/{id}/listings`: `total` ≠ longitud y excluye propios.
- Propietario: sin borrador persistente (5 pasos solo en React); `modo_manual` expone `ADMIN_EMAIL`; fotos huérfanas en bucket; enum/UUID inválido → 422 engañoso (`main.py:150`); `/pool` visible a cualquier autenticado; sello "Verificada" se marca sin DD completa.
- Negocio: SSRF-lite en `foto_url/website` (acepta 169.254.169.254/localhost; solo `<img>`); `/stores` redirige por JS (sin 301); duplicados sin control en `mi-negocio`; sin "rechazar" con motivo (negocio/evento).
- SEO: sitemap sin barrios/eventos/posts; `/eventos/*` sin canonical/OG; sin JSON-LD ni hreflang; comisiones inconsistentes entre landings (50+15+5 vs 50+10).
- Plataforma: CI no cubre alembic-desde-cero/dbt parse/crontab; cron sin alerta de "no corrió"; flock solo por job; `raw._bk_apartaestudio_0105` olvidado; funcionalidades admin sin UI (posts/eventos/tiendas pendientes, funnel, link-health).
- Tests: `require_db` 7/10 fallan (helper sin `habeas_data=true`); línea base vitest 219/219, pytest 287 pass / 87 `require_db` deseleccionados.
- Entorno local (no son bugs de la app): faltan `raw.obras_publicas_planeadas`, `analytics.barrios_trafico_perfil`, `raw.indices_precio_vivienda` y `analytics.barrios_score_*` vacías → 500 en `/barrios`, `/entorno`, `/calculadora/simular`.

---

## 4. Top 15 ideas faltantes (retorno / esfuerzo), por persona

S ≈ ≤2 días · M ≈ 1-2 semanas · L ≈ >2 semanas

**Comprador / arrendatario**
1. **Filtros de arriendo reales + modo nómada** (administración, mascotas, depósito, mínimo de meses, internet Mbps, amoblado; datos Airbnb ya en analytics). — **M** (L si hay que extraer de portales)
2. **Búsquedas guardadas y alertas por filtros**, con baja de precio real y resumen semanal en su idioma (guardar `idioma`/`país`). — **M**
3. **Guía/calculadora "arrendar o comprar siendo extranjero"** (requisitos, costos de cierre, COP/USD con TRM) + confirmación y .ics con zona horaria explícita. — **S** contenido, **M** con calculadora

**Propietario**
4. **Máquina de estados única en servidor** + `remove_from_cache` al cerrar/pausar/rechazar (cierra P0-1/P0-2/P1-7). — **S**
5. **Avisos de estado al dueño** (recibido, asignado, aprobado, rechazado con motivo, visita nueva, 14 días sin movimiento) + panel real en mis-propiedades. — **M**
6. **Verificación real de dueño** (OTP al teléfono publicado + cruce matrícula/catastro; cola admin de reclamos con evidencia). — **M**

**Realtor / agencia**
7. **Panel de ROI del slot** (impresiones, clics, visitas, costo por lead) — es lo que evita el churn; hoy `siguiente` ni registra impresión. — **M**
8. **Unificar sponsorship y slots en una sola regla de ruteo con precedencia explícita** (raíz de P0-5) + prorrata/créditos al suspender o cobrar sin cupo. — **L**
9. **WhatsApp como canal de leads** (aviso instantáneo, aceptar/llamar, SLA con reasignación al siguiente Preferido). — **M**
10. **Verificación de licencia/identidad + facturación DIAN (NIT, razón social)** — bloqueante legal para cobrar a agencias. — **M**

**Negocio local**
11. **Landing `/negocios` + "Reclama tu negocio"** (tiendas sembradas de Google Places, verificación por WhatsApp) + geocodificar al aprobar. — **S** (landing, geocode) / **M** (reclamo)
12. **Dashboard del negocio** (impresiones, clics WA/Maps/Web vs. promedio de categoría) — requiere antes P1-4 — y **cobro automático → destacado con vencimiento**. — **M** (dashboard) → **L** (cobro)

**Comunidad / crecimiento**
13. **Doble opt-in real del newsletter + digest semanal por barrio** (cron viernes; sella consentimiento, baja en cada envío). — **S-M** (opt-in) + **M** (digest)
14. **SEO programático por barrio** (sitemap ~300 URLs, JSON-LD, hreflang es/en, páginas "barrio × intención" con datos dbt) + **loop mínimo de referidos** (código → cookie 30 d → fila en `referidos` al primer pago). — **M** cada uno

**Admin / plataforma**
15. **Bandeja única "requiere acción" + pestaña Negocio (MRR, vencimientos, zonas libres/ocupadas)** — los datos y endpoints ya existen —, junto a **`webhook_inbox`/dead-letter**, **backups + restore drill** y **test "DB desde cero" en CI** (habría atrapado P0-8). — **M**

Orden sugerido de ataque: P0-1/2 y idea 4 (S, una sola PR) → P0-3 (S) → P0-4/5/6 + idea 8 → P0-7/9 + idea 13 → P0-8 + CI "DB desde cero" → P1.

---

## 5. Re-pruebas hechas en esta sesión

- **Admin (`admin.dev@example.com`)**: login OK; `GET /admin/audit-log` 200 (con entradas de las auditorías previas), `/admin/funnel` 200, `/admin/tiendas|posts|eventos/pendientes` 200 (`[]`). Los 404 en mis rutas de prueba (`/admin/agentes/pendientes`, `/admin/stats`, `/business/pendientes`) fueron rutas adivinadas, no regresiones. El hallazgo del reporte 04 ("403 al aprobar") se debía a que admin.dev no era `ADMIN_EMAIL`; ya corregido.
- **Datos de prueba**: el listing borrador `ed1c353c…` se restauró (`borrador`, precio 500000000, sin owner) y el owner temporal se borró; se eliminaron `auditnews@`, 100 filas de `user_events` con `session_id='audit'`. Quedan filas `AUDIT-*` mínimas en `aplicacion_referidor`/`business_leads` por los POST de verificación (DEV local, sin impacto).
- **qc/ (playwright)**: ver sección 6.

## 6. Resultado qc/

`QC_BASE_URL=http://localhost:8082 QC_API_URL=http://localhost:8012/api/v1 npx playwright test -c qc/playwright.config.ts` → **26 passed, 1 failed, 3 skipped** (2.2 min, desktop + mobile).

- **Falla**: `[mobile] buscador.qc.ts:9 › mapa carga y muestra listings de una comuna` — en `buscador.qc.ts:13` el click al botón `/^(Lista|List)$/` agota el timeout en viewport móvil (reintento también falla). Desktop pasa. Candidatos: el botón cambió de nombre/rol o queda tapado por el modal Residential/Commercial que el reporte 01 describe al entrar a `/map`. Pendiente de diagnosticar con el trace (`test-results/buscador.qc.ts-…-mobile-retry1/`, ignorado por git); no se tocó código.
- Los journeys realtor/negocio/suscriptor/buscador-API pasan: lo que la suite cubre (cargas de página y GET) **no detecta** ninguno de los P0 de arriba (todos son escrituras o flujos con estado) → ver idea 15 / test de integración de flujos.

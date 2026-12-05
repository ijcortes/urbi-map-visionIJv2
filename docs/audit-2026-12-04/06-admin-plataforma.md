# 06 — Admin/operador + plataforma de datos (auditoría 2026-12-04)

Alcance: panel `src/routes/panel-x9k2/index.tsx` + `api/routers/{admin,admin_agentes,moderacion,link_review,ghl_webhook,ghl_leads,realtor_preferido}.py`, `Dockerfile.cron`, `Dockerfile.api`, `railway.toml`, `.github/workflows`, DB local (`social-postgres`, alembic 0136).

Método y límites: lectura de código + SQL de solo lectura contra la DB local + curl a `localhost:8012` con User-Agent de navegador (el anti-scrape da 403 a curl pelado). **No tuve token de admin** (ADMIN_EMAIL vive en `.env`, prohibido leerlo), así que los endpoints admin están probados solo hasta el 401 y el resto es por trazado de código. No escribí nada en la DB (no hubo filas `AUDIT-`; no hay nada que borrar). GHL/Stripe/SMTP están vaciados, por lo que ningún webhook se probó con payload real.

Ya conocido en `AUDITORIA_2026-11-21.md` y **verificado como corregido** (no se repite): Stripe webhook libera `event_id` si falla la activación (`suscripciones.py:309-317`); GHL `realtor_slot` exige `pago_ref` real y rechaza `"simulado"` (`ghl_webhook.py:332`); URLs del webhook GHL pasan por `_safe_url`; advisory lock por zona en `asignar_zona`; lock del refresh de cache (`cache.py:515`); CI existe (`ci.yml`); `/health` sin DB; cron corre como user `app`; `run_job.py` hace flock por job y deja rastro en `raw.cron_runs`; reintento GHL (`ghl_retry` cada 15 min + `/admin/ghl/fallos`).

---

## 1. Journey del admin (un día)

Leyenda: ✔ funciona y se puede hacer desde el panel · ⚠ existe en API pero con hueco · ✘ no existe o el panel no lo expone.

| # | Paso | Probado | Estado | Evidencia |
|---|---|---|---|---|
| 1 | Entrar al panel `/panel-x9k2` | Parcial: sin token → 401 en `/admin/dashboard`, `/audit-log`, `/agentes`, `/ghl/fallos`, `/listings/en-revision` (curl). Gate real no probado | ✔ | `require_admin` (`admin.py:30`): email == ADMIN_EMAIL + `email_verificado`. Allowlist de IP y `ADMIN_REQUIRE_DB_ROLE` están apagadas por defecto |
| 2 | Ver el estado del negocio (Overview) | Código | ⚠ | `OverviewTab` muestra realtors activos, suscripciones, listings publicados y `sponsorships_activos` (conteo). **Sin MRR, sin ocupación, sin vencimientos** (ver §4). `admin.py:325` solo hace `COUNT(*)` |
| 3 | Aprobar agente | Código | ✔ | `POST /admin/agentes/{id}/aprobar`: re-auth por contraseña, audit, email al agente, sync a GHL. UI `aprobarConReauth` (`index.tsx:538`). Local: 1 agente `pendiente`, 8 `activo` |
| 3b | Aprobar siendo admin con login Google/magic link | Código | ⚠ | `_verify_admin_password` devuelve 403 "no tienes contraseña, usa Olvidé mi contraseña" (`admin.py:88`). El admin queda bloqueado para aprobar/suspender hasta crear una contraseña |
| 4 | Rechazar / suspender agente | Código | ✔ | `rechazar` sin re-auth, `suspender` con re-auth; ambos con audit y mail |
| 5 | Moderar listing de propietario | Código | ✔ | `moderacion.py`: lista `en_revision`, aprobar/rechazar con motivo, audit. UI `ListingsTab` con motivo obligatorio. Local: 0 en revisión |
| 6 | Moderar posts de comunidad | Código | ✘ | Endpoints `/admin/posts/pendientes|aprobar|rechazar` existen, pero `grep` en `src/` no encuentra ninguna llamada. Sin cola en el panel; hay que usar curl |
| 7 | Moderar eventos pendientes | Código | ✘ | Igual: `/admin/eventos/pendientes` y `/aprobar` sin UI (la pestaña Eventos solo edita "destacado") |
| 8 | Moderar tiendas pendientes | Código | ⚠ | `/admin/tiendas/pendientes` + `/aprobar` sin UI; `NegociosTab` edita destacado pero no aprueba. **No existe `rechazar` para eventos ni tiendas** (solo posts tienen `/rechazar`) |
| 9 | Asignar zona a mano (comuna/barrio) | Código | ⚠ | `ZonasManager` + `POST /agentes/{id}/zonas`. Con audit y lock. Faltan validaciones (B-04, B-05) y `quitar_zona` es un DELETE duro (B-06) |
| 10 | Asignar slot "Realtor Preferido" a mano | Código | ⚠ | `POST /realtor-preferido/admin/asignar` y `DELETE /admin/slot/{id}`. **Sin `_audit`** (B-03). Cobro real = el admin asigna a mano; no hay vista de slots vencidos/por renovar |
| 11 | Ver audit log | Código + SQL | ⚠ | `SeguridadTab` + `GET /admin/audit-log` (máx. 500). Local: 1 fila. Se llama "inmutable" pero no hay trigger ni REVOKE (B-07); sin filtros, sin export, sin before/after |
| 12 | Leads sin dueño (intake sin agente) | Código | ✘ | Existen `POST /asignador/intake/{id}/asignar` y `GET /pool`, y el cron `sweep_asignados` reasigna cada hora. El panel no tiene vista "leads sin agente / pool / SLA vencido"; `LeadsTab` lee `/admin/leads` (otra tabla: leads de formularios) |
| 13 | Fallos de push a GHL y reintento | Código + SQL | ✘ en UI / ✔ en API | `GET /admin/ghl/fallos` y `POST /ghl/fallos/reintentar` (máx. 50 ids, audit). **Ninguna pantalla los usa** (`grep ghl/fallos src/` = 0). Local: 1 fila en `ghl_push_failures` sin nadie mirándola |
| 14 | "Pago cobrado pero sin slot" (webhook devuelve 409) | Código | ✘ | `ghl_webhook.py:352` solo hace `logger.error`. No hay tabla de pagos huérfanos, ni alerta, ni cola de acción humana; GHL puede o no reintentar |
| 15 | Ver MRR / ocupación / vencimientos | SQL | ✘ | No existe en API ni UI. Los datos sí están: `sponsorship.precio_mensual` y `fecha_fin` (`/zonas` por agente los trae) y `realtor_slot*`. Local: 0 sponsorships activos, así que ni sirve de demo |
| 16 | Funnel, demanda insatisfecha, link-health, barrios/stats | Código | ✘ en UI | Los 4 endpoints existen (`admin.py:371,470,893,1486`) y ningún componente los llama |
| 17 | Aprobar/retirar link muerto desde el mail | Código + curl | ✔ | `link_review`: token firmado, GET muestra confirmación, POST consume (`jti`). Sin token → 422. Acción queda con `who="email-link"` pero **no escribe en `admin_audit_log`** |
| 18 | Revisar salud del pipeline (qué cron corrió) | SQL | ✘ | `raw.cron_runs` y `raw.data_quality_runs` existen pero no hay pantalla ni endpoint. Local: `cron_runs` 0 filas (el cron no corre en local, esperado) |
| 19 | Deshacer una acción (rollback) | Código | ✘ | Ninguna acción admin guarda estado previo. Aprobar/rechazar listing y agente pueden revertirse a mano por estado, `quitar_zona` no (B-06), `editar_usuario/lead/evento/tienda/post` registran solo el diff nuevo |
| 20 | Probar el correo (SMTP) | Código | ⚠ | `POST /admin/test-email` existe sin UI |

---

## 2. Divergencia DEV → PROD (regla CLAUDE.md)

Método: tablas en DB local (`raw` 22, `analytics` 22, `staging` 1) vs. referencias a `raw.*|analytics.*|staging.*` en `api/`, `dbt/models`, `scripts/`, `scraping/`, cruzado con `alembic/versions`, `Dockerfile.cron` y `dbt/`. Resultado: las tablas que existen en local están cubiertas; **las ausentes en local son justo las que carga un script manual o un modelo dbt que aún no corrió**.

| Tabla | Quién la carga | ¿cron / alembic / dbt? | Impacto |
|---|---|---|---|
| `raw.pot_usos_medellin` | `scripts/load_estratos_pot.py` (lee `geojson_pot48_2014_usos_generales/…geojson` en la raíz del repo, **no versionado** y fuera de la imagen: `Dockerfile.cron` solo copia scripts/api/scraping/dbt) | **No** en cron. Alembic 0080 solo agrega columnas a `listings_georef`; no crea la tabla. El propio docstring de 0080 dice "hoy huérfanas" | **Reproducido**: `relation "raw.pot_usos_medellin" does not exist`. `cache.py:444` la usa en `_INSERT_LISTINGS_GEOREF` sin guard (`to_regclass`) → `refresh_listings_cache` falla en cualquier DB nueva y `listings_georef` (`uso_suelo_pot`) queda sin refrescar. En prod solo existe porque alguien la cargó a mano una vez: no se puede reconstruir prod desde cero |
| `raw.estratos_manzana` | mismo `load_estratos_pot.py` | **No** | Idem: mismo SELECT (estrato manzana) en `listings_georef`; misma falla |
| `raw.pois` | `load_pois.py` (TRUNCATE + carga) y `load_pois_overpass.py` | Cron lunes 04:00 encadenado con `&&` (OK). Alembic no la crea | Ausente en local → `analytics.barrios_pois_distancia` = 0 filas en local; drawer "Entorno" vacío en DEV (el caso que cita CLAUDE.md). En prod sí corre; el riesgo es la ventana TRUNCATE→recarga (sin staging) |
| `raw.icfes_municipio`, `raw.internet_speed_tiles`, `raw.ruido_estaciones`, `raw.obras_publicas_planeadas` | `load_icfes_municipio`, `load_internet_speed`, `load_ruido_siata`, `seed_obras_publicas` (crean con CREATE TABLE en el script) | Sí, cron (trimestral/semanal/mensual). Sin alembic | Funciona en prod, pero la tabla no existe hasta la primera corrida del cron (hasta 3 meses para icfes/internet); cualquier endpoint que las lea antes → 500. Local: ausentes |
| `raw.catastro_medellin`, `raw.catastro_medellin_vigente`, `analytics.catastro_comunas_stats` (carga) | `load_catastro_medellin[_vigente].py` (CSV gitignored `*.csv`) | **No** (declarado "NO agendado" en el crontab) | Datos servidos por la app sin camino reproducible. `catastro_comunas_stats` existe en local (alembic crea el esquema), pero su contenido depende de un CSV que no está en el repo |
| `raw.criminalidad`, `raw.criminalidad_comunas*`, `raw.criminalidad_municipios`, `analytics.barrios_seguridad` | `load_seguridad.py` vía `run_seguridad_mensual.py` (cron día 1); `load_seguridad_otros_municipios.py` | Parcial: Medellín sí; **otros municipios no** | Seguridad de los otros 9 municipios queda congelada |
| `raw.indices_precio_vivienda`, `raw.ipvn_dane`, `raw.ipvu_banrep` | Ningún script en el repo (sin `CREATE`/`INSERT` en scripts) | **Ninguno** (tampoco alembic) | Referenciadas por `api/` y `dbt/models/sources.yml`; origen desconocido = tabla "cargada a mano alguna vez". Si dbt corre `--full-refresh` en DB nueva, el modelo falla |
| `raw.compraventas_orips` | `load_compraventas_orips.py` | **No** en cron (la tabla la crea alembic 0039) | Tabla existe y vacía/estática; `analytics.compraventas_municipio_stats` (la usa `api/`) no existe en local ni en alembic/dbt: sin dueño |
| `raw.airbnb_barrios`, `raw.airbnb_listings_portal` | `fetch_airbnb_otros_municipios.py`, `fetch_airbnb_str_ids.py` | **No** (decisión documentada en el crontab) | `run_airbnb_semanal` sí corre; los modelos dbt que leen estas dos fallan en DB nueva |
| `analytics.barrios_trafico_perfil`, `raw.trafico_muestras`, `analytics.barrios_congestion` | `trafico_muestrear.py` → `compute_trafico_perfil.py` (necesitan HERE_API_KEY) | **No** (declarado) | Alembic 0116 referencia `barrios_trafico_perfil` pero no la crea el cron; `zona_tiempos_recorrido` es VIEW sobre una tabla que puede no existir |
| `analytics.zonas_nivel_precio`, `analytics.embudo_zona` | modelos dbt (`dbt/models/analytics/…sql`) | Sí, dbt, `run_dbt_full_refresh` lunes 07:30 | Ausentes en local. **`get_nivel_zona` (`zona_sponsor_service.py:36`) hace SELECT sin try/except**: en una DB donde dbt aún no corrió, asignar zona devuelve 500. En prod: ventana desde el primer deploy hasta el primer lunes |
| `raw.listings_habi/fincaraiz/metrocuadrado/premium/renta_media/casadolcecasa` | scrapers dentro de `refresh_data`, `run_listings_metrocuadrado`, `run_renta_corta` | Sí (casadolcecasa: `load_casadolcecasa.py` **no** en cron) | OK salvo casadolcecasa |
| `raw.listing_media_mirror` | `mirror_listings_media.py --limit 5000` dentro de `run_listings_metrocuadrado` | Sí (indirecto) | OK; depende de que el job largo no muera antes (va después de `enrich_barrios_stats`) |
| `raw.parametros_sistema`, `raw.cron_runs`, `raw.scrape_runs`, `raw.data_quality_runs`, `raw.api_cost_ledger`, `raw.barrio_alias`, `raw.barrios`, `analytics.barrios_cd/contexto/medianas/liquidez/georef`, `staging.stg_listings_unificado` | alembic (esquema) + cron/cache/dbt (contenido) | Sí | OK. `barrios_medianas`/`listings_georef` las reescribe `cache.py` en cada arranque de worker (no el cron) |
| Seeds: `raw.poblacion_comuna/municipio`, `barrios_amenities`, `barrios_verde`, `barrios_airbnb_real` | seeds dentro de migraciones (0060, 0081…) o dbt | Sí | OK; no se encontró writer en scripts, consistente con seed por alembic |
| `analytics.listings_georef_old/_new`, `stg_..._old/_new`, `barrios_medianas_new/old`, `raw._bk_apartaestudio_0105` | swaps de `cache.py` y backup manual | n/a | `raw._bk_apartaestudio_0105` es un backup manual olvidado en la DB; limpiar. Si un refresh muere entre DROP y RENAME quedan `_new/_old` huérfanos |

Scripts de carga/compute **sin entrada en `Dockerfile.cron`** (verificado con grep): `load_casadolcecasa`, `load_catastro_medellin`, `load_catastro_medellin_vigente`, `load_compraventas_orips`, `load_estratos_pot`, `load_routing_here`, `load_seguridad_otros_municipios`, `load_traffic_here`, `compute_uso_suelo_barrio`, `fetch_airbnb_otros_municipios`, `fetch_airbnb_str_ids`. (`load_valle_aburra`, `load_medellin_fincaraiz`, `load_seguridad`, `mirror_listings_media`, `enrich_barrios_stats`, `compute_trafico_perfil`, `trafico_muestrear` cuelgan de otros jobs.)

---

## 3. Bugs y riesgos por severidad

### Alta

**B-01 — No se puede reconstruir prod ni crear un DEV limpio: `refresh_listings_cache` revienta por `raw.pot_usos_medellin` / `raw.estratos_manzana`.**
Repro: `docker exec social-postgres psql -U social -d social -c "select 1 from raw.pot_usos_medellin"` → `relation does not exist`. Causa: la tabla la crea `scripts/load_estratos_pot.py` desde un geojson fuera de git y fuera de la imagen cron; ni cron ni alembic la crean. `_INSERT_LISTINGS_GEOREF` (`cache.py:444`) la usa sin guard. Arreglo mínimo: guard `to_regclass` + `LEFT JOIN` condicional (degrada a NULL), y graduar la carga a alembic (tabla + geojson comprimido en R2 descargado por el cron, o `COPY` desde un dump versionado).

**B-02 — Pago cobrado sin slot queda solo en un log.** `ghl_webhook.py:352-354` ante `SlotError` solo hace `logger.error` y responde 409. Dinero cobrado, nadie asignado, ninguna cola ni alerta (Sentry captura `logger.error` solo si el logging integration está activo; no hay tabla `pagos_huerfanos`). Repro: POST `/api/v1/webhook/ghl` con secreto válido y `realtor_slot` para una zona ocupada (en local el secreto está vacío → 503, no reproducible; es por código). Arreglo: tabla `webhook_inbox` (payload crudo, estado, error, pago_ref) + fila visible en el panel + alerta.

**B-03 — Acciones de dinero sin audit: `realtor_preferido.py` `admin_asignar` y `admin_liberar` no llaman `_audit`.** Regalar o liberar un slot pagado no deja rastro (`grep _audit` en el archivo = 0). También sin rate limit ni re-auth, a diferencia de `asignar_zona`.

**B-04 — `asignar_zona_admin` no valida `meses` ni `precio_mensual`.** `ZonaCreate` (`admin_agentes.py:140`) acepta `meses` negativo/0/10000 y `precio_mensual` 0 o negativo (`precio_zona` devuelve el override tal cual). `meses=-5` crea un sponsorship con `fecha_fin` en el pasado; `precio_mensual=-1` ensucia cualquier MRR futuro. Es el mismo servicio que usa el webhook de pago. Falta `Field(ge=1, le=36)` y `gt=0`.

**B-05 — Asignar zona devuelve 500 si dbt no corrió.** `get_nivel_zona` consulta `analytics.zonas_nivel_precio` sin manejo de tabla inexistente (ausente en local). Ventana real en cada entorno nuevo hasta el primer lunes 07:30 UTC.

### Media

**B-06 — `quitar_zona` es DELETE duro y sin snapshot.** `admin_agentes.py:170`: borra la fila, el audit guarda `detalle=None` (ni agente, ni zona, ni fechas, ni precio). No hay forma de saber qué se quitó ni de restaurarlo; además se pierde la historia para churn/MRR. Cambiar a `estado='cancelada'` + `cancelled_at/by`.

**B-07 — El audit log no es inmutable y puede perder acciones en silencio.** No hay trigger/REVOKE contra UPDATE/DELETE (`pg_trigger` sin triggers en `admin_audit_log`); `_audit` hace `except Exception: pass` (`admin.py:75`), así que la acción se ejecuta y el rastro puede no escribirse; se audita después del commit de la acción, no en la misma transacción. Sin `before/after`, sin `request_id`. Acciones sin audit: slots (B-03), decisiones de `link_review` (`who="email-link"`), `asignador /intake/{id}/asignar`, `test-email`.

**B-08 — El admin con login Google/magic-link no puede aprobar ni suspender agentes** hasta fijar contraseña (`_verify_admin_password`). El mensaje es claro pero bloquea la operación diaria; no hay alternativa (TOTP, o re-auth por magic link).

**B-09 — Un único admin, sin roles.** `ADMIN_EMAIL` es una sola cuenta; no hay "soporte/moderador" con permisos acotados ni segundo admin (continuidad). `ADMIN_ALLOWED_IPS` y `ADMIN_REQUIRE_DB_ROLE` vienen apagadas.

**B-10 — Webhook GHL sigue con secreto estático.** Sin HMAC del cuerpo ni timestamp/nonce: quien capture un request puede reenviarlo. Idempotencia solo para `realtor_slot` (por `pago_ref`); `agent/evento/tienda/visita/referidor` son upserts sin `event_id` ni dedupe. Rate limit 120/min por IP (en memoria, por worker).

**B-11 — Sin backups ni restauración probada.** `grep` de `pg_dump|backup` en cron, workflows, scripts y Dockerfiles: solo menciones en docs/migraciones. `INFRAESTRUCTURA.md` §7 lo lista como trigger futuro. Postgres es imagen propia `postgis/postgis` en Railway (no managed) → los snapshots dependen de que alguien los haya activado a mano. Con `raw._bk_apartaestudio_0105` como único "backup" encontrado.

**B-12 — Cron: flock solo por job, no entre jobs que escriben la misma tabla.** `run_job.py:138` evita solapamiento del mismo job, pero `ingest_pois` (TRUNCATE) y `compute_barrios_pois` ya están encadenados con `&&` solo en esa línea; `refresh`/`listings_m2`/`run_dbt_full_refresh`/`remates_dbt` (lunes 07:30, 10:00 miércoles) pueden pisarse con `cache.py` swaps. Además `run_job.py` no tiene timeout por job (el propio docstring lo admite) y `alembic upgrade head` corre en cada arranque de la API sin gate.

### Baja

**B-13 — Funcionalidad de admin sin UI** (posts/eventos/tiendas pendientes, funnel, demanda insatisfecha, link-health, barrios/stats, test-email, GHL fallos): el operador depende de curl o de no moderar. Ver §1 pasos 6-8, 13, 16.

**B-14 — Eventos y tiendas no tienen "rechazar".** Solo se aprueba; lo no aprobado queda pendiente para siempre o se edita.

**B-15 — CI no cubre lo que más diverge.** `ci.yml` corre pytest sin los tests con DB (`--ignore=test_link_checker.py`, `require_db` omitidos según la auditoría anterior) y `npm run build`; los tests de frontend son `continue-on-error`. No hay job que haga `alembic upgrade head` en una DB vacía + `dbt compile`/`parse` + validación del crontab (habría atrapado B-01 y B-05). Tampoco hay `railway.toml` con healthcheck por servicio (el `/health` existe pero el archivo lo declara deshabilitado).

**B-16 — Observabilidad parcial.** Sentry en API (`traces_sample_rate=0.1`, `send_default_pii=False`) y en `run_job` + `data_quality_check`. Falta: alertas si un cron **no corre** (solo avisa si corre y falla; un `finished_at NULL` zombie no alerta), métricas de negocio, uptime externo, y log agregado.

---

## 4. LO QUE NO ESTAMOS CONSIDERANDO

| # | Idea | Por qué importa (evidencia) | Esfuerzo |
|---|---|---|---|
| 1 | **Pestaña "Negocio" con MRR, ocupación y vencimientos** | Los datos ya existen (`sponsorship.precio_mensual/fecha_fin`, `realtor_slot*`); hoy solo hay un conteo. Un SQL + 1 tabla: MRR, zonas libres/ocupadas por nivel A/B/C/D, vencen en 7/30 días, churn mensual | M |
| 2 | **Bandeja única "requiere acción"** | Hoy cada cola vive en un endpoint distinto (agentes pendientes, listings en revisión, posts/eventos/tiendas, fallos GHL, pagos huérfanos, leads sin dueño). Una pantalla con contadores y botón de acción; reutiliza los endpoints que ya existen | M |
| 3 | **`webhook_inbox` + dead-letter** | Guardar cada webhook (GHL/Stripe) crudo con estado y error; reprocesar desde el panel; cierra B-02 y la idempotencia de B-10 | M |
| 4 | **Alertas de pipeline caído (no solo fallido)** | Alerta si un job no tiene `raw.cron_runs` en 1.5× su periodo, o si `finished_at IS NULL` pasa de N horas; si `listings_georef`/`barrios_medianas` no se refrescan en 24 h (ya ocurrió: medianas 12 días stale). Canal: Sentry cron monitors o webhook Slack | S |
| 5 | **Backups automáticos + restore drill mensual** | B-11. `pg_dump` nocturno a R2 (ya hay credenciales R2) con retención 14/8/3 y un job mensual que restaura en una DB temporal y verifica conteos; documenta RPO/RTO | M |
| 6 | **Test de "DB desde cero" en CI** | Job: Postgres+PostGIS vacío → `alembic upgrade head` → `dbt parse` → arrancar API → `refresh_listings_cache`. Habría detectado B-01/B-05 y obliga a graduar loaders huérfanos | M |
| 7 | **Graduar los loaders huérfanos (inventario → alembic/cron)** | §2: 11 scripts sin cron y 3 tablas (`indices_precio_vivienda`, `ipvn_dane`, `ipvu_banrep`) sin origen conocido. Subir los insumos (POT, estratos, catastro) a R2 y que el cron los baje; marcar los demás como "descontinuado" en `INVENTARIO_DATOS.md` | L |
| 8 | **Audit log fuerte + deshacer** | Trigger anti UPDATE/DELETE, escribir audit en la misma transacción, guardar `before/after`, botón "revertir" para estado de agente/listing/zona (soft-delete en sponsorship). Cubre B-06/B-07 | M |
| 9 | **Feature flags y modo mantenimiento** | Hoy se apaga algo con redeploy. Tabla `feature_flag` (cobro de slots, registro de agentes, scraping X, emails) leída con cache de 60 s; permite apagar un flujo roto sin deploy | S |
| 10 | **Roles de admin y 2FA** | B-08/B-09: segundo admin de respaldo, rol "moderador" (solo colas, sin dinero), re-auth por TOTP o magic link en lugar de contraseña | M |
| 11 | **Runbook + checklist de incidentes** | `docs/RUNBOOK.md`: "pago sin slot", "cron caído", "cache vacío", "restaurar backup", "rotar secreto GHL/Stripe", con comandos exactos. Hoy el conocimiento está en comentarios del `Dockerfile.cron` | S |
| 12 | **Métricas de producto y de costos en el panel** | Embudo ya calculado (`/admin/funnel`, `embudo_zona`) pero sin UI; sumar `raw.api_cost_ledger` (costo AirROI/APIs), tiempo medio visita→respuesta del realtor, % leads reasignados por `sweep_asignados`, y costo Railway mensual (§6 de `INFRAESTRUCTURA.md` lo pide) | M |
| 13 | **Plan de recuperación ante desastre (DR)** | Un solo Postgres en Railway, imagen propia, sin réplica; la reconstrucción hoy es imposible (B-01 + catastro CSV local). Documentar y ensayar: dump → nueva instancia → alembic → cron de recarga → verificación | L |

---

## Resumen operativo

- Lo ya corregido desde la auditoría del 21-nov es sustancial (Stripe, pago_ref, URLs, locks, CI, `run_job`, `ghl_retry`).
- Lo más urgente es **B-01** (prod no reconstruible), **B-02/B-03** (dinero sin rastro) y **B-04** (validación de zona/precio) antes de empezar a cobrar.
- El mayor retorno para el operador: exponer en el panel lo que **ya existe** en API (§1 pasos 6-8, 13, 16) y un panel de MRR/vencimientos (idea 1), de bajo costo porque los datos ya están.

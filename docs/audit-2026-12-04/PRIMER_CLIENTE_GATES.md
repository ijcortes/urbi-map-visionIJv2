# Medellín Social: listo para el PRIMER CLIENTE (criterios de salida del loop)

**Definición de "primer cliente" (ACLARADA por Israel: "me refiero a todos"):** el producto debe poder atender de punta a punta, sin intervención manual de código, al primer usuario REAL de CADA tipo: **realtor** (se registra, es aprobado, paga zona/slot, recibe leads, se le factura), **negocio local** (aplica/se crea, es aprobado, aparece en barrio y mapa, ve resultados, paga plan), **propietario** (publica, es moderado, se entera, lo atiende un agente), **comprador/arrendatario local y extranjero** (busca, contacta, la visita llega al agente), **embajador/afiliado** (aplica, es aprobado, tiene código y atribución), **pasante**, y **suscriptor** (newsletter con consentimiento y baja). El **admin** debe poder operar todo eso. Los gates G1–G7 siguen; G8–G12 cubren las demás personas.

Fuente de hallazgos: `docs/audit-2026-12-04/00-CONSOLIDADO.md` y los reportes 01–06. Regla del repo (CLAUDE.md): nada pasa a prod sin verificarse en DEV; todo cambio de datos vive en alembic/cron/dbt.

## Gates (marcar ✔ solo con evidencia verificada)

### G1 — Cobro → activación (bloquea ingresos)
- [ ] Checkout de zona/slot funcional usando los productos de GHL de Ken; una sola ruta de pago. *Código listo (`/realtor-preferido/checkout` → `GHL_SLOT_CHECKOUT_URL`; legacy `/zonas/checkout` ahora 410). Falta el Payment Link + WF-PAY en GHL: `PROMPTS_GHL_pago-slot.md` (Israel debe pegarlo y fijar `GHL_SLOT_CHECKOUT_URL`).*
- [x] ✔ Webhook de pago idempotente (ledger `realtor_preferido_pago` + `pago_ref` obligatorio; ruta legacy sin ledger retirada). Evidencia DEV: reenvío con mismo `pago_ref` → `{'accion':'duplicado'}`, `fecha_fin` sin cambio (script scratchpad `g1_verify.py`); tests `test_pago_idempotencia.py`.
- [x] ✔ Agente inactivo que ocupa una posición ya no rompe el cobro: `asignar_slot` usa `slots_ocupados` (incluye inactivos). DEV: pos 1 de agente `inactivo`, pago nuevo → asignado pos 2, sin UniqueViolation. Test `test_agente_suspendido_no_provoca_posicion_duplicada`.
- [ ] Precio oficial único (USD vs COP): alinear `realtor_preferido_precio`, `MISION_VISION`, GHL y UI. **Decisión de Israel pendiente.**
- [x] ✔ Pago cobrado sin slot/agente deja fila en `realtor_pago_huerfano` (migración 0137) + `GET /realtor-preferido/admin/pagos-huerfanos` y `POST .../{pago_ref}/resolver`. DEV: pago de agente inexistente → 404 + fila `pendiente`. (Aviso por email/WhatsApp al admin: queda en WF-PAY del prompt GHL.)
- [x] ✔ `asignar_zona_admin`: `meses` 1–60, `precio_mensual` > 0, zona validada (422). Test `test_zonacreate_rechaza_meses_y_precio_no_positivos` (verificado a nivel de modelo/servicio, no por HTTP).

### G2 — Leads llegan al cliente (lo que paga)
- [x] ✔ La zona pagada gana sobre el slot gratis: `asignar_intake` evalúa patrocinio antes que slots. DEV (`scratchpad/g2_verify.py`): barrio 10 con slot gratis de la casa + sponsorship de AUDIT Uno → intake asignado al owner de la agencia (`agency_id` en el resultado), no a `via: realtor_preferido`. Tests `test_g2_leads.py`.
- [x] ✔ Visita en listing propio: el POST ya no se salta (`fav_key` = id interno); ahora además rechaza fecha pasada (400) y sin contacto (422), y la hora se envía como `-05:00` (Medellín), no TZ del navegador. DEV: POST con id de listing propio → 201, fila en `visita_solicitud` con `agent_id` del dueño y fecha 2099 (test `test_visita_en_listing_propio_crea_fila_con_agente`).
- [x] ✔ (email) Aviso de lead nuevo (intake y visita) ya existía; añadido recordatorio a las 12 h de intakes asignados sin aceptar (migración 0138 `intake.recordatorio_at`, `recordar_asignados_pendientes`, cron `sweep_asignados` horario) + reasignación a 24 h (sweep existente). Visitas ya tenían 12 h/24 h (`visita_followup`, */30). DEV: recordatorio 1ª llamada=1, 2ª=0. **WhatsApp**: no implementado (depende de WF de GHL, ver G6).
- [x] ✔ PATCH `/realtor/visitas/{id}`: el patrocinio solo da permiso si la visita no está ruteada a un agente de OTRA agencia; `agent_id` del cliente solo se honra con slot activo en la zona del inmueble. DEV: owner de AUDIT Uno sobre visita ruteada a otra agencia → 404; con `agent_id` NULL en su zona → cancelada.

### G3 — Onboarding del realtor
- [x] ✔ Registro → rechazo → reconsiderar → aprobación → suspensión → reactivación, de punta a punta con `realtor.dev` / `admin.dev` en DEV (API local :8015, script scratchpad `g3_verify.py`): registro 200 `pendiente`; rechazar → `rechazado`; **nuevo** `POST /admin/agentes/{id}/reactivar` (rechazado→pendiente, inactivo→activo, 409 en otros estados, pide password admin); aprobar → `activo`; suspender → `inactivo`; reactivar → `activo`; asignar slot → 200. Tests `test_g3_onboarding.py`.
- [x] ✔ `GET /listings/agentes/{id}` ya no da 500: migración 0140 añade `agent.verificado` (aplicada en DEV). DEV: perfil del agente recién aprobado → 200.
- [x] ✔ Email del agente fuera de los endpoints públicos (directorio, similares y ficha de agentes del listing). DEV: `/listings/agentes` sin la cadena `email` en el JSON. Zonas con validación: ya cubierto en G1 (`ZonaCreate`, `validar_zona`).
- [x] ✔ Rechazado/suspendido tienen camino de reactivación (arriba) y las acciones admin de slots dejan `_audit`: `asignar_slot`, `liberar_slot`, `marcar_realtor_casa`, `resolver_pago_huerfano`, `reactivar_agente` (DEV: filas en `admin_audit_log`).
- [x] ✔ Reporte mensual único: se retiró el cron 13:00 `realtor_reporte_mensual` (y su script, no idempotente); queda `reporte_mensual` (idempotente por agente/periodo) y ahora un agente con slot Preferido y sin tráfico recibe aviso con consejos (tests `test_slot_sin_trafico_recibe_senal`, `test_sin_slot_y_sin_trafico_no_envia`). No verificado: envío SMTP real (SMTP vacío en DEV).

### G4 — Legal/fiscal mínimo para cobrar
- [x] ✔ Habeas data (Ley 1581): newsletter (doble opt-in + baja HMAC, test `test_g4_newsletter.py`) **y** consentimiento obligatorio en afiliado, embajador, pasantías, negocio (`business/aplicar`), posts de comunidad, visitas (anónimas) y magic link: backend 422 sin `habeas_data`, prueba en `consentimiento_datos` (migración 0139: email, origen, versión del aviso, fecha) y, en magic link, la cuenta nueva nace con `habeas_data_aceptado`. Front: `HabeasCheckbox` en los 7 formularios. Evidencia DEV (API local :8014 con este código): POST afiliados sin flag → 422; con flag → 200 y fila `afiliado | 2026-11-07` en `consentimiento_datos`; tests `test_g4_consentimiento.py` (7 casos) + hardening, 12 passed; tsc OK. Pendiente fuera del repo: el envío del newsletter va por GHL (`PROMPTS_GHL_newsletter.md`).
- [ ] T&C de slots/zonas, política de reembolsos, factura DIAN/IVA y medio de pago en Colombia definidos. **Decisión humana.**
- [x] ✔ Política de contenido scrapeado: el drawer de un listing no-propio muestra solo un resumen (280 car.) + enlace «Ver aviso completo en {fuente} ↗» (`CollapsibleDescription`), y la política de privacidad (sección 15) lo declara en ES/EN. «Avalúo catastral» ya es el único término usado en drawer, i18n y política (grep sin variantes). Evidencia: tsc OK, vitest 215/219 (los 4 fallos son timeouts i18n de `MapFilterBar`, archivo no tocado).

### G5 — Paridad DEV→PROD y operación
- [ ] `raw.pot_usos_medellin` / `raw.estratos_manzana` y los 11 scripts de carga fuera del cron: llevarlos a alembic/cron/dbt o documentar el job.
- [ ] Healthcheck en `railway.toml`, backup con restauración probada, alerta si un cron no corre.
- [ ] Webhook GHL con HMAC/timestamp; `/track` y `/aplicar` sin envenenamiento (rate limit por IP real).
- [ ] Panel admin mínimo: pendientes, MRR/vencimientos, fallos GHL con reintento.

### G6 — GHL (se entrega como PROMPT para el AI Builder; Claude verifica por API en solo lectura)
- [ ] Prompt aplicado: custom fields, pipeline "Preferred Realtor", calendarios, WF-1..WF-6, Payment Links, limpieza de precios, todo en inglés (`PROMPT_GHL_AI_BUILDER.md`).
- [ ] Verificado por `scratchpad/ghl_read.py` + `ghl_tagtest.py` (contacto de prueba creado y borrado; la autorización de Israel fue para ESA prueba, pedir de nuevo antes de escribir otra cosa).
- [ ] Tags en español renombrados en GHL **solo después** de desplegar el código en inglés.
- [ ] Webhook GHL→sitio (`ghl_webhook.py` NotImplementedError) implementado para `realtor_slot` al menos.

### G7 — Cara pública
- [ ] Cifras inventadas fuera de home/login; /negocios y /local-business sin 404; Comparar/Simular no llevan a /planes para compradores; sitemap con barrios; i18n sin Spanglish en la ficha.

### G8 — Negocio local (reporte 04)
- [x] ✔ `/negocios` y `/local-business` ya no dan 404: `/negocios` → landing `/negocios/unirse`, `/local-business` → `/local-business/todos` (rutas índice con `redirect`, `src/routes/*/index.tsx`). DEV (vite :8083, curl -L): `negocios -> 200 /negocios/unirse`, `local-business -> 200 /local-business/todos`; tsc OK. Precios: la página (comparativa, tarjeta y select) decía Featured $199 + $200/mes; ahora **$99 USD/mes** como `planes_negocio`/`/business/planes` (Hotspot $29 ya coincidía). **Confirmar con Israel que $99 es el precio vigente** (ver "Necesita a Israel").
- [x] ✔ Puente lead→tienda: migración 0141 (`leads_negocio.tienda_id/nota/updated_at`), `GET /admin/leads-negocio`, `POST /admin/leads-negocio/{id}/convertir` (crea la tienda activa, plan `free`, dueño por email si existe, lat/lon dados o centroide del barrio, 409 si ya convertido o duplicado) y `.../descartar`; todo con `_audit`. DEV (API local :8016, admin.dev): lead 19 → convertir 200, tienda activa con lat/lon, reconvertir 409, `admin_audit_log` con `convertir_lead_negocio`. Aprobar un negocio de `mi-negocio` (`aprobar_tienda`) ahora geocodifica al aprobar: DEV tienda 14 `lat 6.3085765 lon -75.5590428` y aparece en `GET /comunidad/1/tiendas` con coordenadas. Backfill de tiendas activas sin coordenadas en la misma migración. Pendiente fuera de alcance: UI del admin para estas colas (los endpoints existen), rechazo con motivo de `mi-negocio`.
- [x] ✔ Negocio aprobado visible en directorio: `/business/directorio` admite `subido_por IS NOT NULL` aunque no tenga rating (ordena destacado, rating, nombre). DEV: `directorio incluye: True` para el negocio de negocio.dev. Tests `test_g8_negocio.py`.
- [x] ✔ `mi-negocio`: categoría fuera de las 29 → 422, barrio inexistente → 422, duplicado (mismo dueño+nombre+barrio) → 409, tope 5 pendientes → 429, nuevo `GET /business/mis-negocios`. `aplicar`: `plan_tipo` fuera de free/hotspot/featured → 422, `barrio_id` inexistente → 422, HTML en nombre/mensaje/teléfono/categoría → 422 (B6), y el dedupe de 24 h ahora es por correo + nombre (un dueño con 2 locales ya no pierde el segundo). DEV: zzz→422, barrio 99999999→422, duplicado→409, plan `oro`→422. Pendiente: edición del negocio por su dueño (no existe PATCH).
- [ ] Cobro → `destacado`/hotspot (`suscripciones_negocio`, `hotspots.suscripcion_id` NOT NULL) y vencimiento. **No construido a propósito** (precio y modelo sin decidir). Entregado el prompt GHL en inglés: `PROMPTS_GHL_negocio-local.md` (productos, Payment Links, WF de pago y de vencimiento; hoy termina en tarea para el admin porque no existe webhook GHL→sitio, ver G6).
- [x] ✔ `/track` sin inflado (la mitad "no inflado"): `/track/impressions` descarta duplicados dentro del request y (IP, entidad) por 30 min; tope global por entidad (120/min) en `/track` e impresiones aunque roten X-Forwarded-For/session; `entity_id` con `<`/`>`/control → 422. DEV: 100 impresiones idénticas → `n: 1`, 1 fila en `user_events`; test con 130 eventos de IPs simuladas → ≤120 filas. Sigue abierto: la parte "el negocio ve impresiones/clics" (dashboard de prueba de valor) NO existe — ningún endpoint entrega esos números al negocio.

### G9 — Propietario (reporte 02)
- [x] ✔ Moderación real: aprobar/rechazar envía email al dueño (`notify_owner_listing_aprobado/rechazado`, falla suave), rechazar retira el listing del mapa, y `GET /listings-propios/mis-listings` devuelve `motivo_rechazo`, etiqueta correcta por estado (No aprobada / Pausada / Publicación cerrada) y `acciones` permitidas; `mis-propiedades.tsx` muestra el motivo y botones Pausar/Reanudar/Bajar. (El PATCH ya no deja auto-aprobarse: venía de PR 4.) DEV (API :8017, propietario.dev + admin.dev): rechazo con motivo → mis-listings `rechazado | No aprobada | "Las fotos no muestran la propiedad"`; aprobar → `publicado | Verificada | [pausar,bajar,editar]` y 1 fila en `stg_listings_unificado`; pausar → 0 filas en el mapa al instante; reanudar → 1; PATCH `estado=publicado` sobre rechazado → 409; bajar (204) → mapa 0 y el intake del realtor pasa a `descartado` (antes quedaba `asignado`). Pendiente: editar contenido (solo precio/descripción vía PATCH, sin UI) y email de ``rechazo/aprobación`` verificado solo por código (SMTP vaciado en DEV).
- [x] ✔ `aceptar_intake` asigna `owner_id` (migra el flujo "borrador"): DEV intake de reclamo aceptado por realtor → `listing.owner_id = owner del reclamante: t` y aparece en su mis-listings. Reclamos: teléfono inválido → 422 (`abc`); solo el PRIMER reclamo de un inmueble crea intake, el 2.º queda `en_disputa` (DEV: 2 reclamos → 1 intake nuevo); `notify_admin_reclamo` ahora se llama; cola admin `GET /admin/reclamos` y `POST /admin/reclamos/{id}/resolver` (aprobado → rechaza a los demás y enruta el lead del aprobado; rechazado exige nota; 409 si ya resuelto; `_audit`). DEV: aprobar a "Dos" → "Uno" rechazado, intake creado, 2 filas `resolver_reclamo` en `admin_audit_log`. Validación al publicar: precio 100.000–100.000 millones (422), pin fuera del Valle de Aburrá o a >2,5 km del barrio (422), barrio inexistente (422), >20 fotos (400), teléfono de contacto/OTP inválido (422; antes "abcdefg" se verificaba), matrícula duplicada normalizada contra publicaciones vivas (409), tope 10 publicaciones vivas por dueño (429) y 30/hora por IP. DEV: precio 1→422, 0,0→422, 21 fotos→400, pin lejano→422. Migración 0142 (nota/resuelto_por/intake_id en `listing_reclamo`, índices). Tests: `api/tests/test_g9_propietario.py` (3 passed con `-m require_db`) + suites previas de listings-propios/moderación/intake verdes. Fuera de alcance: UI del admin para la cola de reclamos (endpoints listos), verificación real de matrícula contra ORIP/catastro, visitas a listings no publicados, que el teléfono publicado sea el verificado.
- [x] ✔ (parcial, decisión pendiente) `/conectar-agente` retirado de los CTAs de `/vender` (→ `/agentes`) y de `/publicar` (éxito de propietario ya no promete "se activa de inmediato"; el CTA de agente apunta a `/agentes/registro`); `tsc` OK. "Listing Destacado $1.000 USD" no tiene producto: `/vender` ya no dice "Pago único · $1,000 USD" ni "Publicar con destacado", dice que publicar es gratis y el destacado de pago aún no está disponible. **Israel debe decidir si el producto existe y su precio** (ver "Necesita a Israel").

### G10 — Comprador / arrendatario (reporte 01)
- [x] ✔ Ya cubiertos por gates anteriores (verificados en el código de esta rama): B1/B5 visita en listing propio, fecha pasada y zona horaria (G2); B3 magic link sin consentimiento (G4: exige `habeas_data` y lo registra en `consentimiento_datos`); favoritos de listing propio: DEV `comprador.dev` agrega el uuid del listing 235043935 y `GET /favoritos/listings` devuelve precio/foto/barrio (no NULL).
- [x] ✔ B2 comparador/simulador sin callejón: los enlaces «Simular» del panel de barrio (`FloatingPanel`) y de la ficha (`listing.$id`) solo se ven a agentes (`AgenteOnly`); el resto ya estaba tras `useIsAgente`; `/comparador` y `/simulador` mandan al comprador a `/map` en vez de a `/planes` de agente. tsc OK; vitest 217/219 (los 2 fallos son i18n preexistentes: MapFilterBar/publicar y «Metrocuadrado»).
- [x] ✔ B10 registro con email existente: misma respuesta (sin oráculo de cuentas) pero ahora se envía un enlace de acceso al dueño del correo. DEV (API :8018): `POST /auth/register` con `comprador.dev@example.com` → 201 genérico y fila nueva en `magic_link_tokens`. Test `test_registro_con_email_existente_manda_enlace_y_responde_igual`.
- [x] ✔ B11 `/barrios/{id}/listings`: `total` y lista coinciden aunque el barrio no tenga fila en `analytics.barrios_mercado` (`LEFT JOIN med ON TRUE`). DEV barrio 236: antes `total:1, listings:[]`, ahora devuelve el listing propio. Test `test_barrio_listings_sin_fila_de_mercado_igual_lista`.
- [x] ✔ B12 500 con CORS: el 500 no capturado sale como JSON `{"detail": ...}` con `Access-Control-Allow-Origin` (middleware interno a CORS). DEV: `GET /barrios?fields=map` (500 por tablas ausentes en la DB local) responde `access-control-allow-origin: http://localhost:8082`. Test `test_500_lleva_cabeceras_cors`.
- [ ] Pendiente (otros gates / decisión): B4 cifras inventadas y B7 i18n/Spanglish/WhatsApp en español → **G7**; B9 alertas (UI de gestión, «baja de precio», filtros) y filtros de arriendo (mascotas, administración, nómada), guía extranjero, calculadora de costo total, comparador libre para compradores, páginas de barrio con datos sin registro, seguimiento post-contacto: producto grande, **decisión de Israel** de prioridad (secciones 3.1–3.12 del reporte 01).

## Protocolo de cada iteración del loop
1. Leer este archivo y `00-CONSOLIDADO.md`; elegir el siguiente ítem sin ✔ de MAYOR impacto. Orden: primero lo que bloquea ingresos o seguridad de datos (G1, G2, G4), luego un recorrido completo por persona (G3, G8, G9, G10, G11, G12), luego G5, G6 y G7. Al cerrar cada persona, repetir su journey completo en DEV con sus usuarios *.dev y registrar el resultado.
2. Trabajar en una rama pequeña (`gate/<id>-<tema>`), con test; verificar en el entorno DEV local (ver `~/.claude/estados/auditoria-urbi-2026-12-04.md`); commit; PR contra `feat/realtor-preferido-integrado`.
3. Marcar ✔ aquí con la evidencia (comando, salida, commit).
4. Todo lo de GHL: agregarlo como prompt en `docs/audit-2026-12-04/PROMPTS_GHL_<tema>.md` (en inglés, pegable) y verificar por API de lectura cuando Israel diga que lo aplicó.
5. Todo lo que dependa de una decisión o dato humano va a la sección "Necesita a Israel" abajo; NO bloquear el loop por eso, seguir con el siguiente ítem.
6. Salir del loop cuando todos los gates estén ✔ o solo queden ítems de "Necesita a Israel"; entonces escribir el reporte final "Ready / Not ready" con evidencia.

Límites: no tocar el puerto 8011 ni producción; no escribir en el GHL real sin autorización explícita nueva; no mergear PRs; no leer `.env` salvo el uso de solo-lectura de las dos variables GHL ya autorizado y sin imprimirlas.

## Necesita a Israel
- **Producto — rotación del realtor Preferido (`siguiente_realtor`):** ¿los slots de pago deben ir ANTES que el slot gratis de la casa? (El PR 6 cerrado, rama `gate/g2-leads-llegan-al-cliente`, lo implementaba con `modo=solo_pago` + tests; el PR 7 solo lo hace en el asignador de intakes.) Mientras no decidas, un comprador puede ver al realtor gratis aunque haya uno que paga.
- G4: razón social, NIT, domicilio y teléfono de la política de privacidad (placeholders «POR COMPLETAR»); T&C de slots/zonas; reembolsos; DIAN/IVA.
- Precio oficial (USD vs COP; Barrio 375 / Comuna 2.990 o 4.990).
- Propietario: ¿existe el producto "Listing Destacado" (antes $1.000 USD, sin cobro construido) o se retira de /vender definitivamente? Modelo de precio y qué incluye (Ken/ClickUp).
- Negocio local: ¿Featured es USD 99/mes (DB y ahora la página) o 199 + 200/mes (lo que prometía la página)? Y modelo de cobro/destacado/vencimiento.
- Razón social, NIT, domicilio y texto legal; reembolsos; facturación DIAN.
- Conectar ClickUp (marcar hechos / crear tareas).
- Pegar los prompts de GHL y avisar.

## ClickUp: pendientes oficiales (lista pegada por Israel el 2026-12-04; ClickUp manda sobre este archivo)

**BLOQUEADOR #1 (decisión de Israel): modelo de precio del realtor — slots, tiers ABC o subasta.** Precios, checkout y pagos Colombia (G1) esperan esa decisión. Hasta que la tome, el loop NO construye checkout ni cambia precios; avanza con lo demás.

Cubierto por los gates G1–G12: pago/checkout 501, precio oficial y limpieza de precios duplicados en GHL, PSE/Nequi/DIAN, webhook GHL→sitio, WhatsApp leads, calendarios, `agent_status` + regla de display, campos de embajador, inglés en GHL (traducir últimos textos, desplegar, renombrar tags), Habeas Data en embajador/afiliado/pasantías/newsletter, "POR COMPLETAR" de la política.

**Ítems de ClickUp que los gates NO cubrían (agregados):**
- [ ] Paquetes de precio para propietarios que publican su propia propiedad (Ken) — define si existe "Listing Destacado".
- [ ] Notificar al cliente cuando se crea su listing y definir la distribución de listings (Israel) — cruza G9/G2.
- [ ] Ruteo de leads de listings scrapeados al realtor del barrio: verificar (nunca se probó).
- [ ] Vistas de listings y de agentes por estado de agente (GHL/sitio).
- [ ] Revisar los custom fields de GHL, incluida la razón por la que las preguntas de la encuesta en español están ahí (Ken, Israel).
- [ ] Política de contenido scrapeado (resumen + link a la fuente): verificar y redactar.
- [ ] Certificación: curso, badge en la página del realtor y membresía.
- [ ] Flujo de registro de agente (Israel) — cruza G3.
- [ ] Guía Postman para Edward; QA de la lista de bugs del 13 oct; escaneo de seguridad profundo del sitio (Israel).

**Fuera del alcance de lanzamiento (no trabajar):** decisión de la ruta de la app, fix del App Store, community manager de GHL, canal de YouTube y cuentas sociales de comuna, notas de Vertiex, página de certificaciones profesionales.

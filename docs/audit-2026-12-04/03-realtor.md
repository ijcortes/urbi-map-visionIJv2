# Auditoría 03 — Recorrido Realtor / Agencia (2026-12-04)

Rama `feat/realtor-preferido-integrado`, DB local `social` (alembic 0136), API en proceso (ASGI) y puerto 8012. Datos de prueba `AUDIT-*` creados y **borrados al final** (verificado: 0 agentes/usuarios `audit`, slots activos 271 = estado original; se re-sembraron los gratis de barrios 2 y 3 que las pruebas reemplazaron). No se tocó código fuente, ni 8011, ni .env, ni producción.

Hallazgos ya conocidos en docs previos (no repetidos salvo "sigue vigente"): webhook Stripe, GHL sin HMAC, precios EJEMPLO, cobro sin slot/reembolso, recurrencia vs `meses`, un solo modelo de ingresos, legal/DIAN.

## 1. Journey: paso | qué probé | resultado | evidencia

| # | Paso | Qué probé | Res. | Evidencia |
|---|---|---|---|---|
| 1 | `/agentes` directorio | GET `/listings/agentes` como anónimo | ⚠ | 200, solo `activo` (pendientes/rechazados no salen). Expone **email** de cada agente en el JSON (el perfil dice "email nunca se expone", el directorio sí lo devuelve: campos `id,slug,nombre,foto_url,telefono,email,zonas...`). Una fila `sponsorship` con `zona_codigo` no numérico rompe el SQL (`zona_codigo::int`) y puede tumbar el directorio completo (ver B6). |
| 2 | `/agentes/registro` | register + login + `POST /suscripciones/agente/registro` (3 usuarios) | ✔/⚠ | Crea `agent` en `pendiente`, exige email verificado. Sin licencia, cédula, agencia ni RNT: el admin aprueba "a ciegas" (cola solo trae email/nombre/teléfono). Nombre/teléfono sin límite de largo. |
| 3 | Aprobación admin | cola, aprobar con password mala (403), aprobar (200), aprobar 2ª vez (409), rechazar | ✔ | Re-auth con password funciona; auditoría escrita; realtor normal recibe 403 en `/admin/*`. |
| 3b | Rechazo | rechazado re-registra; admin "reconsidera"; rechazado intenta comprar | ✘ | Re-registro devuelve 200 `estado:'rechazado'` sin avisar nada (no re-notifica); aprobar solo desde `pendiente` → 409; no existe endpoint de reconsiderar ni de reactivar un `inactivo`. El email de rechazo manda a `/agentes/registro`, que es callejón sin salida. Checkout bloqueado 403 (✔). |
| 4 | `/realtor/dashboard` | agenda, pool, desempeño con agente activo | ✔ | 200 en agenda/pool/desempeño (14 claves incl. `standing`, `zonas`). |
| 5 | Planes (`/planes`, featured-realtor, hot-spot) | `checkout` slot y zona con agente pendiente/activo | ⚠ | Pendiente y rechazado: 403 ✔. Activo: modo `simulado` con total `750.0` **sin moneda** (ver B3). Plan `agente` con USD→Stripe; COP→"contacta a nuestro equipo" (cobro manual). |
| 6 | Compra de slot Preferido | `confirmar-simulado` x2; barrio 4 | ⚠ | 1ª asigna pos 2; 2ª (sin `pago_ref`) **extiende otros 30 días sin ledger** (fecha_fin = +60 d con 2 "pagos"). Solo existe con `ENABLE_SIMULATED_PAYMENTS=1`. |
| 7 | Compra de zona exclusiva (sponsorship) | 3 agencias concurrentes misma zona | ✔ | Advisory lock funciona: 1 gana, 2 `ZonaOcupadaError`, 1 sola fila. |
| 8 | Pago duplicado (slots) | mismo `pago_ref` secuencial y 5 concurrentes | ✔ | 1 `asignado` + 4 `duplicado`; ledger atómico OK. |
| 8b | Pago duplicado (zona exclusiva) | reenviar `procesar_pago_zona` | ✘ | `fecha_fin` pasó de 2027-01-03 a 2027-02-02: cada reenvío extiende otros 30 días (sin `pago_ref`). Sigue vigente (P0 #2 del 21-nov). |
| 9 | Zona llena / competencia por slot | zona con 3 pagos + 1 gratis, luego 2 pagadores concurrentes | ✔/⚠ | 4º pagador reemplaza al gratis (✔); 5º y 6º → `SlotError`, ledger **revertido** (permite reintento) pero el dinero ya está cobrado en Stripe: el sistema solo loguea (ya conocido). |
| 10 | Pago a medias | `SlotError` dentro de la transacción tras insertar ledger | ✔ | Rollback correcto, sin fila fantasma en `realtor_preferido_pago`. |
| 11 | Agente suspendido con slot | suspender/inactivar y luego cobrar a otro o renovar | ✘ | `UniqueViolationError uq_realtor_preferido_pos` → **500 tras cobrar** (B1). |
| 12 | Vencimiento | `fecha_fin` en el pasado, `vencer_slots`, `sincronizar_tier` | ✔ | Slot deja de listarse por fecha aunque el estado siga `activo`; el cron lo marca `vencido`. Renovar un vencido crea slot nuevo (pos puede cambiar). |
| 13 | Rotación | 8 llamadas a `siguiente_realtor` con 4 slots | ✔ | 2 exposiciones por realtor, exacto. |
| 14 | Recibir leads (intake→asignador) | intake en barrio con sponsorship activa **y** slot gratis de la casa | ✘ | Va al realtor de la casa (gratis), no al que paga la zona exclusiva (B2). Sin slots → cae a sponsorship y asigna (✔). |
| 15 | Leads de comprador (visitas) | visita sobre listing de zona con sponsor + slots | ⚠ | Con sponsor → va al sponsor (orden opuesto al intake: inconsistente). Sin sponsor ni `agent_id` en body → `agent_id NULL`, solo email al buzón (SMTP vacío: no sale). Con `agent_id` en el body se honra cualquier agente con slot **de cualquier zona** (B4). |
| 16 | Permisos entre agencias | `PATCH /realtor/visitas/{id}` por la agencia sponsor sobre visita de otro agente | ✘ | 200: la agencia sponsor canceló una visita asignada a un Preferido de otra agencia (B5). Un agente ajeno sin relación sí recibe 404 (✔). |
| 17 | Seguimiento de visitas (cron) | visitas pendientes con 30 h | ✔/⚠ | `recordar` 12 h y `reasignar` 24 h funcionan e idempotentes; agencia de un solo miembro → **escala a `rentalinquiries@`** (correcto pero el realtor pierde el lead sin reasignar a otro Preferido de la zona). |
| 18 | Publicar listings | cubierto por tests previos (intake/aceptar) | ⚠ | 7 tests `require_db` fallan por fixture roto (ver §3), no por el producto; el flujo no se pudo reverificar por HTTP aquí. |
| 19 | Reporte mensual | `enviar_reportes` + `run_realtor_reporte_mensual --dry-run` | ⚠ | Idempotente OK; pero hay **dos crons distintos** el día 1 (13:00 `realtor_reporte_mensual`, 14:00 `reporte_mensual`): un Preferido con actividad recibe 2 emails. El de slots no es idempotente y manda "0 clics / 0 visitas" al realtor de la casa y a quien no tuvo nada (dry-run: 6 envíos, todos 0); el idempotente manda 0 a quien no tuvo actividad (10 sin_actividad): el comprador de slot sin tráfico **no recibe nada** justo cuando más riesgo de churn tiene. |
| 20 | `/conectar-agente` | revisado en código (`listings_propios` `/agentes-para-contactar`, `/solicitudes`) | ⚠ | No ejecutado end-to-end (requiere listing propio + owner); sin hallazgo nuevo. |
| 21 | Perfil público `/agentes/$id` | GET `/listings/agentes/{id}` con agente activo | ✘ | **500**: `UndefinedColumnError: column a.verificado does not exist`. Ninguna migración agrega `agent.verificado` (solo `agentes` legacy). Perfil roto para todos los agentes en esta rama/DB (B1-bis). |
| 22 | Churn/renovación/vencimiento | aviso 5 días (`por_vencer`), vencer, tier | ⚠ | Aviso por email existe; no hay gracia, no hay pausa si el agente es suspendido (se sigue "consumiendo" el slot pagado), no hay reembolso/prorrata, no hay recordatorio post-vencimiento. |

## 2. Bugs y riesgos por severidad

### CRÍTICO (dinero / ingresos)

**B1. Pago aprobado → 500 si algún agente inactivo ocupa una posición.**
`slots_activos` filtra `agent.estado='activo'`, así que el slot de un agente suspendido/inactivo "libera" su posición en el cálculo, pero el slot sigue `activo` y el índice único `uq_realtor_preferido_pos` lo cuenta. `asignar_slot` elige esa posición y revienta con `UniqueViolationError` (no es `SlotError`, el webhook devuelve 500 y el cliente ya pagó). También rompe **renovaciones** de pagadores legítimos.
Repro: agentes A..D llenan barrio 2 (pos 1-4); `UPDATE agent SET estado='inactivo'` a uno (pos 3); expira otro (pos 4) y ese pagador renueva → `duplicate key ... (barrio, 2, 3)`. Hecho en simulación (S4/S7).
Arreglo sugerido: al suspender, cancelar/pausar sus slots (o no filtrar por estado en `ocupadas`), y capturar `UniqueViolationError` como `SlotError`.

**B2. La zona exclusiva (sponsorship, USD ~$200-1000/mes) pierde todos los leads frente al slot gratis de la casa.**
`asignar_intake` rutea primero por slots (`siguiente_realtor` incluye `tipo='gratis'`); `seed_gratis` deja **todos** los barrios con un slot gratis → el paso "patrocinadores vigentes" nunca se alcanza. Repro: barrio 3 con sponsorship activa + slot gratis → el intake se asignó al realtor de la casa (`via: realtor_preferido`) y no a quien pagaba. Además el asignador solo mira `zona_nivel='barrio'`: un sponsorship de **comuna** (el tier más caro) nunca recibe intakes; y los slots de comuna tampoco enrutan intakes (solo se muestran).
Las visitas hacen lo contrario (sponsorship primero), así que el mismo producto reparte distinto según el tipo de lead.

**B3. Moneda mezclada sin moneda.** `realtor_preferido_precio` tiene filas USD (1500, 750, 4995...) y COP de ejemplo (280000, 120000, 600000). `/precios`, `/zona`, `checkout` y el slot guardado devuelven/almacenan `precio_mensual` **sin `moneda`** (verificado: slot guardó `750` sin unidad). Un barrio nivel B/D se cobraría 280.000 "USD" si el link de GHL usa el número tal cual. Sigue vigente y es más grave que "precios de ejemplo": está mezclado en la misma tabla.

**B4. Doble extensión de zona exclusiva** (`procesar_pago_zona` sin `pago_ref`/ledger): cada reenvío del webhook regala 30 días × meses. Confirmado (ver 8b). Y `zonas/checkout` con pasarela configurada devuelve 501 (la compra real de zona no existe); solo admin manual.

### ALTO

**B5. Permisos entre agencias en visitas.** `PATCH /realtor/visitas/{id}` autoriza a cualquier miembro de la agencia con sponsorship sobre la zona del listing, aunque la visita esté asignada a otro agente (p. ej. un Preferido de otra agencia). Repro: AUDIT Dos (sponsor del barrio 50) canceló la visita de AUDIT Uno → 200. Además no hay máquina de estados: Uno la volvió a `confirmada` después de `cancelada`.

**B6. Códigos de zona sin validar en el camino de sponsorship.** `zonas/checkout` y `admin_agentes /zonas` aceptan cualquier `zona_codigo` (probé `ZZZ-999`, quedó una sponsorship activa). Consecuencias: cobro de zonas inexistentes; y `_AGENTES_DIRECTORIO_SQL`/`_AGENTE_PERFIL_ZONAS_SQL` hacen `zona_codigo::int` → una sola fila basura puede romper el directorio público y los perfiles. En slots, `validar_zona` de comuna acepta `1..999` (comuna `99` se vendió "asignado").

**B7. Perfil público roto (`agent.verificado` no existe).** 500 en `/agentes/$id` para todos. El perfil además muestra "zonas" solo desde `sponsorship`, no desde slots: quien compra Preferido no ve su compra reflejada en su perfil (tampoco hay badge Preferido en el perfil).

**B8. Agente que pasa a `inactivo` sigue cobrando/ocupando.** Suspender no cancela ni pausa slots ni sponsorships; el slot pagado queda sin mostrarse (filtrado) pero el plazo corre y no hay reembolso/extensión. Tampoco hay `reactivar`.

### MEDIO

**B9. Hijack/steering de leads por `agent_id` del cliente (visitas).** Se honra el `agent_id` del body si ese agente tiene *cualquier* slot vigente (incluso en otra zona o gratis); no se valida que el slot sea de la zona del listing ni que el agente fue el mostrado. Un script puede inyectar leads (falsos) a un agente específico o inflar métricas del Preferido.

**B10. `/realtor-preferido/siguiente` público avanza el puntero** (escritura por request, 120/min por IP): un bot puede "quemar" turnos y sesgar la rotación contra un realtor.

**B11. Email de agentes en el directorio público** (`email` en `AgenteDirectorio`): contradice la política declarada del perfil, expone el correo del realtor a scraping/spam.

**B12. Dos reportes mensuales** (dup de emails, uno no idempotente, ver fila 19) y el comprador de slot sin actividad no recibe nada → ROI invisible justo cuando hay riesgo de cancelar. Los reportes no cuentan impresiones del slot (solo listings propios y `agent_contact_click`).

**B13. Registro sin verificación documental ni límites**; rechazo definitivo e irreversible; sin notificación al re-intentar.

**B14. Local/ambiente:** `analytics.zonas_nivel_precio` ausente → `zonas/checkout` y `get_nivel_zona` (sponsorship) lanzan `UndefinedTable` (500), mientras `nivel_zona` de slots lo captura. Si dbt falla/prod sin la tabla, la compra de zona se cae y la de slots sigue con nivel C silencioso (cobra el precio más barato sin avisar).

### BAJO

- `delegar_visita` solo funciona para `listing.agency_id`; leads ruteados por zona (scraped) no se pueden delegar (404).
- Renovar un slot vencido puede cambiar la posición (rotación y orden de exposición).
- Escalamiento a buzón interno cuando la agencia es de un solo miembro: nadie más de la zona recibe el lead.
- `pago_ref` del slot se sobrescribe en cada renovación (la trazabilidad solo vive en el ledger).

## 3. Resultados de tests

- Los 5 archivos pedidos (`test_realtor_preferido`, `test_sponsorship_service`, `test_pago_idempotencia`, `test_asignador_service`, `test_intake_service`): **56 passed**, pero con `-m require_db` salen *56 deselected*: **ninguno usa DB real** (conexión simulada, 0,08 s). Con `pytest.ini` (`addopts -m "not require_db"`) hay que pasar `-o addopts=""`. Conclusión: el gate "DEV primero" no está cubierto por estos tests; mis simulaciones (§1) son las primeras pruebas de concurrencia reales.
- Complementarios sin DB: `test_reporte_mensual_service`, `test_visita_followup_service`, `test_realtor_incentivos`: **19 passed**.
- `require_db` reales (`test_intake_endpoint_integration`, `test_intake_aceptar_dd_integration`, `test_agent_review`, `test_aplicar_visitas_hardening`): **3 passed, 7 failed**. Causa común: el helper de registro de los tests no envía `habeas_data=true` (ahora obligatorio) → `register` 422 → `login` 401. Fallos de fixture, no del producto; pero dejan sin red de seguridad el flujo intake/aceptar/due-diligence.
- Simulaciones propias (scripts en scratchpad, no versionados): competencia de slots, pago duplicado concurrente, pago a medias, vencimiento, sponsorship concurrente, asignador, follow-up, reportes. Recomendado graduarlas a tests `require_db`.
- Nota de ambiente: la DB se refrescó a mitad de auditoría (otros datos); por eso el resultado del recorrido HTTP se repitió con usuarios `audit-http*` nuevos. Los usuarios dev (`realtor.dev`, `realtor2.dev`) no fueron necesarios: la competencia entre dos agencias se probó con agentes AUDIT.

## 4. LO QUE NO ESTAMOS CONSIDERANDO

| # | Idea concreta | Por qué importa | Esfuerzo |
|---|---|---|---|
| 1 | **Panel de ROI del slot**: impresiones del slot (veces mostrado en rotación), clics en "Contactar", visitas, costo por lead vs lo que paga. Hoy `siguiente` ni registra impresión. | Es lo que evita el churn; el reporte actual ignora el slot. | M |
| 2 | **Onboarding guiado post-aprobación**: checklist (foto, bio, licencia, zona, primer listing, WhatsApp verificado) con perfil "completo al X %" y bloqueo de compra hasta mínimos. | Perfil Preferido vacío = clic desperdiciado. | M |
| 3 | **Verificación de identidad/licencia** (RNT/Fedelonjas, cédula, certificado de existencia de la agencia) + badge "verificado" real (la columna `verificado` ni existe). | Confianza del comprador; el admin hoy aprueba a ciegas. | M |
| 4 | **CRM mínimo**: notas, etiquetas, próximo contacto, pipeline por lead y recordatorios en el dashboard (hoy solo estado visita). | Retención del realtor; evita que migre a su Excel/WhatsApp. | L |
| 5 | **WhatsApp como canal de leads**: aviso instantáneo con botón "aceptar/llamar" (Business API) en vez de email; respuesta desde WhatsApp actualiza el estado. | El SLA de 12/24 h es lento para leads inmobiliarios; los emails SMTP están vacíos. | M |
| 6 | **SLA visible y consecuencias**: tiempo a primer contacto por lead, penalización en rotación (la decisión del 20-nov dijo "sin regla de tiempo" pero el follow-up ya la usa), y reasignación al siguiente Preferido de la zona en vez de al buzón. | Calidad del lead = valor para el comprador. | M |
| 7 | **Reputación**: reseñas verificadas solo de compradores con visita `realizada`, respuesta pública del realtor, moderación. | Reseñas de cuentas libres hoy; clave del perfil estilo Zillow. | M |
| 8 | **Política de reembolsos y créditos**: prorrata si se suspende al agente, crédito automático cuando se cobra sin cupo (409/404), `payment_status` por slot visible al realtor. | Dinero cobrado sin slot hoy solo se loguea. | M |
| 9 | **Varios agentes por agencia**: slots a nombre de la agencia con reparto interno (round-robin/carga/horario), asientos, rol de recepcionista; hoy el lead cae solo al `owner` y la agencia de un miembro escala a buzón. | Las agencias grandes (El Poblado/Laureles) son el ingreso principal. | L |
| 10 | **Unificar los dos productos (sponsorship exclusiva vs slots 4/8)** en una sola tabla/regla de ruteo con precedencia explícita, y definir qué compra quién (paquete: slot + lead preferente por barrio/comuna). | B2 existe porque hay dos fuentes de verdad; el asignador y visitas ordenan distinto. | L |
| 11 | **Suscripción real** (cada cobro = +30 d, `invoice.payment_failed` → gracia 7 d → vence) con autorrenovación y tarjeta guardada; link de "gestionar suscripción". | Hoy es pago por N meses manual; la renovación depende de un email de aviso. | L |
| 12 | **Subasta/lista de espera por zona llena**: cola con prioridad, aviso cuando se libera un cupo, y precio dinámico por demanda real (leads/mes por barrio) en vez de niveles A-D fijos. | Monetiza la escasez; hoy un 5º interesado solo ve "sin slots". | M |
| 13 | **Facturación y datos fiscales del realtor** (NIT, razón social, factura DIAN al pagar) en el perfil y en el webhook. | Bloqueante legal para cobrar a agencias. | M |

# 05 - Comunidad y crecimiento (embajador, afiliado, pasante, autor, suscriptor, SEO)

Fecha 2026-12-04. API local :8012, web :8082, DB local. Datos `AUDIT-` creados y borrados (verificado: 0 filas residuales mías).
Leyenda: ✔ ok, ✘ roto/falta, ⚠ parcial.

## Estado vs auditoría 2026-11-21 (confirmación)
- `/aplicar` (afiliados/embajadores/pasantías): YA TIENE rate limit 5/min, `EmailStr`, dedup 24 h. Esa línea de la auditoría quedó obsoleta (probado: 7 POST seguidos -> 200,200,200,429...).
- Sigue igual: "comisión automática" de embajadores/afiliados no existe (ver abajo). `_upsert_referidor_from_ghl` sigue en `NotImplementedError` (ghl_webhook.py:299).

## 1) Journey por persona

### Embajador de barrio (/embajador)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| Aplicar | POST /embajadores/aplicar válido | ✔ | 200, fila en `aplicacion_referidor` |
| Email inválido | "nope" | ✔ | 422 |
| Duplicado 24 h | mismo email en mayúsculas | ✔ | devuelve mismo id |
| barrio_id inexistente | 99999999 | ✘ | 500 genérico (FK sin validar; debe ser 422) |
| Consentimiento habeas data | revisé form `embajador.tsx` | ✘ | 0 checkbox/aviso de privacidad (a diferencia de /suscribirse) |
| Aprobación | busqué endpoint admin | ✘ | no existe en admin.py; `estado` queda NULL para siempre |
| Código / asignación a barrio | grep | ✘ | tabla `embajadores` existe, nadie la llena desde la aplicación |
| Página /barrio/$slug muestra embajador | `barrio-page` | ⚠ | responde `embajador:null` (solo sale si admin lo carga a mano) |
| Comisión | `referidos` (0 filas) | ✘ | landing promete 50 % 1er mes + 15 % recurrente + 5 % override; nada lo calcula |

### Afiliado / referidor (/afiliado)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| Aplicar | POST con `canal="<script>..."` | ✔/⚠ | 200; guarda el string crudo (React escapa, pero GHL/email/admin podrían renderizarlo) |
| Mensaje | "te enviamos tu código en 24 h" | ✘ | no hay generador de código ni email: promesa falsa |
| Aprobación | admin | ✘ | sin endpoint ni UI; solo GHL manual (y el webhook de vuelta no está implementado) |
| Atribución | grep `?ref=`, cookies, `referidor_codigo` | ✘ | nada en src/ ni api/; solo comentarios en ghl_client.py:964 |
| Comisión | tabla `referidos` | ✘ | 0 filas, ningún writer; webhook Stripe no consulta referidos |
| Términos | landing 04 dice 50 %+10 %; landing 03 dice 50 %+15 %+5 % | ⚠ | dos esquemas distintos, sin T&C ni contrato |

### Pasante EAFIT (/pasantias)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| Aplicar | POST válido | ✔ | 200, `aplicaciones_pasantia` |
| Validación ruta | Literal media/growth/bizdev | ✔ | 422 fuera de enum |
| Revisión / estado | admin | ✘ | sin endpoint; solo GHL (best-effort con tag "pasante") |
| Habeas data (datos de estudiantes) | form | ✘ | sin consentimiento; recoge teléfono y programa |
| Respuesta al candidato | email de acuse | ✘ | solo mensaje en pantalla; SMTP no confirma nada |

### Autor de comunidad (/blog + comunidad_posts + moderación)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| Enviar post | POST /comunidad/posts | ✔ | 201 estado `pendiente`; GET público solo muestra `aprobado` |
| XSS en título/cuerpo | `<img onerror>`, `<script>` | ⚠ | se guarda crudo y sale crudo por API; front sin `dangerouslySetInnerHTML` (React escapa) -> OK hoy, riesgo si se reusa en email/SSR/RSS |
| enlace_url `javascript:` | | ✔ | 422 |
| enlace_url `http://127.0.0.1:8011/admin` | | ⚠ | aceptado (require_safe_url no bloquea hosts privados/localhost); si un admin aprueba, el link va al blog |
| Email del autor | `no-es-email` | ✘ | 201; `autor_email` es `str` sin EmailStr: no hay forma de contactar ni notificar aprobación |
| barrio_id inexistente | 99999999 | ✘ | 500 |
| Rate limit | 5/min por IP | ⚠ | existe, pero es por proceso (memoria) y por IP: una botnet o 1 IP/12 s llena la cola |
| Moderación | admin lista pendientes/aprueba/rechaza/edita (admin.py:1255-1325) | ✔ | con audit log; aprobado aparece en GET |
| Notificar autor al aprobar/rechazar | | ✘ | no hay email; sin consentimiento de publicación/cesión de derechos |
| Dedup de spam | mismo título/cuerpo | ✘ | no hay dedup ni límite de pendientes por email |

### Suscriptor newsletter / alertas (/suscribirse)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| Alta sin habeas | `habeas_data:false` | ✔ | 422 |
| Alta con habeas | nombre+email | ⚠ | 200, crea `usuarios` con `newsletter_activo=false`, `habeas_data_aceptado=false`, `habeas_data_fecha NULL` (verificado en DB) |
| Doble opt-in | buscar email/endpoint de confirmación | ✘ | el alta queda "inactivo hasta que el titular confirme" pero NO existe mail de confirmación ni endpoint que active: nadie queda suscrito jamás |
| Envío del newsletter | grep cron/dbt/api | ✘ | no hay job que lo mande (promesa "cada viernes 9 AM") |
| Baja (unsubscribe) | grep | ✘ | sin token/link/endpoint; la política dice "link en cada email" |
| Cuenta existente | | ✔ | respuesta uniforme (anti-enumeración) y fill-only |
| WhatsApp consent | `consent_whatsapp:true` | ⚠ | guardado sin verificar el número |
| Alertas de precio | alertas.py | ⚠ | requiere login (no son para visitante); sin validar barrio_id/tipo_operacion (enum libre); sin job de envío visible; DELETE no devuelve 404 |
| Email inválido | "basura" | ✔ | 422 |

### Visitante SEO / orgánico (/barrio/$slug, /eventos/*, /blog)
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| /barrio/el-poblado | title/desc/canonical/OG | ✔ | `El Poblado · Medellín Social` + description; canonical vía `seo()` |
| /barrio OG | og:title/description por barrio | ⚠ | seo() los emite, pero el HTML crudo trae los genéricos del index (og:title "Where Smart Investors...") -> depende de render client-side |
| /eventos/$barrio_slug | head | ✘ | solo `title` ("Eventos en el poblado", minúscula): sin description, canonical, OG |
| /blog | head | ✔ | title+desc+canonical; pero listado se carga client-side (sin SSR) |
| sitemap | `server.mjs` SITEMAP_PATHS | ✘ | 21 rutas fijas + /listing/ids; 0 de ~300 barrios, 0 de /eventos/*, 0 posts. (en :8082 dev no se sirve sitemap/robots: solo prod `server.mjs`, no verificable local) |
| Structured data | grep JSON-LD | ✘ | no hay Event/LocalBusiness/Article/BreadcrumbList |
| hreflang | | ✘ | contenido ES/EN con `og:locale:alternate` pero sin hreflang |
| barrio-page vacía | cd_comuna=14 | ⚠ | `embajador:null, historias:[], realtors:[]` -> en DEV la página SEO sale pobre (thin content) |
| slug inválido | `?slug=zzz` | ⚠ | API pide cd_comuna/municipio, 422 con mensaje; front debería 404 con noindex |

### Solicitudes (/solicitudes) y política de privacidad
| Paso | Qué probé | Res | Evidencia |
|---|---|---|---|
| /solicitudes | revisión de código | ⚠ | no es de crecimiento: son solicitudes de propietarios (requiere auth, `listingsPropiosSolicitudes*`); sin prueba E2E |
| Política privacidad | texto | ⚠ | ES/EN completa (Ley 1581, Dec. 1377/1074) pero 7 marcadores `[... POR COMPLETAR]` (dirección, etc.); sin mención de RNBD |
| Derechos ARCO (consulta/supresión) | endpoint | ✘ | solo "escríbenos"; sin endpoint ni SLA de 10/15 días hábiles |

## 2) Bugs y riesgos por severidad

**ALTA**
1. Newsletter inoperante y legalmente incoherente: alta -> `newsletter_activo=false` sin confirmación ni envío ni baja. Repro: POST /usuario/suscribirse con habeas_data true; ver `usuarios`: activo=f, habeas=f. El usuario cree que se suscribió; no hay evidencia de consentimiento (Ley 1581 art. 9) y la política promete link de baja.
2. Programa referidor/embajador sin back-end: aplicar -> nada. Sin aprobación, código, atribución ni comisión (`referidos` 0 filas, sin writer). La UI promete "código en 24 h" y la landing cifras de comisión ($95k año 1). Riesgo reputacional/contractual con quien promocione.
3. Formularios /embajador, /afiliado, /pasantias, /blog (post) recogen datos personales (email, teléfono, programa universitario) sin autorización habeas data ni link a la política. Repro: grep `habeas|Consent` en esos 4 .tsx = 0.

**MEDIA**
4. `barrio_id` inexistente -> 500 en /embajadores/aplicar y /comunidad/posts (FK violada atrapada por `except Exception`). Repro: `barrio_id:99999999`. Debe ser 422.
5. `autor_email` de posts sin validar (acepta `no-es-email`) -> imposible contactar autor; cola de moderación contaminable.
6. Posts: sin dedup, sin tope de pendientes por email/IP, rate limit en memoria por worker. Spam moderado a 5/min/IP (7200/día).
7. `require_safe_url` acepta `http://127.0.0.1:8011/admin` (hosts privados/localhost) en `enlace_url`/`imagen_url`; solo es link, pero `imagen_url` se carga en el navegador de todos los lectores (tracking pixel/CSRF GET interno de lector).
8. `/aplicar` sin CAPTCHA: el dedup es por email, no por IP; con 5/min se rellena `aplicacion_referidor` con emails distintos y se dispara GHL por cada uno (coste/ruido).
9. Sin panel/endpoint para revisar aplicaciones (referidor, pasantía): estado NULL, el equipo depende de GHL (y su webhook de retorno es `NotImplementedError`).
10. SEO: sitemap sin barrios/eventos/posts; /eventos/* sin canonical/description/OG; OG del HTML crudo genérico; sin JSON-LD ni hreflang.
11. Política con placeholders "POR COMPLETAR" publicada.

**BAJA**
12. `canal`/`experiencia`/`motivacion`/`autor_nombre` se guardan sin sanitizar: hoy seguro (React), riesgo latente en emails GHL/admin/PDF.
13. Dos esquemas de comisión inconsistentes (50+15+5 vs 50+10) entre landings 03 y 04.
14. `alertas` DELETE sin 404, tipo_operacion/tipo_inmueble libres.
15. Título /eventos en minúscula derivado del slug ("el poblado").

## 3) LO QUE NO ESTAMOS CONSIDERANDO
| # | Idea concreta | Esf. |
|---|---|---|
| 1 | Cerrar el loop mínimo del referidor: al aprobar (admin) generar `codigo`, `/?ref=CODIGO` -> cookie 30 d -> guardarlo en `usuarios`/`suscripciones_negocio` -> fila en `referidos` al primer pago Stripe. Un solo camino alembic + webhook | M |
| 2 | Doble opt-in real del newsletter: email con token firmado (hash en DB), endpoint `/confirmar`, sellar `habeas_data_fecha/IP/versión`, link `/baja?t=` en cada envío (List-Unsubscribe header) | S-M |
| 3 | Cron semanal (viernes 9 AM, en Dockerfile.cron) que arma digest por barrio con eventos + posts aprobados + 3 listings; medir aperturas con pixel propio | M |
| 4 | SEO programático por barrio: sitemap con /barrio/$slug y /eventos/$slug (~300 URLs) + `lastmod`, JSON-LD (Place, Event, BreadcrumbList), hreflang es/en, prerender del `<head>` por barrio | M |
| 5 | Páginas "barrio x intención" ("arriendo en Laureles", "qué hacer en Envigado"): plantillas generadas desde datos de dbt (precio/m2, POIs, ICFES, ruido) con contenido único, no thin | L |
| 6 | Embajador como motor de contenido: al aprobar post -> email al autor con link compartible + OG card autogenerada; badge "Embajador de X" y ranking mensual por vistas | M |
| 7 | Loop de referidos para usuarios (no solo afiliados): "invita a un vecino" con código, recompensa no monetaria (destaque de post, deal) para evitar tema fiscal | S-M |
| 8 | Panel interno único "Aplicaciones" (embajador/afiliado/pasante/post): estados, SLA 48 h visible, plantillas de respuesta, exporta a GHL. Sustituye el `NotImplementedError` del webhook | M |
| 9 | Cumplimiento: casilla habeas data en los 4 formularios (reusar `ConsentFields`), completar política, inscribir RNBD si aplica, endpoint ARCO con contador de 10/15 días hábiles, registro de consentimientos | M |
| 10 | Antiabuso compartido: Turnstile/hCaptcha en los 4 POST públicos + rate limit en Postgres/Redis + honeypot + dedup por (IP,hash cuerpo); validar FK -> 422 | S |
| 11 | Contrato/T&C para embajadores, afiliados y pasantes (convenio EAFIT, horas, certificado) y unificar el esquema de comisión en una sola fuente (tabla `referidor_plan`) | M |
| 12 | Retención de autores: email "tu post fue publicado" + digest mensual de vistas/clics por post; reutiliza el reporte mensual de realtors (commit d1c4032) | S |

# LIMPIEZA — tanda 1: código muerto comprobado

Rama `cleanup/codigo-muerto`, base `gate/g11-comunidad` (cabeza de la pila, PR 14).
Método: vulture/pyflakes/knip + grep de referencias en api, src, scripts, scraping,
alembic, dbt, tests, qc, Dockerfiles, `.github`. Solo se borró lo con 0 referencias.

## Borrado (con la prueba)
| Qué | Prueba de que era muerto |
|---|---|
| `is_pro` (`api/dependencies.py`), `plan_gte` (`api/config/planes.py`) | 0 referencias en todo el repo (solo su definición) |
| `sanitize` (`scripts/generate_db_schema_docs.py`), `_extract_foto_from_page` (eventbrite), `bulk_insert` (`scraping/utils/db.py`), `parse_item_from_link_text` (`scripts/remates/scraper.py`) | 0 referencias |
| `GET /listings/socio-casadolcecasa` + `SocioListing` | 0 consumidores (src, admin_dist, tests, scripts); su único hook `useSocioListings` estaba huérfano |
| `BarrioChoiceModal`, `LandingMapHeader`, `Reveal`, `useHotspots`, `useSocioListings` | knip "unused file" + grep: 0 imports (solo se citan en comentarios/docs) |
| 21 componentes shadcn `src/components/ui/*` sin importadores | 0 imports (quedan button, carousel, skeleton, sonner) |
| Deps `@radix-ui/*` (15) y `vaul` | solo los importaban los componentes ui borrados; `react-slot` se conserva |
| Imports sin usar en scraping/* y `api/routers/listings.py` | pyflakes |

También: 3 `\d` sin escapar en SQL de `listings.py` (SyntaxWarning de Python; valor idéntico, ahora `\\d`)
y el test `test_mi_negocio_model_rejects_markup_and_bad_urls`, que ya fallaba en la cabeza de la pila
(G8 restringió categorías y el test usaba `cafe`/`c`; ahora usa `cafes`).

### Nota: endpoint público `GET /listings/socio-casadolcecasa`
Comprobado antes de borrarlo: la ruta no aparece en `src/` (el hook `useSocioListings` no tenía importadores), `scripts/`, `scraping/`, `qc/`, `tests/`, `.github/`, `server.mjs`, Dockerfiles/crontab, dbt, `docs/*.html` ni en `docs/*.md`; tampoco en el `api/admin_dist` compilado. GHL solo recibe llamadas de la API, no la invoca. La tabla `raw.listings_casadolcecasa` y su loader/cache/link-review NO se tocaron. Si aparece un consumidor externo: restituir el bloque con `git show f0120d3^:api/routers/listings.py`.

## Hallazgos del reporte consolidado que ya no aplican
- `except Exception` que traga errores: escaneo AST de `api/` → 0 handlers sin log/raise (todos registran o relanzan).
- `<img>` sin `alt`: 0 en `src/`.

## A decidir por Israel (no se borró)
- `airflow/`: ninguna ruta de código lo usa y está en `Dockerfile.dockerignore`, pero sus DAGs `scrape_tiendas`, `trafico_campana` e `ingest_*` pueden no tener equivalente en cron; `Dockerfile.cron` dice que son para correr local.
- `api/services/realtor_slot_order.py`: sin importadores en runtime, documentado como "construido+probado" (docs/FLUJO_REALTOR.md §6.2); ¿se integra o se borra?
- Endpoints sin consumidor visible en el repo pero con uso externo posible: `GET /realtor/contactos-mensuales` (base del reporte mensual), `GET /business/hotspots` y `/business/planes` (producto negocio local), `favoritos/listings*`, `GET /cuestionario`, webhooks y `/ghl/*`.
- Modelos ORM `api/models/moderacion.py` y `due_diligence.py`: sin importadores de runtime pero alembic los usa como metadata.
- `@phosphor-icons/react` y `@tanstack/router-plugin`: knip los marca sin uso; el primero lo usa el codegen `scripts/codegen/gen_icons.mjs`.
- `scripts/codegen/gen_icons.mjs`, `scripts/optimize_public_data.mjs`: one-shots sin referencia.
- Exports sin uso (29, lista de knip), p. ej. en `src/config/mapColors.ts`, `src/lib/icons.tsx`: limpieza de bajo valor, pendiente.

## No hecho (próximas tandas, requieren medición en DEV)
Índice/columna para `md5(url)::bit(32)::int`, 4 conexiones por request en `get_all_listings`, cache `/viewport` y `/barrios`,
code-splitting de mapbox/recharts/i18n-phrases, partir componentes gigantes, dos tablas `agentes`/`agent`.

## Verificación (esta tanda)
pytest: 314 pasan, 4 skipped. Build OK. Lint y vitest: ver resultado del PR.

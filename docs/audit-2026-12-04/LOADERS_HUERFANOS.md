# Loaders sin camino reproducible (G5, del reporte 06 §2)

Estado tras G12 (guardas) y G5. «Cron» = línea en `Dockerfile.cron`. Los demás scripts de `scripts/` son exploración/one-shot hasta graduarse (CLAUDE.md).

| Script / tabla | Falta | Decisión necesaria |
|---|---|---|
| `load_estratos_pot` → `raw.pot_usos_medellin`, `raw.estratos_manzana` | geojson POT no versionado; sin tabla en alembic | ¿Dónde se guarda el geojson (bucket R2)? Con eso: cron mensual o migración. La app ya no falla sin estas tablas (guarda en `cache.py`, G12). |
| `load_catastro_medellin[_vigente]` | CSV gitignored | Ídem: fuente en bucket + cron trimestral |
| `raw.indices_precio_vivienda`, `ipvn_dane`, `ipvu_banrep` | ningún script las crea | Origen desconocido: ¿hay que escribir un loader DANE/BanRep? |
| `load_seguridad_otros_municipios` | no agendado | Agendar mensual junto a `seguridad_mensual` |
| `fetch_airbnb_otros_municipios`, `fetch_airbnb_str_ids` | no agendados (decisión documentada) | Confirmar si se mantienen fuera |
| `load_traffic_here`, `load_routing_here`, `trafico_muestrear` | requieren `HERE_API_KEY` | ¿Se paga HERE? |
| `load_compraventas_orips`, `load_casadolcecasa`, `compute_uso_suelo_barrio` | no agendados | Agendar o retirar |

Cubierto por G5: backups/restauración, timeout de jobs, CI de DB vacía + crontab.

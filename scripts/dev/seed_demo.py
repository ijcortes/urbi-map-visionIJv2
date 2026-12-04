"""Entorno DEV local para auditorías: SOLO DB local (localhost). Idempotente.
Crea tablas stub que en prod carga un script manual (pot/estratos), siembra
listings sintéticos (fuente='dev-seed') y usuarios de prueba por persona.
Uso: DATABASE_URL=postgresql://...@localhost:5433/social python scripts/dev/seed_demo.py
"""
import os
import random
import sys

import bcrypt
import psycopg2

url = os.environ["DATABASE_URL"]
host = url.split("@")[-1].split("/")[0]
if not (host.startswith("localhost") or host.startswith("127.0.0.1")):
    sys.exit(f"ABORT: solo corre contra DB local (host={host})")

PASSWORD = "Audit-Dev-2026!"  # solo DEV local
USERS = [  # email, rol, nombre
    ("comprador.dev@example.com", "usuario", "Comprador Dev"),
    ("extranjero.dev@example.com", "usuario", "Foreign Buyer Dev"),
    ("propietario.dev@example.com", "usuario", "Propietario Dev"),
    ("negocio.dev@example.com", "usuario", "Negocio Dev"),
    ("realtor.dev@example.com", "usuario", "Realtor Dev"),
    ("realtor2.dev@example.com", "usuario", "Realtor Rival Dev"),
    ("admin.dev@example.com", "admin", "Admin Dev"),
]
con = psycopg2.connect(url)
cur = con.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS raw.pot_usos_medellin (id bigserial PRIMARY KEY, areagraluso text, geometry geometry(MultiPolygon,4326));
CREATE TABLE IF NOT EXISTS raw.estratos_manzana (id bigserial PRIMARY KEY, estrato int, geometry geometry(MultiPolygon,4326));
""")

cur.execute("""SELECT id, nombre, ST_Y(ST_PointOnSurface(geometry)), ST_X(ST_PointOnSurface(geometry))
               FROM raw.barrios WHERE ciudad_id=1 AND municipio ILIKE 'MEDELLIN' ORDER BY id LIMIT 60""")
barrios = cur.fetchall()
random.seed(42)
cur.execute("DELETE FROM raw.listings_fincaraiz WHERE fuente='dev-seed'")
tipos = ["apartamento", "casa", "apartaestudio", "local"]
for i in range(300):
    bid, nom, lat, lon = random.choice(barrios)
    op = random.choice(["venta", "arriendo", "arriendo"])
    area = random.choice([35, 48, 62, 85, 110, 160])
    pm2 = random.randint(4_000_000, 9_000_000) if op == "venta" else random.randint(35_000, 80_000)
    precio = int(area * pm2)
    la, lo = lat + random.uniform(-.002, .002), lon + random.uniform(-.002, .002)
    cur.execute(
        """INSERT INTO raw.listings_fincaraiz
      (fuente,tipo_operacion,tipo_inmueble,precio,area_m2,habitaciones,banos,direccion_raw,barrio_raw,url,
       fecha_scraping,activo,barrio_id,geom,lat,lon,municipio_raw,url_activa,fecha_primera_vez,fotos,moneda)
      VALUES ('dev-seed',%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),true,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,'MEDELLIN',true,now(),%s,'COP')""",
        (op, random.choice(tipos), precio, area, random.randint(1, 4), random.randint(1, 3),
         f"Cra {random.randint(1, 80)} #{random.randint(1, 99)}-{random.randint(1, 99)}", nom,
         f"https://dev-seed.invalid/listing/{i}", bid, lo, la, la, lo,
         ["https://picsum.photos/seed/%d/800/600" % i]),
    )

h = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt()).decode()
cur.execute("select column_name from information_schema.columns where table_name='usuarios'")
cols = {c for (c,) in cur.fetchall()}
for email, rol, nombre in USERS:
    cur.execute("SELECT 1 FROM usuarios WHERE email=%s", (email,))
    if cur.fetchone():
        continue
    fields = {"email": email, "password_hash": h, "rol": rol, "email_verificado": True, "nombre": nombre}
    fields = {k: v for k, v in fields.items() if k in cols}
    cur.execute(f"INSERT INTO usuarios ({','.join(fields)}) VALUES ({','.join(['%s'] * len(fields))})",
                list(fields.values()))
con.commit()
cur.execute("select count(*) from raw.listings_fincaraiz where fuente='dev-seed'")
print("raw seed listings:", cur.fetchone()[0])
print("usuarios dev listos; password en el script (solo DEV local)")

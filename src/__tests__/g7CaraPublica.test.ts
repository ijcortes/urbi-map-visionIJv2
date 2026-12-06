import { describe, it, expect } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { BARRIOS } from "@/components/comunidad/BarrioContext";
import { diasLabel } from "@/components/MLSPanel";
import { listingLd, placeLd, organizationLd } from "@/lib/seo";

const root = join(__dirname, "..", "..");
const read = (p: string) => readFileSync(join(root, p), "utf8");

describe("G7 cara pública", () => {
  it("sitemap incluye /barrio y /eventos de cada barrio de BARRIOS (sin 'todos')", () => {
    const server = read("server.mjs");
    const arr = server.match(/const BARRIO_SLUGS = \[([\s\S]*?)\];/)![1];
    const slugs = [...arr.matchAll(/'([a-z0-9-]+)'/g)].map((m) => m[1]).sort();
    const esperados = BARRIOS.map((b) => b.slug).filter((s) => s !== "todos").sort();
    expect(slugs).toEqual(esperados);
    expect(server).toMatch(/\/barrio\/\$\{b\}/);
    expect(server).toMatch(/\/eventos\/\$\{b\}/);
  });

  it("no quedan cifras inventadas en el código de las rutas", () => {
    const bad = [/\$1\.4M<span/, /7\.2%<span/, /"100K\+ propiedades"/, /'54K\+'/, /'12K\+'/, /"606 barrios"/];
    for (const f of ["src/routes/index.tsx", "src/routes/login.tsx", "src/routes/real-estate.tsx"]) {
      const src = read(f);
      for (const re of bad) expect(src, `${f} ${re}`).not.toMatch(re);
    }
  });

  it("diasLabel sin Spanglish en inglés y en español igual que antes", () => {
    expect(diasLabel(14, "en")).toBe("2 weeks");
    expect(diasLabel(14)).toBe("2 semanas");
    expect(diasLabel(7, "en")).toBe("1 week");
    expect(diasLabel(0, "en")).toBe("Listed today");
    expect(diasLabel(400, "en")).toBe("+1 year");
    expect(diasLabel(400)).toBe("+1 año");
  });

  it("ficha: 'Con' y 'visto en N portales' dependen del idioma; WhatsApp siempre en español", () => {
    const d = read("src/components/ListingDrawer.tsx");
    expect(d).not.toMatch(/>Con <Name>/);
    expect(d).toMatch(/seen on \$\{listing\.n_duplicados\} portals/);
    expect(read("src/routes/listing.$id.tsx")).not.toMatch(/este listing/);
  });

  it("JSON-LD de listing, barrio y organización es JSON válido de schema.org", () => {
    const l = listingLd({ precio_cop: 900000000, foto_principal: "https://x.co/a.jpg", barrio_nombre: "Laureles" }, "/listing/1", "t", "d");
    const j = JSON.parse(l.children);
    expect(j["@type"]).toBe("RealEstateListing");
    expect(j.offers.priceCurrency).toBe("COP");
    expect(JSON.parse(placeLd("Laureles", "/barrio/laureles", 6.2, -75.5).children).geo.latitude).toBe(6.2);
    expect(organizationLd().map((s) => JSON.parse(s.children)["@type"])).toEqual(["Organization", "WebSite"]);
  });
});

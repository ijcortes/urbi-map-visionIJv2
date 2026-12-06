// Per-route <head>: title, description, canonical URL and the matching Open Graph /
// Twitter tags. The root route only sets site-wide defaults; every public page
// passes its own text here so shared links do not all show the home page card.
export const SITE_URL = ((import.meta.env.VITE_SITE_URL as string | undefined) || "https://medellinsocial.com").replace(/\/+$/, "");
export const OG_IMAGE = `${SITE_URL}/og-image.png`;

interface SeoInput {
  title: string;
  description: string;
  /** Path of the canonical URL, e.g. "/map". Omit for pages that must not be indexed. */
  path?: string;
  noindex?: boolean;
}

export function seo({ title, description, path, noindex }: SeoInput) {
  const url = path != null ? `${SITE_URL}${path}` : undefined;
  return {
    meta: [
      { title },
      { name: "description", content: description },
      { property: "og:title", content: title },
      { property: "og:description", content: description },
      ...(url ? [{ property: "og:url", content: url }] : []),
      { name: "twitter:title", content: title },
      { name: "twitter:description", content: description },
      ...(noindex ? [{ name: "robots", content: "noindex, nofollow" }] : []),
    ],
    links: url ? [{ rel: "canonical", href: url }] : [],
  };
}

/** JSON-LD helpers (schema.org). Solo campos que tenemos; sin ratings ni cifras inventadas. */
export const ldScript = (data: Record<string, unknown>) => ({ type: "application/ld+json", children: JSON.stringify(data) });

export function organizationLd() {
  return [
    { "@context": "https://schema.org", "@type": "Organization", name: "Medellín Social", url: SITE_URL, logo: `${SITE_URL}/favicon.svg`, areaServed: "Medellín y Valle de Aburrá" },
    { "@context": "https://schema.org", "@type": "WebSite", name: "Medellín Social", url: SITE_URL, inLanguage: ["es", "en"] },
  ].map(ldScript);
}

export function listingLd(l: { id?: number | string; precio_cop?: number | null; foto_principal?: string | null; fotos?: string[] | null; barrio_nombre?: string | null }, path: string, name: string, description: string) {
  const img = l.foto_principal || l.fotos?.[0];
  return ldScript({
    "@context": "https://schema.org", "@type": "RealEstateListing",
    name, description, url: `${SITE_URL}${path}`,
    image: img && /^https?:\/\//.test(img) ? img : undefined,
    offers: l.precio_cop != null && l.precio_cop > 0 ? { "@type": "Offer", price: l.precio_cop, priceCurrency: "COP" } : undefined,
    contentLocation: l.barrio_nombre ? { "@type": "Place", name: l.barrio_nombre, address: { "@type": "PostalAddress", addressLocality: "Medellín", addressCountry: "CO" } } : undefined,
  });
}

export function placeLd(nombre: string, path: string, lat?: number, lon?: number) {
  return ldScript({
    "@context": "https://schema.org", "@type": "Place", name: nombre, url: `${SITE_URL}${path}`,
    address: { "@type": "PostalAddress", addressLocality: nombre, addressRegion: "Antioquia", addressCountry: "CO" },
    geo: lat != null && lon != null ? { "@type": "GeoCoordinates", latitude: lat, longitude: lon } : undefined,
  });
}

import { AutoTranslate, Name, useT, useLang } from "@/lib/i18n";
import { observeImpression } from "@/lib/impressions";
import { seo } from "@/lib/seo";
import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useState, useCallback, useEffect } from 'react'
import { MapView } from '@/components/MapView'
import { ComunidadLayout } from '@/components/comunidad/ComunidadLayout'
import { BARRIOS, comunaRep } from '@/components/comunidad/BarrioContext'
import { useIsMobile } from '@/hooks/use-mobile'
import { useDeals } from '@/hooks/useDeals'
import { useDirectorio } from '@/hooks/useDirectorio'
import { useNoticias } from '@/hooks/useNoticias'
import { useEventosSemana } from '@/hooks/useEventosSemana'
import { useCiudadStats } from '@/hooks/useBarrios'
import { HomeTourModal } from '@/components/HomeTourModal'
import { API_ENDPOINTS } from '@/config/api'
import { safeHref } from '@/lib/utils'
import { K as TOKENS } from "@/design/tokens";
import { CATEGORIA_COLORS, CATEGORIA_EMOJI, categoriaNegocioLabel } from "@/lib/categorias_comunidad";

// Slider del hero (Ken): fotos coloridas con licencia libre (Wikimedia Commons). Créditos en el pie del hero.
const HERO_SLIDES = [
  { src: '/hero/silleta-flores.jpg',        pos: 'center 55%', credit: 'Feria de las Flores — © Iván Erre Jota, CC BY-SA 2.0', href: 'https://commons.wikimedia.org/wiki/File:DESFILE_DE_SILLETEROS_-_2014_-_Flickr_-_%5EIv%C3%A1n_Erre_Jota.jpg' },
  { src: '/hero/parques-rio-panorama.jpg',  pos: 'center 55%', credit: 'Alumbrados, Parques del Río — © XalD, CC BY-SA 4.0',  href: 'https://commons.wikimedia.org/wiki/File:Alumbrado_navide%C3%B1o_en_Medell%C3%ADn,_2022_-_Parques_del_R%C3%ADo_Medell%C3%ADn_-_57.jpg' },
  { src: '/hero/parques-rio-luces.jpg',     pos: 'center 60%', credit: 'Alumbrados, Parques del Río — © XalD, CC BY-SA 4.0',  href: 'https://commons.wikimedia.org/wiki/File:Alumbrado_navide%C3%B1o_en_Medell%C3%ADn,_2022_-_Parques_del_R%C3%ADo_Medell%C3%ADn_-_52.jpg' },
]

export const Route = createFileRoute('/')({
  component: HomePage,
  head: () => seo({ title: "Medellín Social · Tu Ciudad. Tu Barrio. Tu Historia.", description: "Eventos, negocios y cultura local en Medellín y el Valle de Aburrá.", path: "/" }),
})

const K = TOKENS;
// El home es siempre todo el valle (cada barrio tiene su propia página).
const barrio = BARRIOS.find((b) => b.slug === 'todos')!;

function SecTitle({ children, link, linkLabel }: { children: string; link?: string; linkLabel?: string }) {
  return (
    <div style={{ marginBottom: 24 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 12, flexWrap: 'wrap', rowGap: 6 }}>
        <h2 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: 'clamp(1.25rem, 4.5vw, 1.7rem)', letterSpacing: '-.5px', color: K.ink, margin: 0, flexShrink: 0 }}>
          {children}
        </h2>
        <div style={{ height: 2, background: K.ink, flex: '1 1 20px', minWidth: 20, opacity: .1, alignSelf: 'center' }} />
        {link && (
          <a href={link} style={{ fontSize: '.76rem', fontWeight: 800, textTransform: 'uppercase', color: K.tealDeep, whiteSpace: 'nowrap', letterSpacing: '.5px', textDecoration: 'none', flexShrink: 0 }}>
            {linkLabel ?? 'Ver todo →'}
          </a>
        )}
      </div>
    </div>
  )
}

function HomeContent() {
  const { lang } = useLang()
  const isMobile = useIsMobile()
  const [slide, setSlide] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setSlide(n => (n + 1) % HERO_SLIDES.length), 6000)
    return () => clearInterval(id)
  }, [])
  const t = useT()
  const { data: ciudad } = useCiudadStats()
  const catLabel = (cat: string) => categoriaNegocioLabel(cat, lang)

  const [nombre, setNombre] = useState('')
  const [email,  setEmail]  = useState('')
  const [suscrito, setSuscrito] = useState(false)
  const [suscribiendo, setSuscribiendo] = useState(false)
  const [suscribeError, setSuscribeError] = useState(false)

  const handleSuscribirse = useCallback(async (e: React.FormEvent) => {
    e.preventDefault()
    setSuscribiendo(true)
    setSuscribeError(false)
    try {
      const res = await fetch(API_ENDPOINTS.suscribirse, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nombre, email, barrio_id: null }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      setSuscrito(true)
    } catch {
      setSuscribeError(true)
    } finally {
      setSuscribiendo(false)
    }
  }, [nombre, email])

  const navigate = useNavigate()
  // Click en comuna/municipio del mapa → su página de barrio (Ken, 23-oct: el home
  // no cambia según el barrio; cada barrio tiene su propia página).
  const handleComunaClick = useCallback((cd: number | null, nombre: string) => {
    const rep = comunaRep(cd, cd == null ? nombre : null)
    if (rep) navigate({ to: '/barrio/$slug', params: { slug: rep.slug } })
  }, [navigate])


  const { data: noticias   = [], isLoading: noticiasLoading } = useNoticias(4)
  const { data: deals      = [], isLoading: dealsLoading }  = useDeals(1)
  const { data: directorio = [], isLoading: dirLoading }    = useDirectorio(1)
  // Eventos ya expanden a la comuna del barrio_id vía raw.barrios.comuna — sin cambio.
  const { data: eventosSemana = [] }                        = useEventosSemana(null, undefined, 4)

  return (
    <>
      <HomeTourModal isMobile={isMobile} />

      {/* ── HERO — splash estilo revista (Ken, 23-oct): imagen grande + qué es ── */}
      <section style={{ padding: isMobile ? '12px 12px 0' : '22px 26px 0' }}>
        <div style={{
          position: 'relative', maxWidth: 1240, margin: '0 auto', borderRadius: isMobile ? 18 : 26, overflow: 'hidden',
          minHeight: isMobile ? 460 : 560, display: 'flex', alignItems: 'flex-end',
          backgroundColor: '#111418',
          boxShadow: '0 20px 60px rgba(17,20,24,.22)',
        }}>
          {HERO_SLIDES.map((sl, k) => (
            <div key={sl.src} aria-hidden style={{ position: 'absolute', inset: 0, backgroundImage: `url('${sl.src}')`, backgroundSize: 'cover', backgroundPosition: sl.pos, opacity: k === slide ? 1 : 0, transition: 'opacity 1.2s ease' }} />
          ))}
          <div aria-hidden style={{ position: 'absolute', inset: 0, background: 'linear-gradient(180deg, rgba(17,20,24,.05) 0%, rgba(17,20,24,.30) 45%, rgba(17,20,24,.85) 100%)' }} />
          <div style={{ display: 'flex', height: 6, position: 'absolute', top: 0, left: 0, right: 0, zIndex: 2 }} aria-hidden>
            <div style={{ flex: 2, background: K.amarillo }} /><div style={{ flex: 1, background: K.azul }} /><div style={{ flex: 1, background: K.rojo }} />
          </div>
          <div style={{ position: 'relative', zIndex: 1, padding: isMobile ? '28px 20px 30px' : '56px 56px 54px', color: '#fff', maxWidth: 860 }}>
            <span style={{ display: 'inline-block', fontSize: 11, fontWeight: 800, letterSpacing: '.18em', textTransform: 'uppercase', background: K.amarillo, color: K.ink, padding: '6px 12px', borderRadius: 999, marginBottom: 18 }}>
              {t('La revista de tu barrio', 'Your neighborhood magazine')}
            </span>
            <h1 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: 'clamp(2.3rem, 7vw, 4.8rem)', lineHeight: .98, letterSpacing: '-2px', margin: '0 0 18px' }}>
              {t('Medellín, barrio por barrio.', 'Medellín, one barrio at a time.')}
            </h1>
            <p style={{ fontSize: isMobile ? '1.02rem' : '1.2rem', lineHeight: 1.55, color: 'rgba(255,255,255,.88)', margin: '0 0 26px', maxWidth: 640 }}>
              {t(
                'Eventos, lugares para vivir, negocios 5 estrellas con descuento y las historias de la gente que hace cada barrio. Todo lo local, en un solo lugar.',
                'Events, places to live, discounted 5-star businesses and the stories of the people who make each barrio. Everything local, in one place.',
              )}
            </p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <a href="#subscribe" style={{ background: K.rojo, color: '#fff', fontWeight: 800, padding: '14px 26px', borderRadius: 999, textDecoration: 'none' }}>
                {t('Suscríbete gratis', 'Subscribe free')}
              </a>
              <a href="#explorar" style={{ background: 'rgba(255,255,255,.14)', border: '1px solid rgba(255,255,255,.4)', color: '#fff', fontWeight: 800, padding: '14px 26px', borderRadius: 999, textDecoration: 'none', backdropFilter: 'blur(6px)' }}>
                {t('Explora tu barrio ↓', 'Explore your barrio ↓')}
              </a>
            </div>
          </div>
          <div style={{ position: 'absolute', right: isMobile ? 12 : 22, bottom: isMobile ? 10 : 16, zIndex: 2, display: 'flex', alignItems: 'center', gap: 10 }}>
            <a href={HERO_SLIDES[slide].href} target="_blank" rel="noopener noreferrer" style={{ fontSize: 10, color: 'rgba(255,255,255,.7)', textDecoration: 'none', maxWidth: isMobile ? 150 : 320, textAlign: 'right' }}>{HERO_SLIDES[slide].credit}</a>
            <div style={{ display: 'flex', gap: 6 }}>
              {HERO_SLIDES.map((sl, k) => (
                <button key={sl.src} aria-label={`Foto ${k + 1}`} onClick={() => setSlide(k)} style={{ width: 8, height: 8, borderRadius: 99, border: 0, padding: 0, cursor: 'pointer', background: k === slide ? '#fff' : 'rgba(255,255,255,.4)' }} />
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ── QUÉ ES / POR QUÉ / PARA QUIÉN ── */}
      <section style={{ padding: isMobile ? '36px 16px 8px' : '64px 26px 16px' }}>
        <div style={{ maxWidth: 1200, margin: '0 auto', display: 'grid', gridTemplateColumns: isMobile ? '1fr' : 'repeat(3, 1fr)', gap: isMobile ? 22 : 36 }}>
          {[
            { n: '01', h: t('Qué es', 'What it is'), p: t('Una guía viva de Medellín y el Valle de Aburrá, organizada por barrio y contada por quienes viven en él.', 'A living guide to Medellín and the Aburrá Valley, organized by barrio and told by the people who live there.') },
            { n: '02', h: t('Por qué es distinto', 'Why it’s different'), p: t('Cada barrio tiene su embajador, sus eventos, sus propiedades y sus negocios de confianza con ofertas solo para vecinos.', 'Every barrio has its own ambassador, events, listings and trusted businesses with offers just for neighbors.') },
            { n: '03', h: t('Para quién', 'Who it’s for'), p: t('Para locales, expats y quienes buscan su próximo hogar o inversión en la ciudad de la eterna primavera.', 'For locals, expats and anyone looking for their next home or investment in the City of Eternal Spring.') },
          ].map((x) => (
            <div key={x.n} style={{ borderTop: `3px solid ${K.ink}`, paddingTop: 16 }}>
              <div style={{ fontFamily: K.serif, fontWeight: 900, fontSize: '1rem', color: K.rojo, marginBottom: 6 }}>{x.n}</div>
              <h2 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: '1.55rem', margin: '0 0 8px', color: K.ink, letterSpacing: '-.4px' }}>{x.h}</h2>
              <p style={{ color: K.muted, lineHeight: 1.6, margin: 0 }}>{x.p}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── EXPLORA TU BARRIO — mapa a media página + lista; cada uno abre su página ── */}
      <section id="explorar" data-tour="home-explorar" style={{ padding: isMobile ? '36px 16px' : '64px 26px' }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          <SecTitle>{t('Explora tu barrio', 'Explore your barrio')}</SecTitle>
          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: 24, alignItems: 'stretch' }}>
            <div style={{
              position: 'relative', overflow: 'hidden', borderRadius: 16,
              // Caja vertical en desktop (Ken: "more vertically oriented") — el valle es alto.
              height: isMobile ? '48vh' : 'min(70vh, 640px)', minHeight: isMobile ? 300 : 460,
              boxShadow: '0 8px 30px rgba(20,32,29,.12)',
            }}>
              <MapView
                mapView="zonas"
                selectedId={null}
                onSelect={() => {}}
                onComunaClick={(cd, nombre) => handleComunaClick(cd, nombre)}
                cooperativeGestures={isMobile}
                fitValle
                pitch={0}
                bearing={0}
              />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10, alignContent: 'start' }}>
              {BARRIOS.filter((b) => b.slug !== 'todos').map((b) => (
                <a key={b.slug} href={`/barrio/${b.slug}`} className="barrio-tile" style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8,
                  padding: '12px 14px', borderRadius: 12, background: K.paper, border: `1px solid ${K.line}`,
                  textDecoration: 'none', color: K.ink, fontWeight: 700, fontSize: '.95rem',
                }}>
                  <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}><Name>{b.nombre}</Name></span>
                  <span style={{ color: K.rojo }}>→</span>
                </a>
              ))}
            </div>
          </div>
          <style>{`.barrio-tile { transition: transform .12s ease, border-color .12s ease; } .barrio-tile:hover { transform: translateY(-1px); border-color: ${K.ink}; }`}</style>
        </div>
      </section>

      {/* ── SECCIÓN 1 — LO ÚLTIMO DEL BARRIO ─────────── */}
      <section data-tour="home-noticias" className="section-padding" style={{ padding: isMobile ? '28px 16px 20px' : '72px 26px 56px', borderBottom: `1px solid ${K.line}` }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          <SecTitle link="/blog" linkLabel={t('Todas las noticias →', 'All news →')}>
            {t('Lo último del barrio', 'Latest from the Barrio')}
          </SecTitle>

          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr 1fr' : 'repeat(auto-fill, minmax(260px, 1fr))', gap: isMobile ? 10 : 16 }} className="noticias-grid">
            {noticias.length === 0 ? (
              <p style={{ color: K.muted, gridColumn: '1/-1' }}>
                {noticiasLoading
                  ? t('Cargando noticias...', 'Loading news...')
                  : t('Aún no hay noticias de este barrio. Vuelve pronto.', 'No news for this barrio yet. Check back soon.')}
              </p>
            ) : (isMobile ? noticias.slice(0, 2) : noticias).map((n, i) => (
              <a key={n.id ?? i} href={n.url} target="_blank" rel="noopener noreferrer" style={{
                display: 'block', padding: isMobile ? '12px 12px 10px' : '18px 18px 16px',
                background: K.paper,
                borderRadius: isMobile ? 10 : 14,
                boxShadow: '0 1px 6px rgba(20,32,29,.07), 0 4px 18px rgba(20,32,29,.04)',
                textDecoration: 'none',
              }}>
                <span style={{
                  display: 'inline-block',
                  fontFamily: K.manrope,
                  fontSize: 9, fontWeight: 700, textTransform: 'uppercase',
                  letterSpacing: '0.07em', color: K.coral,
                  background: K.coralLight,
                  padding: '2px 7px', borderRadius: 999,
                  marginBottom: 7,
                }}>
                  {n.fuente === 'el_colombiano' ? 'El Colombiano' : (n.fuente ?? 'Medellín')}
                </span>
                <h3 style={{
                  fontFamily: K.serif, fontSize: isMobile ? 13 : 16, fontWeight: 600,
                  color: K.ink, lineHeight: 1.3, margin: '0 0 6px',
                  display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden',
                }}>
                  <AutoTranslate text={n.titulo} />
                </h3>
                {!isMobile && n.fecha_publicacion && (
                  <span style={{ fontFamily: K.manrope, fontSize: 11, color: K.muted, letterSpacing: '.2px' }}>
                    {new Date(n.fecha_publicacion).toLocaleDateString(lang === 'es' ? 'es-CO' : 'en-US', { day: 'numeric', month: 'short' })}
                  </span>
                )}
              </a>
            ))}
          </div>
        </div>
      </section>

      {/* ── QUÉ HACER ESTA SEMANA ─────────────────────── */}
      <section data-tour="home-eventos-semana" style={{ padding: isMobile ? '24px 16px' : '48px 26px' }}>
        <div style={{
          maxWidth: 1200, margin: '0 auto',
          background: `linear-gradient(125deg, ${K.tealDeep}, ${K.teal})`, color: '#fff',
          borderRadius: 18, padding: isMobile ? '24px 18px' : '36px',
          boxShadow: '0 18px 44px rgba(8,80,65,.25)',
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', flexWrap: 'wrap', gap: 12, marginBottom: 22 }}>
            <div>
              <h2 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: isMobile ? '1.3rem' : '1.7rem', margin: 0 }}>
                {t('Qué hacer esta semana', "What's On This Week")}
              </h2>
              <p style={{ opacity: .9, fontSize: '.95rem', margin: '4px 0 0' }}>
                {t('Cada evento de tu barrio, en un solo lugar.', 'Every event in your barrio, in one place.')}
              </p>
            </div>
            <a href={`/eventos/${barrio.slug}`} style={{
              background: '#fff', color: K.ink, padding: '11px 22px', borderRadius: 999,
              fontWeight: 800, fontSize: '.86rem', textDecoration: 'none', whiteSpace: 'nowrap',
            }}>
              {t('Ver calendario →', 'Full Calendar →')}
            </a>
          </div>

          {eventosSemana.length === 0 ? (
            <p style={{ opacity: .9 }}>{t('Sin eventos programados esta semana.', 'No events scheduled this week.')}</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: isMobile ? 'repeat(2, 1fr)' : 'repeat(auto-fill, minmax(210px, 1fr))', gap: 16 }}>
              {eventosSemana.map(evt => {
                const d = new Date(evt.fecha_inicio.replace(' ', 'T'))
                const valid = !isNaN(d.getTime())
                const day = valid ? d.toLocaleDateString(lang === 'es' ? 'es-CO' : 'en-US', { day: 'numeric' }) : '?'
                const month = valid ? d.toLocaleDateString(lang === 'es' ? 'es-CO' : 'en-US', { month: 'short' }).replace('.', '').toUpperCase() : ''
                return (
                  <a key={evt.id} href={safeHref(evt.url_externo) ?? `/eventos/${barrio.slug}`} target="_blank" rel="noopener noreferrer" style={{
                    display: 'block', minWidth: 0, background: 'rgba(255,255,255,.13)', border: '1px solid rgba(255,255,255,.22)',
                    borderRadius: 14, padding: 18, backdropFilter: 'blur(8px)', textDecoration: 'none', color: '#fff',
                  }}>
                    <div style={{ fontFamily: K.serif, fontSize: '2.1rem', fontWeight: 900, lineHeight: 1, color: K.amarillo }}>{day}</div>
                    <div style={{ fontSize: '.72rem', textTransform: 'uppercase', letterSpacing: '1.2px', opacity: .88, marginTop: 3 }}>{month}</div>
                    <h4 style={{
                      fontSize: '1.02rem', margin: '11px 0 5px', fontWeight: 700, lineHeight: 1.25, overflowWrap: 'anywhere',
                      overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' as const,
                    }}>
                      {evt.titulo}
                    </h4>
                    <div style={{ fontSize: '.82rem', opacity: .85, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{evt.barrio_nombre || evt.organizador || 'Medellín'}</div>
                  </a>
                )
              })}
            </div>
          )}
        </div>
      </section>

      {/* ── SECCIÓN 2 — HOTSPOTS & DEALS ─────────────── */}
      <section data-tour="home-deals" className="section-padding" style={{ padding: '72px 26px 56px', background: K.surface, borderBottom: `1px solid ${K.line}` }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          <SecTitle link={`/local-business/${barrio.slug}`} linkLabel={t('Ver todos →', 'See all →')}>
            {t('Hotspots & Deals exclusivos', 'Hotspots & Exclusive Deals')}
          </SecTitle>

          <div className="deals-grid" style={isMobile
            ? { display: 'flex', overflowX: 'auto', gap: 12, paddingBottom: 6, WebkitOverflowScrolling: 'touch' }
            : { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 12 }
          }>
            {dealsLoading ? (
              <p style={{ color: K.muted, gridColumn: '1/-1', fontSize: 14 }}>
                {t('Cargando deals...', 'Loading deals...')}
              </p>
            ) : deals.length === 0 ? (
              <div style={{ gridColumn: '1/-1', padding: '2rem', textAlign: 'center', background: K.paper, borderRadius: 10, border: `0.5px solid ${K.line}` }}>
                <p style={{ color: K.muted, marginBottom: 8, margin: '0 0 8px' }}>
                  {t(`Aún no hay deals en ${barrio.nombre}.`, `No deals in ${barrio.nombre} yet.`)}
                </p>
                <a href="/negocios/unirse" style={{ color: K.coral, textDecoration: 'none', fontWeight: 600, fontSize: 14 }}>
                  {t('¿Tienes un negocio? Publícalo aquí →', 'Have a business? List it here →')}
                </a>
              </div>
            ) : deals.map((deal, i) => (
              <div
                key={deal.id ?? i}
                ref={(el) => observeImpression(el, { entity_type: 'deal', entity_id: String(deal.id ?? i), categoria: deal.categoria })}
                style={{
                background: K.paper,
                borderRadius: 14,
                overflow: 'hidden',
                boxShadow: '0 2px 10px rgba(20,32,29,.08)',
                display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center',
                padding: '18px 14px 16px',
                ...(isMobile ? { flex: '0 0 200px' } : {}),
              }}>
                {/* Foto circular */}
                <div style={{
                  width: 72, height: 72, borderRadius: '50%', overflow: 'hidden', position: 'relative',
                  background: CATEGORIA_COLORS[deal.categoria ?? ''] ?? K.surface,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  marginBottom: 12, flexShrink: 0,
                }}>
                  <span style={{ fontSize: 28, zIndex: 1 }}>
                    {deal.categoria === 'bares' ? '🍸' : deal.categoria === 'masajes_spa' ? '💆' : deal.categoria === 'brunch' ? '🥞' : '🍽️'}
                  </span>
                  {deal.foto_url && (
                    <img
                      src={deal.foto_url}
                      alt={deal.tienda_nombre}
                      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', zIndex: 2 }}
                      onError={e => { e.currentTarget.style.display = 'none' }}
                    />
                  )}
                </div>

                <div style={{ display: 'flex', gap: 6, justifyContent: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
                  <span style={{ fontFamily: K.manrope, fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.6px', color: K.muted, background: K.surface, padding: '3px 8px', borderRadius: 999 }}>
                    {catLabel(deal.categoria ?? '')}
                  </span>
                  <span style={{ fontFamily: K.manrope, fontSize: 10, fontWeight: 800, color: '#fff', background: K.coral, padding: '3px 9px', borderRadius: 999 }}>
                    {deal.tipo_deal}
                  </span>
                </div>
                <p style={{ fontFamily: K.manrope, fontWeight: 600, fontSize: 14, color: K.ink, margin: '0 0 3px' }}>
                  {deal.descripcion}
                </p>
                <p style={{ fontFamily: K.manrope, fontSize: 12, color: K.muted, margin: 0 }}>
                  {deal.tienda_nombre}{deal.barrio_nombre ? ` · ${deal.barrio_nombre}` : ''}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── SECCIÓN 3 — DIRECTORIO 5 ESTRELLAS ───────── */}
      <section data-tour="home-directorio" className="section-padding" style={{ padding: '72px 26px', borderBottom: `1px solid ${K.line}` }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          <SecTitle link={`/local-business/${barrio.slug}`} linkLabel={t('Ver todo →', 'Browse all →')}>
            {t('Directorio 5 Estrellas', '5-Star Directory')}
          </SecTitle>
          <p style={{ color: K.muted, marginBottom: 22, maxWidth: 700, fontSize: '1rem', marginTop: 0 }}>
            {t(
              'Un nombre de confianza por categoría — los negocios que tus vecinos ya aman.',
              'One trusted name per category — the businesses your neighbors already love.',
            )}
          </p>

          <div className="directorio-grid" style={isMobile
            ? { display: 'flex', overflowX: 'auto', gap: 12, paddingBottom: 6, WebkitOverflowScrolling: 'touch' }
            : { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 12 }
          }>
            {dirLoading ? (
              <p style={{ color: K.muted, gridColumn: '1/-1', fontSize: 14 }}>
                {t('Cargando directorio...', 'Loading directory...')}
              </p>
            ) : directorio.length === 0 ? (
              <div style={{ gridColumn: '1/-1', padding: '2rem', textAlign: 'center', background: K.paper, borderRadius: 10, border: `0.5px solid ${K.line}` }}>
                <p style={{ color: K.muted, marginBottom: 8, margin: '0 0 8px' }}>
                  {t(`Sin negocios destacados en ${barrio.nombre} aún.`, `No featured businesses in ${barrio.nombre} yet.`)}
                </p>
                <a href={`/local-business/${barrio.slug}`} style={{ color: K.coral, textDecoration: 'none', fontWeight: 600, fontSize: 14 }}>
                  {t('Explorar directorio completo →', 'Explore full directory →')}
                </a>
              </div>
            ) : directorio.slice(0, 4).map((negocio, i) => (
              <div key={negocio.id ?? i} style={{
                background: K.paper,
                borderRadius: 14,
                overflow: 'hidden',
                boxShadow: '0 2px 10px rgba(20,32,29,.08)',
                display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center',
                padding: '18px 14px 16px',
                ...(isMobile ? { flex: '0 0 200px' } : {}),
              }}>
                {/* Foto circular */}
                <div style={{
                  width: 72, height: 72, borderRadius: '50%', overflow: 'hidden', position: 'relative',
                  background: CATEGORIA_COLORS[negocio.categoria] ?? K.surface,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  marginBottom: 12, flexShrink: 0,
                }}>
                  <span style={{ fontSize: 32, zIndex: 1 }}>
                    {CATEGORIA_EMOJI[negocio.categoria] ?? '⭐'}
                  </span>
                  {negocio.foto_url && (
                    <img
                      src={negocio.foto_url}
                      alt={negocio.nombre}
                      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', zIndex: 2 }}
                      onError={e => { e.currentTarget.style.display = 'none' }}
                    />
                  )}
                </div>

                <div style={{ display: 'flex', gap: 6, justifyContent: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
                  <span style={{ fontFamily: K.manrope, fontSize: 10, fontWeight: 800, color: K.ink, background: K.amarillo, padding: '3px 9px', borderRadius: 999, letterSpacing: '.4px' }}>
                    ★ {catLabel(negocio.categoria)}
                  </span>
                  {negocio.barrio_nombre && (
                    <span style={{ fontFamily: K.manrope, fontSize: 10, fontWeight: 600, color: K.muted, background: K.surface, padding: '3px 8px', borderRadius: 999, letterSpacing: '.3px' }}>
                      <Name>{negocio.barrio_nombre}</Name>
                    </span>
                  )}
                </div>

                <p style={{ fontFamily: K.manrope, fontWeight: 700, fontSize: 15, color: K.ink, margin: '0 0 5px', lineHeight: 1.2 }}>
                  <Name>{negocio.nombre}</Name>
                </p>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4, marginBottom: 11 }}>
                  {negocio.rating_google != null ? (
                    <>
                      <span style={{ color: '#FCD116', fontSize: 13, letterSpacing: 1 }}>
                        {'★'.repeat(Math.round(negocio.rating_google))}
                        {'☆'.repeat(5 - Math.round(negocio.rating_google))}
                      </span>
                      <span style={{ fontFamily: K.manrope, fontSize: 12, color: K.muted }}>{negocio.rating_google.toFixed(1)}</span>
                    </>
                  ) : (
                    <span style={{ fontFamily: K.manrope, fontSize: 12, color: K.muted }}>
                      {t('Sin reseñas aún', 'No reviews yet')}
                    </span>
                  )}
                </div>

                <div style={{ display: 'flex', gap: 8, width: '100%' }}>
                  {(negocio.google_place_id || negocio.lat) && (
                    <a
                      href={negocio.google_place_id
                        ? `https://www.google.com/maps/place/?q=place_id:${negocio.google_place_id}`
                        : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(negocio.nombre + ' ' + (negocio.barrio_nombre ?? 'Medellín'))}`
                      }
                      target="_blank" rel="noopener noreferrer"
                      style={{
                        flex: 1, textAlign: 'center', padding: '7px 0',
                        background: K.surface,
                        borderRadius: 8, fontFamily: K.manrope, fontSize: 12, color: K.ink,
                        textDecoration: 'none', fontWeight: 600,
                      }}
                    >
                      📍 {t('Ver en Maps', 'View on Maps')}
                    </a>
                  )}
                  {negocio.whatsapp && (
                    <a
                      href={`https://wa.me/${negocio.whatsapp.replace(/\D/g, '')}`}
                      target="_blank" rel="noopener noreferrer"
                      style={{
                        flex: 1, textAlign: 'center', padding: '7px 0',
                        background: '#25D366', borderRadius: 8,
                        fontFamily: K.manrope, fontSize: 12, color: '#fff',
                        textDecoration: 'none', fontWeight: 600,
                      }}
                    >
                      💬 WhatsApp
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── REAL ESTATE ───────────────────────────────── */}
      <section className="section-padding" style={{ padding: '72px 26px' }}>
        <div style={{ maxWidth: 1200, margin: '0 auto' }}>
          <div data-tour="home-realestate" className="real-estate-grid" style={{ display: 'grid', gridTemplateColumns: '1.1fr 1fr', background: K.paper, borderRadius: 20, overflow: 'hidden', boxShadow: '0 8px 40px rgba(20,32,29,.12)' }}>
            <div style={{ minHeight: 340, backgroundImage: `url('https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=900&q=80'), linear-gradient(145deg, #0D1F1A 0%, #1A2B22 100%)`, backgroundSize: 'cover', backgroundPosition: 'center' }} />
            <div style={{ padding: 'clamp(24px, 5vw, 48px)', display: 'flex', flexDirection: 'column', justifyContent: 'center', background: K.paper }}>
              <span style={{ display: 'inline-block', fontFamily: K.manrope, background: K.coralLight, color: K.coral, fontWeight: 800, fontSize: '.68rem', letterSpacing: '1.4px', textTransform: 'uppercase', padding: '6px 13px', borderRadius: 999, alignSelf: 'flex-start', marginBottom: 16 }}>
                {t('Inversión Inmobiliaria', 'Real Estate Investment')}
              </span>
              <h2 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: 'clamp(1.55rem,3.5vw,2rem)', margin: '0 0 10px', letterSpacing: '-.5px', color: K.ink }}>
                {t('Invierte en Medellín con datos reales.', 'Invest in Medellín with real data.')}
              </h2>
              <p style={{ fontFamily: K.manrope, color: K.muted, marginBottom: 28, lineHeight: 1.6, fontSize: '.98rem' }}>
                {t(
                  'Yields, precios justos y oportunidades por barrio. El primer motor de decisión inmobiliaria del Valle de Aburrá.',
                  'Yields, fair prices and opportunities by neighborhood. The first real estate decision engine in the Aburrá Valley.',
                )}
              </p>

              {/* Cifras reales (GET /stats/ciudad). Sin datos → no se muestra el bloque: nunca cifras fijas. */}
              {ciudad && (ciudad.barrios_analizados > 0 || ciudad.yield_promedio != null) && (
                <div data-testid="home-stats" style={{ display: 'flex', gap: 0, marginBottom: 28, borderTop: `1.5px solid ${K.line}`, borderBottom: `1.5px solid ${K.line}`, padding: '20px 0' }}>
                  <div style={{ flex: 1, paddingRight: 22, borderRight: `1.5px solid ${K.line}` }}>
                    <div style={{ fontFamily: K.manrope, fontSize: '.68rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '1.2px', color: K.muted, marginBottom: 8 }}>
                      {t('Barrios analizados', 'Neighborhoods analyzed')}
                    </div>
                    <div style={{ fontFamily: K.serif, fontSize: 'clamp(2rem, 4.5vw, 2.8rem)', fontWeight: 900, color: K.tealDeep, letterSpacing: '-1.5px', lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>
                      {ciudad.barrios_analizados}
                    </div>
                  </div>
                  {ciudad.yield_promedio != null && (
                    <div style={{ flex: 1, paddingLeft: 22 }}>
                      <div style={{ fontFamily: K.manrope, fontSize: '.68rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '1.2px', color: K.muted, marginBottom: 8 }}>
                        {t('Yield bruto promedio', 'Avg. gross yield')}
                      </div>
                      <div style={{ fontFamily: K.serif, fontSize: 'clamp(2rem, 4.5vw, 2.8rem)', fontWeight: 900, color: K.coral, letterSpacing: '-1.5px', lineHeight: 1, fontVariantNumeric: 'tabular-nums' }}>
                        {ciudad.yield_promedio.toFixed(1)}%
                      </div>
                    </div>
                  )}
                </div>
              )}

              <a href="/map" style={{ fontFamily: K.manrope, display: 'inline-block', background: K.ink, color: '#fff', fontWeight: 800, padding: '13px 26px', borderRadius: 999, textDecoration: 'none', fontSize: '.92rem', alignSelf: 'flex-start', letterSpacing: '.2px' }}>
                {t('Ver el mapa de inversión', 'Explore investment map')}
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* ── EMPRESAS QUE CONFÍAN EN NOSOTROS — tira de logos aliados ─── */}
      <section className="section-padding" style={{ padding: '56px 26px', background: K.surface, borderBottom: `1px solid ${K.line}` }}>
        <div style={{ maxWidth: 1200, margin: '0 auto', textAlign: 'center' }}>
          <p style={{
            fontFamily: K.manrope, fontSize: '.78rem', fontWeight: 700, textTransform: 'uppercase',
            letterSpacing: '.1em', color: K.muted, margin: '0 0 20px',
          }}>
            {t('Empresas que confían en nosotros', 'Companies that trust us')}
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', flexWrap: 'wrap', gap: 16 }}>
            <a href="https://casadolcecasa.com.co" target="_blank" rel="noopener noreferrer" style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: K.paper, padding: '14px 28px', borderRadius: 10,
              boxShadow: '0 2px 10px rgba(20,32,29,.08)',
            }}>
              <img src="/partners/casa-dolce-casa.png" alt="Casa Dolce Casa" style={{ height: 40, width: 'auto' }} />
            </a>
          </div>
        </div>
      </section>

      {/* ── SUSCRIPCIÓN ───────────────────────────────── */}
      <section id="subscribe" className="section-padding" style={{ padding: '0 16px 72px' }}>
        <div style={{ maxWidth: 1200, margin: '0 auto', background: 'linear-gradient(145deg, #161A17 0%, #111418 55%, #2A1A10 100%)', borderRadius: 22, padding: 'clamp(32px, 5vw, 60px) clamp(20px, 5vw, 52px)', textAlign: 'center', color: '#fff', boxShadow: '0 16px 48px rgba(20,32,29,.28)' }}>
          <span style={{ fontFamily: K.manrope, fontWeight: 700, letterSpacing: '1.4px', textTransform: 'uppercase', fontSize: '.72rem', background: 'rgba(216,90,48,.22)', border: '1px solid rgba(216,90,48,.4)', color: K.coral, display: 'inline-block', padding: '7px 18px', borderRadius: 999, marginBottom: 20 }}>
            🎉 {t('Miembros Fundadores · Invitación a la Fiesta', 'Founding Members · Launch Party Invite')}
          </span>
          <h2 style={{ fontFamily: K.serif, fontWeight: 900, fontSize: 'clamp(1.9rem,4.5vw,2.9rem)', margin: '0 0 14px', letterSpacing: '-.5px' }}>
            {t('Sé Parte del Comienzo', 'Be Part of the Beginning')}
          </h2>
          <p style={{ fontFamily: K.manrope, maxWidth: 600, margin: '0 auto 30px', fontSize: '1.02rem', lineHeight: 1.6, color: 'rgba(255,255,255,.76)' }}>
            {t(
              'Medellín Social llega barrio por barrio. Suscríbete gratis y recibe lo mejor de tu barrio antes que nadie.',
              'Medellín Social rolls out barrio by barrio. Subscribe free and get the best of your barrio first.',
            )}
          </p>
          {suscrito ? (
            <p style={{ fontFamily: K.manrope, fontWeight: 800, fontSize: '1.18rem', color: K.teal }}>
              🎉 {t('¡Estás en la lista fundadora!', "You're on the founding list!")}
            </p>
          ) : (
            <form onSubmit={handleSuscribirse} style={{ display: 'flex', gap: 10, maxWidth: 560, margin: '0 auto', flexWrap: 'wrap', justifyContent: 'center' }}>
              <input type="text" required value={nombre} onChange={e => setNombre(e.target.value)} placeholder={t('Tu nombre', 'Your name')} style={{ flex: '1 1 160px', padding: '14px 18px', border: '1px solid rgba(255,255,255,.12)', borderRadius: 11, fontSize: '.96rem', fontFamily: K.manrope, background: 'rgba(255,255,255,.07)', color: '#fff', outline: 'none' }} />
              <input type="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder={t('Tu correo', 'Your email')} style={{ flex: '1 1 180px', padding: '14px 18px', border: '1px solid rgba(255,255,255,.12)', borderRadius: 11, fontSize: '.96rem', fontFamily: K.manrope, background: 'rgba(255,255,255,.07)', color: '#fff', outline: 'none' }} />
              <button type="submit" disabled={suscribiendo} style={{ width: '100%', background: K.coral, color: '#fff', border: 'none', fontFamily: K.manrope, fontWeight: 800, padding: '14px 26px', borderRadius: 999, cursor: suscribiendo ? 'default' : 'pointer', fontSize: '.94rem', letterSpacing: '.3px', opacity: suscribiendo ? .7 : 1 }}>
                {suscribiendo ? t('Enviando...', 'Sending...') : t('Quiero mi Invitación 🎟️', 'Get My Invite 🎟️')}
              </button>
              {suscribeError && (
                <p style={{ width: '100%', margin: 0, fontFamily: K.manrope, fontSize: '.85rem', color: '#ffb4a3' }}>
                  {t('Algo salió mal. Intenta de nuevo.', 'Something went wrong. Please try again.')}
                </p>
              )}
            </form>
          )}
          <p style={{ fontFamily: K.manrope, fontSize: '.8rem', opacity: .55, marginTop: 18 }}>
            {t('Gratis para siempre. Sin spam.', 'Free forever. No spam.')}
          </p>
        </div>
      </section>
    </>
  )
}

function HomePage() {
  return (
    <ComunidadLayout initialSlug="todos">
      <HomeContent />
    </ComunidadLayout>
  )
}

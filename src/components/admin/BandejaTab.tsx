import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { apiFetch } from "@/lib/apiClient";
import { API_BASE_URL } from "@/config/api";
import { formatMoney } from "@/lib/format";
import { K } from "@/design/tokens";

type Cola = { clave: string; etiqueta: string; tab: string; pendientes: number; error: string | null };
type Bandeja = { total: number; colas: Cola[] };
type Negocio = {
  zonas: { activas: number; mrr: number; vence_7d: number; vence_30d: number; canceladas_mes: number; vencidas_sin_marcar: number };
  por_nivel: { nivel: string; activas: number; mrr: number }[];
  vencen_30d: { id: string; zona_nivel: string; zona_codigo: string; precio_mensual: number; fecha_fin: string; dias: number }[];
  slots: { activos: number; posiciones_por_comunidad: number };
};
type Pipeline = { jobs: { job: string; ok: boolean | null; colgado: boolean; ultimo_inicio: string }[]; problemas: number };
type Pend = { id: number; titulo?: string; nombre?: string; autor_nombre?: string; subido_por_email?: string; autor_email?: string };

const A = `${API_BASE_URL}/admin`;

function Box({ children }: { children: React.ReactNode }) {
  return <div className="rounded-xl border p-4" style={{ borderColor: K.line, background: "#FFFFFF" }}>{children}</div>;
}

// Cola de moderación con aprobar / rechazar (con motivo) para eventos, negocios y posts.
function ColaModeracion({ tipo, titulo }: { tipo: "eventos" | "tiendas" | "posts"; titulo: string }) {
  const qc = useQueryClient();
  const q = useQuery<Pend[]>({ queryKey: ["admin", "pend", tipo], queryFn: () => apiFetch<Pend[]>(`${A}/${tipo}/pendientes`) });
  const [motivo, setMotivo] = useState<Record<number, string>>({});
  const act = useMutation({
    mutationFn: ({ id, accion }: { id: number; accion: "aprobar" | "rechazar" }) =>
      apiFetch(`${A}/${tipo}/${id}/${accion}`, { method: "POST", body: JSON.stringify(accion === "rechazar" ? { motivo: motivo[id] ?? "" } : {}) }),
    onSuccess: (_d, v) => {
      qc.invalidateQueries({ queryKey: ["admin", "pend", tipo] });
      qc.invalidateQueries({ queryKey: ["admin", "bandeja"] });
      toast.success(v.accion === "aprobar" ? "Aprobado" : "Rechazado");
    },
    onError: (e) => toast.error((e as Error).message || "No se pudo completar"),
  });
  if (!q.data?.length) return null;
  return (
    <Box>
      <h3 className="mb-2 text-sm font-semibold" style={{ color: K.ink }}>{titulo} ({q.data.length})</h3>
      <ul className="space-y-3">
        {q.data.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-2 text-sm">
            <span className="min-w-[200px] flex-1" style={{ color: K.ink }}>
              {p.titulo ?? p.nombre}
              <span className="ml-2 text-xs" style={{ color: K.muted }}>{p.subido_por_email ?? p.autor_email ?? p.autor_nombre}</span>
            </span>
            <input value={motivo[p.id] ?? ""} onChange={(e) => setMotivo({ ...motivo, [p.id]: e.target.value })}
              placeholder="Motivo (para rechazar)" className="w-56 rounded-md border px-2 py-1 text-xs" style={{ borderColor: K.line }} />
            <button disabled={act.isPending} onClick={() => act.mutate({ id: p.id, accion: "aprobar" })}
              className="rounded-md px-3 py-1 text-xs font-medium text-white" style={{ background: K.teal }}>Aprobar</button>
            <button disabled={act.isPending || (motivo[p.id] ?? "").trim().length < 3}
              onClick={() => act.mutate({ id: p.id, accion: "rechazar" })}
              className="rounded-md border px-3 py-1 text-xs font-medium disabled:opacity-40" style={{ borderColor: K.coral, color: K.coral }}>Rechazar</button>
          </li>
        ))}
      </ul>
    </Box>
  );
}

export function BandejaTab({ goTo }: { goTo: (tab: string) => void }) {
  const b = useQuery<Bandeja>({ queryKey: ["admin", "bandeja"], queryFn: () => apiFetch<Bandeja>(`${A}/bandeja`), refetchInterval: 60_000 });
  const n = useQuery<Negocio>({ queryKey: ["admin", "negocio"], queryFn: () => apiFetch<Negocio>(`${A}/negocio`) });
  const p = useQuery<Pipeline>({ queryKey: ["admin", "pipeline"], queryFn: () => apiFetch<Pipeline>(`${A}/pipeline`) });
  if (b.isLoading) return <p className="text-sm" style={{ color: K.muted }}>Cargando…</p>;
  if (b.error || !b.data) return <p className="text-sm" style={{ color: K.coral }}>No se pudo cargar la bandeja.</p>;
  return (
    <div className="space-y-6">
      <p className="text-sm" style={{ color: K.muted }}>
        {b.data.total === 0 ? "Nada pendiente: todo al día." : `${b.data.total} cosas esperan tu acción.`}
      </p>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {b.data.colas.map((c) => (
          <button key={c.clave} onClick={() => goTo(c.tab)} className="rounded-xl border p-3 text-left"
            style={{ borderColor: c.pendientes ? K.coral : K.line, background: "#FFFFFF" }}>
            <div className="text-2xl font-bold" style={{ color: c.pendientes ? K.coral : K.ink, fontFamily: K.serif }}>{c.pendientes}</div>
            <div className="text-xs" style={{ color: K.muted }}>{c.etiqueta}{c.error ? " ⚠" : ""}</div>
          </button>
        ))}
      </div>
      <ColaModeracion tipo="eventos" titulo="Eventos por aprobar" />
      <ColaModeracion tipo="tiendas" titulo="Negocios por aprobar" />
      <ColaModeracion tipo="posts" titulo="Posts por moderar" />
      {n.data && (
        <Box>
          <h3 className="mb-2 text-sm font-semibold" style={{ color: K.ink }}>Negocio (zonas)</h3>
          <div className="flex flex-wrap gap-6 text-sm" style={{ color: K.ink }}>
            <span>MRR <b>{formatMoney(n.data.zonas.mrr, "COP", "es")}</b></span>
            <span>{n.data.zonas.activas} zonas activas</span>
            <span>Vencen en 7 d: <b>{n.data.zonas.vence_7d}</b></span>
            <span>en 30 d: <b>{n.data.zonas.vence_30d}</b></span>
            <span>Canceladas este mes: {n.data.zonas.canceladas_mes}</span>
            <span>Slots Realtor Preferido: {n.data.slots.activos}</span>
          </div>
          {n.data.vencen_30d.length > 0 && (
            <ul className="mt-3 space-y-1 text-xs" style={{ color: K.muted }}>
              {n.data.vencen_30d.map((v) => (
                <li key={v.id}>{v.zona_nivel} {v.zona_codigo} · {formatMoney(v.precio_mensual, "COP", "es")} · vence {v.fecha_fin} ({v.dias} d)</li>
              ))}
            </ul>
          )}
        </Box>
      )}
      {p.data && p.data.problemas > 0 && (
        <Box>
          <h3 className="mb-2 text-sm font-semibold" style={{ color: K.coral }}>Pipeline con problemas ({p.data.problemas})</h3>
          <ul className="text-xs" style={{ color: K.muted }}>
            {p.data.jobs.filter((j) => j.colgado || j.ok === false).map((j) => (
              <li key={j.job}>{j.job} · {j.colgado ? "colgado" : "falló"} · {j.ultimo_inicio}</li>
            ))}
          </ul>
        </Box>
      )}
    </div>
  );
}

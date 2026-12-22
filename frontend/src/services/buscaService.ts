import { httpClient } from "@/services/httpClient"
import type { AreaBuscaPayload, BuscaHistorico, EstadoBusca } from "@/types/busca"

// manterTodos: não descarta quem já tem site bom nem quem tem nota baixa
// (para prospectar algo que não é site)
export const buscaService = {
  disparar: (queries: string, manterTodos = false) =>
    httpClient.post<{ ok: true }>("/api/buscar", { queries, manter_todos: manterTodos }),

  dispararPorMapa: (nichos: string[], areas: AreaBuscaPayload[], manterTodos = false) =>
    httpClient.post<{ ok: true }>("/api/buscar", { nichos, areas, manter_todos: manterTodos }),

  consultarStatus: () => httpClient.get<EstadoBusca>("/api/buscar/status"),

  historico: () =>
    httpClient.get<{ buscas: BuscaHistorico[] }>("/api/buscar/historico"),
}

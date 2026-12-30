export interface Contagem { nome: string; total: number }
export interface Dia { dia: string; blip: number; auvo: number }
export interface ServicoCurto { id: number; data: string; tipo: string; tecnico: string; concluido: boolean; link: string }
export interface Servico extends ServicoCurto { cliente: string; orientacao: string; relato: string; pendencia: string }
export interface Atendimento {
  numero: number; chegou: string; fechou: string | null; empresa: string; cnpj: string; cliente: string; vezes: number | null; fila: string; etiquetas: string[]
  situacao: string; sem_dados: boolean; conferir: string[]; retorno: number | null; maior_espera: number | null; servicos: ServicoCurto[]
}
export interface Relatorio {
  opcoes: { filas: string[]; etiquetas: string[]; tipos: string[] }
  numeros: {
    atendimentos: number; retorno: number | null; maior_espera: number | null; com_tempo: number; abertos: number
    esperando: number; conferir: number; sem_dados: number; com_servico: number; servicos: number; servicos_concluidos: number
  }
  ligacao: { blip_sem_cnpj: number; empresas_blip: number; empresas_auvo: number; em_comum: number }
  por_dia: Dia[]
  por_fila: Contagem[]; por_etiqueta: Contagem[]; servicos_por_tipo: Contagem[]
  atendimentos: Atendimento[]; servicos: Servico[]
}
export interface Fonte { configurado: boolean; buscando: boolean; ultima: string | null; erro: string | null }
export interface Situacao { rodando: boolean; demo: boolean; blip: Fonte; auvo: Fonte }

async function conferir(r: Response): Promise<Response> {
  if (r.ok) return r
  const corpo = await r.json().catch(() => null)
  throw new Error(typeof corpo?.detail === 'string' ? corpo.detail : `O sistema respondeu com erro ${r.status}.`)
}
export const ler = async <T,>(url: string, signal?: AbortSignal): Promise<T> => (await conferir(await fetch(url, { signal }))).json()
export const sincronizar = async () => {
  await conferir(await fetch('/api/sincronizar', { method: 'POST', headers: { 'X-Requested-With': 'relatorios' } }))
}
export async function baixarExcel(filtro: string) {
  const r = await conferir(await fetch(`/api/excel?${filtro}`))
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = /filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') ?? '')?.[1] ?? 'assistencia.xlsx'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10000)
}

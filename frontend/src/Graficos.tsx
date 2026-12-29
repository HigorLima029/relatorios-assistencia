import type { Contagem } from './api'
import { dia } from './formato'

const DIAS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb']

/** Uma coluna por dia. Período longo vira uma coluna por semana, para as colunas não sumirem. */
export function PorDia({ dados }: { dados: { dia: string; total: number }[] }) {
  const semana = dados.length > 62
  const grupos: { rotulo: string; curto: string; total: number }[] = []
  if (semana) {
    for (let i = 0; i < dados.length; i += 7) {
      const p = dados.slice(i, i + 7)
      grupos.push({ curto: dia(p[0].dia), rotulo: `${dia(p[0].dia)} a ${dia(p[p.length - 1].dia)}`, total: p.reduce((s, d) => s + d.total, 0) })
    }
  } else {
    for (const d of dados) grupos.push({ curto: dia(d.dia), rotulo: `${DIAS[new Date(`${d.dia}T12:00`).getDay()]}, ${dia(d.dia)}`, total: d.total })
  }
  const maximo = Math.max(1, ...grupos.map((g) => g.total))
  const passo = Math.ceil(grupos.length / 8)
  return (
    <>
      <div className="colunas" role="img" aria-label={`Atendimentos por ${semana ? 'semana' : 'dia'}. Maior valor: ${maximo}.`}>
        <span className="maximo">{maximo}</span>
        {grupos.map((g, i) => (
          <div className="coluna" key={g.curto + i}>
            <span className="dica">{g.rotulo}: <strong>{g.total}</strong></span>
            <i style={{ height: `${(g.total / maximo) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="eixo" aria-hidden="true">{grupos.filter((_, i) => i % passo === 0).map((g, i) => <span key={g.curto + i}>{g.curto}</span>)}</div>
    </>
  )
}

export function Barras({ dados, vazio, max = 8 }: { dados: Contagem[]; vazio: string; max?: number }) {
  if (!dados.length) return <p className="suave">{vazio}</p>
  const resto = dados.slice(max)
  const lista = resto.length > 1 ? [...dados.slice(0, max), { nome: `Outros ${resto.length}`, total: resto.reduce((s, d) => s + d.total, 0) }] : dados
  const maximo = Math.max(...lista.map((d) => d.total))
  return (
    <ul className="barras">
      {lista.map((d) => (
        <li key={d.nome}>
          <span className="nome" title={d.nome}>{d.nome}</span>
          <span className="trilho"><i style={{ width: `${(d.total / maximo) * 100}%` }} /></span>
          <span className="valor">{d.total}</span>
        </li>
      ))}
    </ul>
  )
}

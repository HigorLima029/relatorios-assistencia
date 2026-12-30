import type { Contagem, Dia } from './api'
import { dia } from './formato'

const DIAS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb']

/** Blip e Auvo lado a lado, por dia. Período longo vira por semana, para as colunas não sumirem. */
export function PorDia({ dados }: { dados: Dia[] }) {
  const semana = dados.length > 62
  const tamanho = semana ? 7 : 1
  const grupos = []
  for (let i = 0; i < dados.length; i += tamanho) {
    const p = dados.slice(i, i + tamanho)
    const [a, b] = [p[0].dia, p[p.length - 1].dia]
    grupos.push({
      curto: dia(a),
      rotulo: semana ? `${dia(a)} a ${dia(b)}` : `${DIAS[new Date(`${a}T12:00`).getDay()]}, ${dia(a)}`,
      blip: p.reduce((s, d) => s + d.blip, 0), auvo: p.reduce((s, d) => s + d.auvo, 0),
    })
  }
  const maximo = Math.max(1, ...grupos.map((g) => Math.max(g.blip, g.auvo)))
  const passo = Math.ceil(grupos.length / 8)
  return (
    <>
      <ul className="legenda"><li className="blip">Atendimentos no Blip</li><li className="auvo">Serviços no Auvo</li></ul>
      <div className="colunas" role="img" aria-label={`Atendimentos no Blip e serviços no Auvo por ${semana ? 'semana' : 'dia'}. Maior valor: ${maximo}.`}>
        <span className="maximo">{maximo}</span>
        {grupos.map((g, i) => (
          <div className="coluna" key={g.curto + i}>
            <span className="dica">{g.rotulo}<br />Blip: <strong>{g.blip}</strong><br />Auvo: <strong>{g.auvo}</strong></span>
            <i className="blip" style={{ height: `${(g.blip / maximo) * 100}%` }} />
            <i className="auvo" style={{ height: `${(g.auvo / maximo) * 100}%` }} />
            {i % passo === 0 && <span className="data">{g.curto}</span>}
          </div>
        ))}
      </div>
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

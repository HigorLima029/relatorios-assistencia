import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'

export interface Ordem { campo: string; desce: boolean }
type Valor = string | number | null

/** Ordena pelo campo escolhido. Vazio vai sempre para o fim, e empate fica do mais novo para o mais antigo. */
export function ordenar<T>(itens: T[], ordem: Ordem, valor: (i: T, campo: string) => Valor, data: (i: T) => string): T[] {
  const lado = ordem.desce ? -1 : 1
  return [...itens].sort((a, b) => {
    const [x, y] = [valor(a, ordem.campo), valor(b, ordem.campo)]
    const [vx, vy] = [x === null || x === '', y === null || y === '']
    if (vx !== vy) return vx ? 1 : -1
    const c = vx ? 0 : typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'pt-BR', { sensitivity: 'base' })
    return c ? c * lado : data(b).localeCompare(data(a))
  })
}

/** Título clicável: um clique ordena, outro inverte. `desce` diz por onde começa. */
export function Titulo({ campo, texto, ordem, mudar, desce = false, direita = false }: {
  campo: string; texto: string; ordem: Ordem; mudar: (o: Ordem) => void; desce?: boolean; direita?: boolean
}) {
  const ativo = ordem.campo === campo
  const Seta = !ativo ? ArrowUpDown : ordem.desce ? ArrowDown : ArrowUp
  return (
    <th className={direita ? 'dir' : ''} aria-sort={ativo ? (ordem.desce ? 'descending' : 'ascending') : 'none'}>
      <button className={ativo ? 'ordena ativo' : 'ordena'} onClick={() => mudar({ campo, desce: ativo ? !ordem.desce : desce })}>
        {texto}<Seta size={13} aria-hidden="true" />
      </button>
    </th>
  )
}

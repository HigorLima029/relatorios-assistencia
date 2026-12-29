import { AlertTriangle, ExternalLink, FileSpreadsheet, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { baixarExcel, ler, sincronizar } from './api'
import type { Fonte, Relatorio, Situacao } from './api'
import { diaHora, dia, diasAtras, iso, tempo } from './formato'
import { Barras, PorDia } from './Graficos'

const PERIODOS = [7, 30, 90]
const erroDe = (e: unknown) => (e instanceof Error ? e.message : String(e))

function Numero({ titulo, valor, sub, alerta = false }: { titulo: string; valor: string | number; sub: string; alerta?: boolean }) {
  return (
    <div className="painel numero">
      <span className="titulo">{titulo}</span>
      <strong className={alerta ? 'alerta' : ''}>{valor}</strong>
      <span className="suave pequeno">{sub}</span>
    </div>
  )
}

function Aviso({ nome, fonte, variavel }: { nome: string; fonte: Fonte; variavel: string }) {
  if (fonte.configurado && !fonte.erro) return null
  return (
    <p className="aviso" role="alert"><AlertTriangle size={17} aria-hidden="true" />
      {fonte.configurado ? `Não consegui atualizar o ${nome}: ${fonte.erro}` : `${nome} não configurado. Preencha ${variavel} no arquivo .env e reinicie.`}
    </p>
  )
}

export function App() {
  const [inicio, setInicio] = useState(diasAtras(30))
  const [fim, setFim] = useState(iso(new Date()))
  const [fila, setFila] = useState('')
  const [etiqueta, setEtiqueta] = useState('')
  const [soConferir, setSoConferir] = useState(false)
  const [aba, setAba] = useState<'blip' | 'auvo'>('blip')
  const [situacao, setSituacao] = useState<Situacao | null>(null)
  const [r, setR] = useState<Relatorio | null>(null)
  const [erro, setErro] = useState('')
  const [pedido, setPedido] = useState(0)

  const filtro = new URLSearchParams({ inicio, fim, fila, etiqueta }).toString()
  const rodando = situacao?.rodando ?? false
  const buscando = [situacao?.blip.buscando && 'Blip', situacao?.auvo.buscando && 'Auvo'].filter(Boolean).join(' e ')
  const versao = `${situacao?.blip.ultima}|${situacao?.auvo.ultima}|${buscando}|${pedido}`

  useEffect(() => {
    let vivo = true
    const olhar = () => ler<Situacao>('/api/situacao').then((s) => { if (vivo) setSituacao(s) })
      .catch(() => { if (vivo) setErro('O sistema não está respondendo. Confira se o run.sh continua aberto no terminal.') })
    olhar()
    const t = window.setInterval(olhar, rodando ? 2000 : 15000)
    return () => { vivo = false; window.clearInterval(t) }
  }, [rodando, pedido])

  // durante a busca, recarrega de tempos em tempos para mostrar o que já chegou
  useEffect(() => {
    if (!rodando) return
    const t = window.setInterval(() => setPedido((n) => n + 1), 8000)
    return () => window.clearInterval(t)
  }, [rodando])

  useEffect(() => {
    if (!inicio || !fim) return
    const c = new AbortController()
    ler<Relatorio>(`/api/relatorio?${filtro}`, c.signal).then((d) => { setR(d); setErro('') })
      .catch((e) => { if (!c.signal.aborted) setErro(erroDe(e)) })
    return () => c.abort()
  }, [filtro, inicio, fim, versao])

  const atualizar = async () => {
    try { await sincronizar(); window.setTimeout(() => setPedido((n) => n + 1), 300) } catch (e) { setErro(erroDe(e)) }
  }
  const excel = () => baixarExcel(filtro).catch((e) => setErro(erroDe(e)))
  const n = r?.numeros
  const lista = (r?.atendimentos ?? []).filter((a) => !soConferir || a.conferir.length > 0)
  const ultima = [situacao?.blip.ultima, situacao?.auvo.ultima].filter(Boolean).sort().reverse()[0]

  return (
    <>
      <header className="topo">
        <img src="/logo-chenhsong.png" alt="Chen Hsong" />
        <h1>Relatórios da Assistência</h1>
        {situacao?.demo && <span className="demo">DEMONSTRAÇÃO: dados inventados</span>}
        <span className="espaco" />
        <span className="pequeno">{rodando ? `Buscando ${buscando || 'dados'}…` : ultima ? `Atualizado em ${diaHora(ultima)}` : ''}</span>
        <button className="botao escuro" onClick={atualizar} disabled={rodando}><RefreshCw size={15} aria-hidden="true" />Atualizar dados</button>
      </header>
      <main>
        <div className="filtros">
          <div className="grupo" role="group" aria-label="Período rápido">
            {PERIODOS.map((p) => (
              <button key={p} aria-pressed={inicio === diasAtras(p) && fim === iso(new Date())}
                onClick={() => { setInicio(diasAtras(p)); setFim(iso(new Date())) }}>{p} dias</button>
            ))}
          </div>
          <label>De<input type="date" value={inicio} max={fim} onChange={(e) => setInicio(e.target.value)} /></label>
          <label>Até<input type="date" value={fim} min={inicio} onChange={(e) => setFim(e.target.value)} /></label>
          <label>Fila<select value={fila} onChange={(e) => setFila(e.target.value)}>
            <option value="">Todas</option>{[...new Set([...(r?.opcoes.filas ?? []), ...(fila ? [fila] : [])])].map((o) => <option key={o}>{o}</option>)}
          </select></label>
          <label>Etiqueta<select value={etiqueta} onChange={(e) => setEtiqueta(e.target.value)}>
            <option value="">Todas</option>{[...new Set([...(r?.opcoes.etiquetas ?? []), ...(etiqueta ? [etiqueta] : [])])].map((o) => <option key={o}>{o}</option>)}
          </select></label>
          <span className="espaco" />
          <button className="botao principal" onClick={excel} disabled={!r}><FileSpreadsheet size={16} aria-hidden="true" />Baixar Excel</button>
        </div>
        {(fila || etiqueta) && <p className="suave pequeno nota">Fila e etiqueta filtram os atendimentos do Blip. Os serviços do Auvo, no gráfico também, seguem só o período.</p>}

        {erro && <p className="aviso" role="alert"><AlertTriangle size={17} aria-hidden="true" />{erro}</p>}
        {situacao && <Aviso nome="Blip" fonte={situacao.blip} variavel="BLIP_KEY" />}
        {situacao && <Aviso nome="Auvo" fonte={situacao.auvo} variavel="AUVO_API_KEY e AUVO_API_TOKEN" />}

        {r && n && (
          <>
            <section className="numeros" aria-label="Resumo">
              <Numero titulo="Atendimentos no Blip" valor={n.atendimentos} sub={`${n.atendimentos - n.abertos} encerrados e ${n.abertos} em aberto`} />
              <Numero titulo="Até o primeiro retorno" valor={tempo(n.retorno)} sub={`Tempo típico em ${n.com_tempo} atendimentos`} />
              <Numero titulo="Maior espera sem retorno" valor={tempo(n.maior_espera)} sub="Tempo típico, só no expediente" />
              <Numero titulo="Em aberto no Blip" valor={n.abertos} sub={`${n.esperando} esperando retorno`} alerta={n.esperando > 0} />
              <Numero titulo="Serviços no Auvo" valor={n.servicos} sub={situacao?.auvo.buscando ? 'Ainda buscando no Auvo…' : `${n.servicos_concluidos} concluídos`} />
            </section>

            <section className="graficos">
              <div className="painel largo"><h2>Blip e Auvo por {r.por_dia.length > 62 ? 'semana' : 'dia'}</h2><PorDia dados={r.por_dia} /></div>
              <div className="painel"><h2>Blip por fila</h2><Barras dados={r.por_fila} vazio="Nenhum atendimento no período." /></div>
              <div className="painel"><h2>Blip por etiqueta</h2><Barras dados={r.por_etiqueta} vazio="Nenhum atendimento no período." /></div>
              <div className="painel"><h2>Serviços no Auvo por tipo</h2><Barras dados={r.servicos_por_tipo} vazio={situacao?.auvo.buscando ? 'Ainda buscando no Auvo…' : 'Nenhum serviço no período.'} /></div>
            </section>

            <section className="painel">
              <div className="cabeca">
                <div className="grupo" role="group" aria-label="Lista">
                  <button aria-pressed={aba === 'blip'} onClick={() => setAba('blip')}>Atendimentos no Blip ({n.atendimentos})</button>
                  <button aria-pressed={aba === 'auvo'} onClick={() => setAba('auvo')}>Serviços no Auvo ({n.servicos})</button>
                </div>
                {aba === 'blip' && <label className="caixa"><input type="checkbox" checked={soConferir} onChange={(e) => setSoConferir(e.target.checked)} />Só os para conferir ({n.conferir})</label>}
              </div>
              {aba === 'blip' && n.sem_dados > 0 && (
                <p className="suave pequeno">{n.sem_dados} sem dados de conversa: o Blip só entrega as mensagens do último mês. Eles contam no total, mas não nos tempos.</p>
              )}
              {aba === 'blip' && (
                <p className="suave pequeno">
                  Ligação com o Auvo pelo CNPJ: {n.com_servico} de {n.atendimentos} atendimentos tiveram serviço depois.
                  Das {r.ligacao.empresas_blip} empresas do Blip neste período, {r.ligacao.em_comum} estão entre as {r.ligacao.empresas_auvo} com CNPJ que já vieram do Auvo.
                  {r.ligacao.blip_sem_cnpj > 0 && ` ${r.ligacao.blip_sem_cnpj} atendimentos estão sem CNPJ no Blip.`}
                </p>
              )}
              <div className="tabela">
                {aba === 'blip' ? (
                  <table>
                    <thead><tr><th>Nº</th><th>Chegou</th><th>Empresa</th><th>Fila e etiqueta</th><th>Situação</th><th className="dir">Até o retorno</th><th className="dir">Maior espera</th><th>Teve serviço no Auvo? (mesma empresa, até 30 dias depois)</th></tr></thead>
                    <tbody>
                      {lista.map((a) => (
                        <tr key={`${a.numero}-${a.chegou}`}>
                          <td>{a.numero}</td><td className="junto">{diaHora(a.chegou)}</td><td>{a.empresa || <span className="suave">Sem cadastro</span>}</td>
                          <td>{a.fila}<div className="suave pequeno">{a.etiquetas.join(', ') || 'Sem etiqueta'}</div></td>
                          <td>{a.situacao}{a.conferir.map((m) => <div key={m} className="conferir"><AlertTriangle size={13} aria-hidden="true" />Conferir: {m}</div>)}</td>
                          <td className="dir junto">{tempo(a.retorno)}</td><td className="dir junto">{tempo(a.maior_espera)}</td>
                          <td>{a.servicos.length ? a.servicos.map((s) => <div key={s.id} className="pequeno">{dia(s.data)} {s.tipo}{!s.concluido && ' (não concluído)'}</div>) : <span className="suave">{a.cnpj ? 'Não encontrado' : 'Sem CNPJ no Blip'}</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <table>
                    <thead><tr><th>Nº</th><th>Data</th><th>Tipo</th><th>Cliente</th><th>Técnico</th><th>Orientação e relato</th><th>Situação</th></tr></thead>
                    <tbody>
                      {r.servicos.map((s) => (
                        <tr key={s.id}>
                          <td className="junto">{/^https:\/\//.test(s.link) ? <a href={s.link} target="_blank" rel="noreferrer">{s.id} <ExternalLink size={12} aria-hidden="true" /></a> : s.id}</td>
                          <td className="junto">{diaHora(s.data)}</td><td>{s.tipo}</td><td>{s.cliente}</td><td>{s.tecnico}</td>
                          <td className="texto">{s.orientacao}{s.relato && <div className="suave">{s.relato}</div>}{s.pendencia && <div>Pendência: {s.pendencia}</div>}</td>
                          <td>{s.concluido ? 'Concluído' : 'Não concluído'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {(aba === 'blip' ? lista : r.servicos).length === 0 && <p className="suave vazio">Nada nesse período com esses filtros.</p>}
              </div>
            </section>
            <p className="suave pequeno">Como o tempo é contado: só de segunda a sexta, das 8h às 17h, e só enquanto o cliente está sem retorno. Quando a equipe responde, o relógio para. Feriados ainda não são descontados. Um atendimento transferido de uma pessoa para outra conta como um só.</p>
          </>
        )}
      </main>
    </>
  )
}

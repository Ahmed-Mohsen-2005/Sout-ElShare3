import React, { useEffect, useMemo, useState } from 'react'
import cached from './demo_run.json'

const DEC_COLOR = { interested: '#1f8a5b', maybe: '#d39b1a', no: '#c0392b' }
const DEC_AR = { interested: 'مهتم', maybe: 'ممكن', no: 'لأ' }
const UNIT = { per_purchase: 'per purchase', per_month: 'per month', one_time: 'one-time' }
const STATUS = {
  published: { label: 'Published data', cls: 'st-pub' },
  derived: { label: 'Derived from data', cls: 'st-der' },
  assumption: { label: 'Our assumption', cls: 'st-ass' },
}

async function api(path, body) {
  const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {})
  if (!r.ok) throw new Error((await r.text()) || r.statusText)
  return r.json()
}

export default function App() {
  const [meta, setMeta] = useState(null)
  const [offline, setOffline] = useState(false)
  const [brief, setBrief] = useState('تطبيق توصيل بقالة في المنصورة، رسوم التوصيل 10 جنيه للطلب، للأسر. قارن مع 5 جنيه.')
  const [form, setForm] = useState({ price_a: 10, price_b: 5, n: 50, rounds: 2, area: 'mix', engine: 'auto', seed: 7,
    product: 'تطبيق توصيل بقالة (Grocery delivery app)', category: 'food', governorate: 'dakahlia', unit: 'per_purchase',
    purchases_per_month: 4, channel: 'online', reference_price: null, city: '',
    notes: 'Delivery within ~45 minutes. Supermarket prices.' })
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const [run, setRun] = useState(null)
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  const [tab, setTab] = useState('results')
  const [variant, setVariant] = useState(0)
  const [sel, setSel] = useState(null)

  useEffect(() => {
    const q = new URLSearchParams(location.search)
    if (q.get('tab')) setTab(q.get('tab'))
    if (q.get('sel')) setSel(q.get('sel'))
    api('/api/meta').then(m => { setMeta(m); if (q.get('run')) api('/api/runs/' + q.get('run')).then(r => { setRun(r); setForm(f => ({ ...f, ...r.study })) }).catch(e => setErr(String(e))); else if (q.get('demo')) api('/api/demo').then(setRun).catch(() => setRun(cached)) })
      .catch(() => { setOffline(true); setRun(cached); setMeta(cached.meta || null) })
  }, [])

  const parse = async () => {
    setErr(''); setBusy('Brief agent is reading your idea...')
    try { const { parsed_by, ...p } = await api('/api/brief', { text: brief }); setForm(f => ({ ...f, ...p, n: f.n, rounds: f.rounds, engine: f.engine, seed: f.seed })); setBusy(''); setErr(parsed_by === 'llm' ? '' : `Parsed with simple rules (${parsed_by}); check the fields below.`); return } catch (e) { setErr(String(e)) }
    setBusy('')
  }
  const go = async () => {
    if (form.n > (meta?.max_agents || 1000)) { setErr(`Max ${meta?.max_agents || 1000} agents`); return }
    const gname = meta?.governorates?.find(g => g.key === form.governorate)?.name || form.governorate
    setErr(''); setBusy(`Persona agent is sampling ${form.n} households for ${gname} from HIECS and Census data... then ${form.rounds} word-of-mouth rounds at ${form.price_a} and ${form.price_b} EGP`)
    try { const r = await api('/api/study', form); setRun(r); setTab('results'); setSel(null) } catch (e) { setErr(String(e)) }
    setBusy('')
  }
  const loadDemo = async () => {
    try { setRun(await api('/api/demo')) } catch { setRun(cached) }
    setTab('results'); setSel(null)
  }

  return (
    <div className="wrap">
      <header>
        <div>
          <h1>Sout El Share3 <span className="ar">صوت الشارع</span></h1>
          <p className="sub">Test a price on synthetic Egyptians built from CAPMAS HIECS 2021/22 and Arab Barometer data, before you launch.</p>
        </div>
        <div className="engine">
          {offline ? <span className="pill warn">Offline view: cached run</span> :
            meta && (meta.llm_available ? <span className="pill ok">Live LLM agents ({meta.model})</span> : <span className="pill warn">No API key: rules engine</span>)}
        </div>
      </header>

      {!offline && (
        <section className="card brief">
          <h2>1. Describe the idea</h2>
          <textarea dir="auto" value={brief} onChange={e => setBrief(e.target.value)} rows={2} />
          <div className="row">
            <button onClick={parse} disabled={!!busy}>Parse brief</button>
            <label className="wide">Product / service <input dir="auto" value={form.product} onChange={e => set('product', e.target.value)} /></label>
            <label>Budget category <select value={form.category} onChange={e => set('category', e.target.value)}>
              {(meta?.categories || [{ key: 'food', label: 'Food & groceries' }]).map(c => <option key={c.key} value={c.key}>{c.label}</option>)}</select></label>
          </div>
          <div className="row">
            <label>Price A (EGP) <input type="number" min={0} value={form.price_a} onChange={e => set('price_a', +e.target.value)} /></label>
            <label>Price B (EGP) <input type="number" min={0} value={form.price_b} onChange={e => set('price_b', +e.target.value)} /></label>
            <label>Price is <select value={form.unit} onChange={e => set('unit', e.target.value)}>
              <option value="per_purchase">per purchase / order</option><option value="per_month">per month (subscription)</option><option value="one_time">one-time</option></select></label>
            {form.unit === 'per_purchase' && <label>Uses per month <input type="number" min={0.25} step={0.25} value={form.purchases_per_month} onChange={e => set('purchases_per_month', +e.target.value)} /></label>}
            <label>Sold through <select value={form.channel} onChange={e => set('channel', e.target.value)}>
              <option value="online">Online / app</option><option value="delivery">Delivery (phone or app)</option><option value="store">Physical store</option><option value="any">Any channel</option></select></label>
            <label>What people pay today (optional) <input type="number" min={0} value={form.reference_price ?? ''} placeholder="EGP" onChange={e => set('reference_price', e.target.value === '' ? null : +e.target.value)} /></label>
          </div>
          <h2>2. Choose the audience</h2>
          <div className="row">
            <label>Governorate <select value={form.governorate} onChange={e => set('governorate', e.target.value)}>
              {(meta?.governorates || [{ key: 'dakahlia', name: 'Dakahlia' }]).map(g => <option key={g.key} value={g.key}>{g.name}{g.name_ar ? ` / ${g.name_ar}` : ''}</option>)}</select></label>
            <label>Area <select value={form.area} onChange={e => set('area', e.target.value)}>
              <option value="mix">Urban + rural (census mix)</option><option value="urban">Cities only</option><option value="rural">Villages only</option></select></label>
            <label>Agents <input type="number" min={5} max={meta?.max_agents || 1000} value={form.n} onChange={e => set('n', +e.target.value)} /></label>
            <label>Word-of-mouth rounds <input type="number" min={0} max={5} value={form.rounds} onChange={e => set('rounds', +e.target.value)} /></label>
            <label>Engine <select value={form.engine} onChange={e => set('engine', e.target.value)}>
              <option value="auto">Auto</option><option value="llm">LLM agents</option><option value="rules">Rules (no key)</option></select></label>
            <button className="primary" onClick={go} disabled={!!busy}>Run study</button>
            <button onClick={loadDemo} disabled={!!busy}>Load cached demo run</button>
          </div>
          {busy && <div className="busy"><span className="spin" />{busy}</div>}
          {err && <div className="err">{err}</div>}
        </section>
      )}

      {run && <>
        <nav className="tabs">
          {[['results', 'Results'], ['population', `Population (${run.personas.length})`], ['wom', 'Word of mouth'], ['data', 'Data & honesty']].map(([k, l]) =>
            <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}
          <span className="runinfo">Engine: <b>{run.engine === 'llm' ? `LLM agents (${run.model || 'Claude'})` : 'Rules engine'}</b> · {run.personas.length} agents · {run.study.rounds} rounds · seed {run.study.seed}{run.run_id ? ` · run #${run.run_id}` : ''}</span>
        </nav>
        {run.llm_fallbacks > 0 && <div className="err">{run.llm_fallbacks} of {run.llm_calls} LLM calls failed and used the rules engine for that agent. First error: {run.llm_first_error}</div>}
        {tab === 'results' && <Results run={run} />}
        {tab === 'population' && <Population run={run} variant={variant} setVariant={setVariant} sel={sel} setSel={setSel} />}
        {tab === 'wom' && <WordOfMouth run={run} />}
        {tab === 'data' && <DataPage run={run} />}
      </>}
      <footer>Directional screening, not a replacement for fieldwork. Every persona fact is labelled published, derived, or assumption.</footer>
    </div>
  )
}

function Stack({ d }) {
  return <div className="stack">{['interested', 'maybe', 'no'].map(k =>
    <div key={k} style={{ width: `${d[k]}%`, background: DEC_COLOR[k] }} title={`${k} ${d[k]}%`}>{d[k] >= 8 ? `${d[k]}%` : ''}</div>)}</div>
}

function Results({ run }) {
  const [a, b] = run.variants
  return <>
    <section className="grid2">
      {run.variants.map((v, i) => <div className="card" key={i}>
        <h3>Price {v.brief.price} EGP <small>{UNIT[v.brief.unit]}</small> {i === 0 ? '(A)' : '(B)'}</h3>
        <div className="big"><b style={{ color: DEC_COLOR.interested }}>{v.summary.final.interested}%</b> interested after word of mouth</div>
        <div className="lbl">First reaction</div><Stack d={v.summary.first} />
        <div className="lbl">After {run.study.rounds} word-of-mouth rounds</div><Stack d={v.summary.final} />
        <div className="legend">{Object.keys(DEC_COLOR).map(k => <span key={k}><i style={{ background: DEC_COLOR[k] }} />{k} / {DEC_AR[k]}</span>)}</div>
        <div className="muted">Avg intent {v.summary.avg_intent}/5 · median WTP {v.summary.median_wtp} EGP</div>
        <div className="muted" dir="auto">{v.brief.product} · {v.brief.city}</div>
      </div>)}
    </section>
    <section className="card">
      <h3>Recommendations (Analyst agent)</h3>
      <ul>{run.recommendations.map((r, i) => <li key={i} dir="auto">{r}</li>)}</ul>
    </section>
    <section className="grid2">
      <div className="card"><h3>Price acceptance curve</h3><Curve data={a.summary.price_curve} marks={[a.brief.price, b.brief.price]} />
        <div className="muted">Share of all agents whose stated willingness to pay is at least this price ({UNIT[a.brief.unit]}).</div></div>
      <div className="card"><h3>Why people say no ({a.brief.price} EGP)</h3>
        {a.summary.objections.map(o => <Bar key={o.key} label={o.label} pct={o.pct} color="#c0392b" ar />)}</div>
    </section>
    <section className="card">
      <h3>Interested by segment</h3>
      <div className="segs">{Object.keys(a.summary.segments).map(k => <div key={k}>
        <h4>{k}</h4>
        {a.summary.segments[k].map((s, i) => {
          const sb = (b.summary.segments[k] || []).find(x => x.segment === s.segment)
          return <div className="segrow" key={i}><span>{s.segment} <small>n={s.n}</small></span>
            <Bar pct={s.interested_pct} color={DEC_COLOR.interested} label={`${a.brief.price} EGP`} small />
            {sb && <Bar pct={sb.interested_pct} color="#5aa982" label={`${b.brief.price} EGP`} small />}</div>
        })}</div>)}</div>
      {Object.values(a.summary.segments).flat().some(s => s.n < 10) && <div className="muted">Low-confidence flag: segments with fewer than 10 agents are indicative only.</div>}
    </section>
    <section className="grid3">
      {['interested', 'maybe', 'no'].map(k => <div className="card" key={k}>
        <h3 style={{ color: DEC_COLOR[k] }}>{DEC_AR[k]} / {k} ({a.brief.price} EGP)</h3>
        {a.summary.quotes[k].map(q => <blockquote key={q.agent_id} dir="rtl">«{q.text}»<cite>{q.name} · {q.who}</cite></blockquote>)}
      </div>)}
    </section>
  </>
}

function Bar({ label, pct, color, small, ar }) {
  return <div className={`bar ${small ? 'small' : ''}`}><span className="bl" dir={ar ? 'rtl' : 'auto'}>{label}</span>
    <span className="bt"><span style={{ width: `${pct}%`, background: color }} /></span><span className="bv">{pct}%</span></div>
}

function Curve({ data, marks }) {
  const W = 460, H = 200, P = 34
  const max = data.length ? data[data.length - 1].price : 1
  const x = f => P + (f / max) * (W - 2 * P), y = p => H - P - (p / 100) * (H - 2 * P)
  const path = data.map((d, i) => `${i ? 'L' : 'M'}${x(d.price)},${y(d.accept_pct)}`).join(' ')
  const ticks = [0, .25, .5, .75, 1].map(t => +(t * max).toPrecision(3))
  return <svg viewBox={`0 0 ${W} ${H}`} className="curve">
    {[0, 25, 50, 75, 100].map(p => <g key={p}><line x1={P} x2={W - P} y1={y(p)} y2={y(p)} className="gl" /><text x={4} y={y(p) + 4}>{p}%</text></g>)}
    {ticks.map(f => <text key={f} x={x(f) - 8} y={H - 10}>{f.toLocaleString()}</text>)}
    <text x={W - P - 30} y={H - 22}>EGP</text>
    {marks.map(m => <line key={m} x1={x(m)} x2={x(m)} y1={P / 2} y2={H - P} className="mk" />)}
    <path d={path} fill="none" stroke="#1f6f8b" strokeWidth="2.5" />
    {data.map(d => <circle key={d.price} cx={x(d.price)} cy={y(d.accept_pct)} r="2.5" fill="#1f6f8b"><title>{d.price} EGP: {d.accept_pct}%</title></circle>)}
  </svg>
}

function Population({ run, variant, setVariant, sel, setSel }) {
  const v = run.variants[variant]
  const final = v.rounds[v.rounds.length - 1]
  const p = sel && run.personas.find(x => x.id === sel)
  return <section className="grid-pop">
    <div className="card">
      <div className="row"><h3>Agents, coloured by final decision</h3>
        <select value={variant} onChange={e => setVariant(+e.target.value)}>{run.variants.map((vv, i) => <option key={i} value={i}>Price {vv.brief.price} EGP</option>)}</select></div>
      <div className="dots">{run.personas.map(x => <button key={x.id} className={`dot ${sel === x.id ? 'sel' : ''}`} style={{ background: DEC_COLOR[final[x.id].decision] }}
        onClick={() => setSel(x.id)} title={`${x.name}, ${x.age}, ${x.place}, ${x.gov_name}`}>{x.gender === 'female' ? '♀' : '♂'}<small>{x.urban ? 'U' : 'R'}</small></button>)}</div>
      <div className="muted">U = urban, R = rural. Click an agent to see where every fact came from.</div>
      <h3>Population check vs published targets</h3>
      <table><thead><tr><th>Metric</th><th>This sample</th><th>Target</th><th>Source</th></tr></thead>
        <tbody>{run.population_check.map(r => <tr key={r.metric}><td>{r.metric}</td><td>{r.sample}</td><td>{r.target}</td><td>{r.source}</td></tr>)}</tbody></table>
      <div className="muted">With {run.personas.length} agents, sampling noise is expected; gaps here are shown, not hidden.</div>
    </div>
    <div className="card">
      {!p ? <div className="muted">Select an agent.</div> : <>
        <h3 dir="rtl">{p.name} <small>{p.id}</small></h3>
        <table className="facts"><tbody>{p.facts.map(f => <tr key={f.key}><td dir="rtl">{f.label}</td><td dir="rtl"><b>{String(f.value)}</b></td>
          <td><span className={`st ${STATUS[f.status].cls}`}>{STATUS[f.status].label}</span></td><td className="src">{f.source}</td></tr>)}</tbody></table>
        <h4>Reactions at {v.brief.price} EGP</h4>
        {v.rounds.map((r, i) => { const x = r[p.id]; return <div key={i} className="react">
          <span className="tag" style={{ background: DEC_COLOR[x.decision] }}>R{i}: {x.decision} · intent {x.intent} · WTP {x.wtp_egp}</span>
          <p dir="rtl">{x.reason}</p>{x.influenced_by?.length > 0 && <small>influenced by {x.influenced_by.join(', ')}</small>}</div> })}
        <div className="muted">Friends in network: {p.friends.join(', ')}</div>
      </>}
    </div>
  </section>
}

function WordOfMouth({ run }) {
  return <section className="grid2">{run.variants.map((v, i) => {
    const h = v.summary.herding
    return <div className="card" key={i}>
      <h3>Price {v.brief.price} EGP</h3>
      <table><thead><tr><th>Round</th><th>Interested</th><th>Opinion spread (std of intent)</th></tr></thead>
        <tbody>{h.per_round.map(r => <tr key={r.round}><td>{r.round === 0 ? 'First reaction' : `Round ${r.round}`}</td><td>{r.interested_pct}%</td><td>{r.intent_std}</td></tr>)}</tbody></table>
      <div className={h.flag ? 'err' : 'okbox'}>Diversity change: {h.diversity_drop_pct > 0 ? `-${h.diversity_drop_pct}` : `+${-h.diversity_drop_pct}`}% {h.flag ? '(herding flag: opinions collapsing)' : '(no herding collapse)'}</div>
      <div className="muted">Herding control: {h.method}.</div>
      <h4>Agents who changed their mind ({v.summary.switched.length})</h4>
      {v.summary.switched.map(s => <div className="react" key={s.agent_id}>
        <span className="tag" style={{ background: DEC_COLOR[s.to] }}><bdi>{s.name}</bdi>: {s.from} → {s.to}</span>
        <p dir="rtl">{s.reason}</p>{s.influenced_by.length > 0 && <small>influenced by {s.influenced_by.join(', ')}</small>}</div>)}
    </div>
  })}</section>
}

function DataPage({ run }) {
  const src = run.run_data || []
  const g = run.study.governorate === 'egypt' ? 'all 27 governorates (population-weighted)' : (run.personas[0]?.gov_name || run.study.governorate)
  return <section className="card">
    <h3>Data used for this run</h3>
    <p className="muted">This table is built for each run: it lists the governorate, regional spending, budget-category and price-inflation numbers that were actually used for <b>{g}</b>, <b>{run.study.n}</b> agents and the "{run.variants[0].brief.category_label}" budget. Personas are sampled from published HIECS 2021/22 regional distributions (CAPMAS via ERF/EGYMOD), Census 2017 governorate population and urban shares, inflated to today with CAPMAS CPI, and given attitudes calibrated to Arab Barometer Egypt. Rows marked "Our assumption" are modelling choices, not data, until HIECS microdata replaces them.</p>
    <table><thead><tr><th>Fact</th><th>Value</th><th>Status</th><th>Source</th></tr></thead>
      <tbody>{src.map((s, i) => <tr key={i}><td>{s.fact}</td><td>{String(s.value)}</td><td><span className={`st ${STATUS[s.status].cls}`}>{STATUS[s.status].label}</span></td>
        <td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.source}</a> : s.source}</td></tr>)}</tbody></table>
    <h3>What is live vs planned</h3>
    <ul>
      <li>Live: any offer, any of Egypt's 27 governorates or all Egypt, any sample size; data-grounded persona sampling with provenance, first reaction, {run.study.rounds} word-of-mouth rounds over a social graph, herding control and diversity monitor, A/B price comparison, segments, objections, quotes.</li>
      <li>Engine for this run: <b>{run.engine === 'llm' ? 'LLM consumer agents (each agent is a Claude call constrained to its facts)' : 'transparent rules engine (no API key): decisions from a utility model over the persona facts; coefficients are assumptions'}</b>.</li>
      <li>Planned for the final: HIECS microdata sampling, hold-out Arab Barometer benchmark (trust score), Egypt map, run history compare.</li>
    </ul>
  </section>
}

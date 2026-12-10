"""Decision Evidence Graph data (task M3-09; blueprint 5.4, 15.1 `/runs/{id}/evidence`).

    graph = evidence_graph(run_id, people, result, context)   # result = scenarios.engine.run_scenarios(...)

Answers "why did the system recommend this, and how reliable is it?". Every recommendation is a node that is
linked to the evidence behind it: the business question, the scenario, the population and its data sources and
versions, segments and personas that contributed, individual reactions and reasons, social-round changes,
model outputs, stability across repeated runs, validation evidence (missing until real data exists),
assumptions and uncertainty. Recommendation text is generated from the same structured numbers that sit on
the linked nodes, so the text cannot disagree with them (blueprint 2.3: the LLM writes language, numbers come
from models). Output validates against the shared `EvidenceGraph` schema.

Relations: `supports` / `contradicts` (evidence for or against), `derived_from` (computed from), `uses`
(depends on an assumption or model), `tested_in` (question -> scenario; recommendation -> validation it needs).
"""
QUOTES = 2  # supporting and opposing reactions shown per scenario


class _G:
    def __init__(self):
        self.nodes, self.edges, self._ids = [], [], set()

    def node(self, id_, kind, label, ref=None, status=None):
        if id_ not in self._ids:
            self._ids.add(id_)
            self.nodes.append({"id": id_, "kind": kind, "label": str(label)[:400], "ref": ref, "status": status})
        return id_

    def edge(self, source, target, relation):
        e = {"source": source, "target": target, "relation": relation}
        if e not in self.edges:
            self.edges.append(e)


def _ci(sm):
    ci = sm.get("interested_ci") or [None, None]
    return f"95% interval {ci[0]}-{ci[1]}%" if None not in ci else "no interval"


def _segment_nodes(g, sid, gap, out):
    ids = []
    for side in ("high", "low"):
        nid = g.node(f"seg:{sid}:{gap['dimension']}={gap[side]}", "segment",
                     f"{gap['dimension']} = {gap[side]}: {gap[side + '_pct']}% stated intent (95% interval "
                     f"{gap[side + '_ci'][0]}-{gap[side + '_ci'][1]}%)", ref=sid, status="derived")
        g.edge(nid, f"out:{sid}", "derived_from")
        ids.append(nid)
    return ids


def _scenario_nodes(g, run_id, people, v, row):
    b, sm = v["brief"], v["summary"]
    sid = b["scenario_id"]
    by_id = {p["id"]: p for p in people}
    g.node(sid, "scenario", f"{b['scenario_name']}" + (" (hypothetical)" if b.get("hypothetical") else "")
           + (f": {', '.join(f'{k}={x}' for k, x in (b.get('changed_variables') or {}).items())}" if b.get("changed_variables") else ""),
           ref=sid, status="assumption" if b.get("hypothetical") else None)
    g.edge("question", sid, "tested_in")
    g.edge(sid, "population", "uses")
    st = sm["measures"]["stated_intent_pct"]
    out = g.node(f"out:{sid}", "model_output", f"Simulated stated intent {st['value']}% ({_ci(sm)}); interest "
                 f"{sm['measures']['interest_pct']['value']}%", ref=sid, status="derived")
    g.edge(out, sid, "derived_from")
    g.edge(out, "models", "uses")
    conv = sm["measures"]["modelled_conversion_pct"]
    g.node(f"conv:{sid}", "assumption", f"Modelled conversion {conv['value']}%: {conv['method']}", ref=sid, status="assumption")
    g.edge(f"conv:{sid}", out, "derived_from")
    g.node(f"actual:{sid}", "validation", "Actual purchases: none measured (only from real sales or field data)", ref=sid, status="missing")
    if sm.get("stability"):
        s = sm["stability"]
        g.node(f"stab:{sid}", "stability", f"{s['runs']} repeated runs: mean {s['mean']}%, SD {s['sd']} pts, "
               f"range {s['min']}-{s['max']}%", ref=sid, status="derived")
        g.edge(f"stab:{sid}", out, "supports" if s["sd"] <= 5 else "contradicts")
    if row and row.get("vs_baseline"):
        d = row["vs_baseline"]
        g.node(f"cmp:{sid}", "model_output", f"{d['diff_pts']:+g} pts stated intent vs baseline (paired 95% interval "
               f"{d['lower_pts']:g} to {d['upper_pts']:g}; same direction in {d['consistent_direction_pct']}% of repeats)",
               ref=sid, status="derived")
        g.edge(f"cmp:{sid}", out, "derived_from")
    # segments: the largest supported gap
    for gap in (sm.get("segment_gaps") or [])[:2]:
        _segment_nodes(g, sid, gap, out)
    # personas and their reactions (synthetic, labelled as simulated)
    final = v["rounds"][-1]
    for dec, rel in (("interested", "supports"), ("no", "contradicts")):
        for q in (sm.get("quotes") or {}).get(dec, [])[:QUOTES]:
            pid = q["agent_id"]
            p = by_id.get(pid, {})
            g.node(f"persona:{pid}", "persona", f"Simulated persona {pid}: {p.get('age', '?')}, {p.get('occupation', '')}, "
                   f"{p.get('place', '')}", ref=pid, status="derived")
            g.edge(f"persona:{pid}", "population", "derived_from")
            r = final.get(pid, {})
            rid = g.node(f"react:{sid}:{pid}", "reaction", f"Simulated reaction (intent {r.get('intent')}/5, {dec}): {q['text']}",
                         ref=f"{run_id}:{sid}:{pid}", status="derived")
            g.edge(rid, f"persona:{pid}", "derived_from")
            g.edge(rid, out, rel)
    # objection theme
    obj = (sm.get("objections") or [])[:1]
    if obj:
        t = obj[0]
        g.node(f"obj:{sid}", "model_output", f"Top objection: {t['label']} ({t['pct']}% of agents)", ref=sid, status="derived")
        g.edge(f"obj:{sid}", out, "contradicts")
    # social changes
    so = sm.get("social") or {}
    if so:
        oc = so["opinion_change"]
        causes = ", ".join(f"{k} {c}" for k, c in sorted(oc.get("causes", {}).items(), key=lambda kv: -kv[1])) or "none"
        soc = g.node(f"social:{sid}", "social_change", f"Social rounds: {oc['decision_changed_pct']}% changed decision "
                     f"(causes: {causes}); polarization {so['polarization']['final']}", ref=sid, status="derived")
        g.edge(soc, out, "derived_from")
        g.edge(soc, "social_model", "uses")
        for inf in (so.get("influential_nodes") or [])[:2]:
            pid = inf["persona_id"]
            g.node(f"persona:{pid}", "persona", f"Simulated persona {pid}: influential in the modelled network "
                   f"(mentioned {inf['mentions']} times)", ref=pid, status="derived")
            g.edge(f"persona:{pid}", soc, "supports")
    if (sm.get("herding") or {}).get("flag"):
        g.node(f"herd:{sid}", "stability", "Herding flag: opinion diversity collapsed in the social rounds", ref=sid, status="derived")
        g.edge(f"herd:{sid}", out, "contradicts")
    return out


def _conf(sm):
    c = sm.get("confidence") or {"label": "low", "points": 0, "reasons": ["- confidence not computed"], "rubric": "v1"}
    return {k: c[k] for k in ("label", "points", "reasons", "rubric")}


def evidence_graph(run_id, people, result, context=None):
    """`EvidenceGraph`-shaped dict. context: business_question, population_label, data_provenance (rows with
    source and status), business (analytics.business.rank_scenarios output, optional)."""
    ctx = context or {}
    g = _G()
    variants = result["variants"]
    comp = result.get("comparison") or {}
    rows = {r["scenario_id"]: r for r in comp.get("rows", [])}
    versions = result.get("versions") or {}
    g.node("question", "business_question", ctx.get("business_question") or variants[0]["brief"].get("product", ""))
    g.node("population", "population", ctx.get("population_label") or f"{len(people)} simulated personas", ref=run_id, status="derived")
    srcs = {}
    for d in ctx.get("data_provenance") or []:
        srcs.setdefault(d["source"], set()).add(d.get("status"))
    for i, (src, sts) in enumerate(sorted(srcs.items())):
        g.node(f"data:{i}", "data_source", src, status=next(iter(sts)) if len(sts) == 1 else None)
        g.edge("population", f"data:{i}", "derived_from")
    g.node("models", "assumption", f"Behavioural model {versions.get('behavioral_model', '?')} (coefficients are assumptions, "
           f"not estimated from Egyptian purchase data); scenario engine {versions.get('scenario_engine', '?')}; seed "
           f"{versions.get('seed', '?')}", status="assumption")
    g.node("social_model", "assumption", f"Social network and update rules {versions.get('social_model', '?')}: modelled, not "
           "measured", status="assumption")
    g.node("validation", "validation", "Real-world validation: none yet (no pilot, survey or sales data loaded)", status="missing")
    outs = {v["brief"]["scenario_id"]: _scenario_nodes(g, run_id, people, v, rows.get(v["brief"]["scenario_id"])) for v in variants}
    sens = variants[0]["summary"].get("sensitivity")
    if sens and sens.get("rows"):
        top = sens["rows"][0]
        g.node("sens", "assumption", f"Most sensitive assumption: {top['parameter']} ({top['meaning']}); +/-25% moves first-"
               f"reaction stated intent between {top['metric_low']}% and {top['metric_high']}%", status="assumption")
        g.edge("sens", "models", "derived_from")

    recs = []

    def rec(text, sid, supports=(), contradicts=(), uses=()):
        k = len(recs) + 1
        nid = g.node(f"rec:{k}", "recommendation", text, status="derived")
        for x in supports:
            g.edge(x, nid, "supports")
        for x in contradicts:
            g.edge(x, nid, "contradicts")
        for x in uses:
            g.edge(nid, x, "uses")
        g.edge(nid, "validation", "tested_in")
        sm = next(v["summary"] for v in variants if v["brief"]["scenario_id"] == sid)
        recs.append({"id": f"{run_id}:rec:{k}", "text": text, "confidence": _conf(sm), "evidence_node_id": nid})

    def has(nid):
        return nid in g._ids

    # 1. the scenario to test first
    top_id = comp.get("top_scenario") or variants[0]["brief"]["scenario_id"]
    top_v = next(v for v in variants if v["brief"]["scenario_id"] == top_id)
    tr = rows.get(top_id, {})
    st = top_v["summary"]["measures"]["stated_intent_pct"]["value"]
    if len(variants) > 1:
        text = (f"Test '{top_v['brief']['scenario_name']}' first: highest mean simulated stated intent "
                f"({tr.get('mean_stated_intent_pct', st)}% across {versions.get('repeats', 1)} runs; top in "
                f"{comp.get('top_rank_stability_pct', 100)}% of runs).")
    else:
        text = f"'{top_v['brief']['scenario_name']}': simulated stated intent {st}% ({_ci(top_v['summary'])})."
    rec(text, top_id, supports=[outs[top_id]] + [x for x in (f"stab:{top_id}", f"cmp:{top_id}") if has(x)],
        contradicts=[x for x in (f"obj:{top_id}", f"herd:{top_id}") if has(x)], uses=["models", f"conv:{top_id}"])
    # 2. differences vs baseline
    for sid, r in rows.items():
        d = r.get("vs_baseline")
        if not d:
            continue
        if d["clear"]:
            text = (f"'{r['name']}' changes simulated stated intent by {d['diff_pts']:+g} points vs baseline (paired 95% "
                    f"interval {d['lower_pts']:g} to {d['upper_pts']:g}).")
            rec(text, sid, supports=[f"cmp:{sid}"], uses=["models"])
        else:
            text = (f"No clear difference between '{r['name']}' and baseline ({d['diff_pts']:+g} points, paired 95% interval "
                    f"{d['lower_pts']:g} to {d['upper_pts']:g}): do not choose between them on this simulation.")
            rec(text, sid, contradicts=[f"cmp:{sid}"], uses=["models"])
    # 3. segment focus in the top scenario
    gaps = [x for x in (top_v["summary"].get("segment_gaps") or []) if not x["intervals_overlap"]]
    if gaps:
        x = gaps[0]
        text = (f"Focus first on {x['dimension']} = {x['high']} ({x['high_pct']}% simulated stated intent) rather than "
                f"{x['low']} ({x['low_pct']}%); the 95% intervals do not overlap.")
        rec(text, top_id, supports=_segment_nodes(g, top_id, x, outs[top_id]))
    # 4. top objection
    obj = (top_v["summary"].get("objections") or [])[:1]
    if obj:
        text = f"Address the top objection in '{top_v['brief']['scenario_name']}': {obj[0]['label']} ({obj[0]['pct']}% of agents)."
        rec(text, top_id, supports=[f"obj:{top_id}"] + [n["id"] for n in g.nodes if n["id"].startswith(f"react:{top_id}:")
                                                          and any(e["source"] == n["id"] and e["relation"] == "contradicts"
                                                                  for e in g.edges)])
    # 5. business case on the user's assumptions
    biz = ctx.get("business") or result.get("business")
    if biz and biz.get("rows"):
        first = next(r for r in biz["rows"] if r["rank"] == 1)
        g.node("biz", "assumption", f"Business case ranked by {biz['ranked_by']} on stated assumptions: not a market forecast",
               status="assumption")
        bn = g.node(f"bizout:{first['scenario_id']}", "model_output", f"'{first['name']}' {biz['ranked_by']} "
                    f"{first['value']} (low {first['low']}, high {first['high']}); {first['readiness']}", ref=first["scenario_id"],
                    status="assumption")
        g.edge(bn, "biz", "uses")
        text = (f"On the stated business assumptions, '{first['name']}' ranks first by {biz['ranked_by'].replace('_', ' ')} "
                + ("with a clear lead (its low case beats the runner-up's high case)." if biz.get("clear_winner")
                   else "but without a clear lead over the runner-up.") + f" Readiness: {first['readiness']}.")
        rec(text, first["scenario_id"], supports=[bn], uses=["biz"])
    # 6. the real-world test that would settle it
    text = (f"Next real-world test: offer '{top_v['brief']['scenario_name']}' to real customers"
            + (f" in {gaps[0]['dimension']} = {gaps[0]['high']}" if gaps else "")
            + " and measure actual purchases; this simulation measures stated intent of simulated people only.")
    rec(text, top_id, supports=[f"actual:{top_id}"], uses=["models", "social_model"])
    return {"run_id": run_id, "nodes": g.nodes, "edges": g.edges, "recommendations": recs}


def why(graph, recommendation_id):
    """The sub-graph behind one recommendation: every node reachable backwards from its node (for the
    'Why this recommendation?' view)."""
    rec = next(r for r in graph["recommendations"] if r["id"] == recommendation_id)
    into = {}
    for e in graph["edges"]:
        into.setdefault(e["target"], []).append(e)
        if e["relation"] in ("uses", "tested_in"):  # recommendation -> assumption: follow forwards too
            into.setdefault(e["source"], []).append({"source": e["target"], "target": e["source"], "relation": e["relation"]})
    keep, stack, edges = {rec["evidence_node_id"]}, [rec["evidence_node_id"]], []
    while stack:
        n = stack.pop()
        for e in into.get(n, []):
            edges.append(e)
            if e["source"] not in keep:
                keep.add(e["source"])
                stack.append(e["source"])
    return {"recommendation": rec, "nodes": [n for n in graph["nodes"] if n["id"] in keep], "edges": edges}

"""Excel and PowerPoint exports of a run (task M1-13, blueprint 7.12). Built only from stored structured results
(v1 tables); every sheet and slide says the results are simulated, and every measure keeps its status.
"""
import io
from datetime import datetime, timezone

from services.api.app import schemas as S
from services.api.app.db import get, list_
from services.api.app.db import models as M

NOTICE = "Simulated consumer reactions for screening, not a survey of real people."


def gather(s, run_id: str) -> dict:
    run = get(s, S.SimulationRun, run_id)
    row = s.get(M.SimulationRun, run_id)
    study = get(s, S.Study, run.study_id) if run.study_id else None
    scen = []
    for sid in run.scenario_ids:
        sc = get(s, S.Scenario, sid)
        res = get(s, S.ScenarioResult, run_id, sid)
        final = list_(s, S.AgentReaction, run_id=run_id, scenario_id=sid, round_number=run.rounds)
        counts = {}
        for r in final:
            if r.structured_response.stated_purchase_intent != "interested":
                for o in r.structured_response.objections:
                    if o != "none":
                        counts[o] = counts.get(o, 0) + 1
        scen.append({"id": sid, "name": sc.name if sc else sid, "scenario": sc, "result": res, "n": len(final),
                     "objections": sorted(counts.items(), key=lambda kv: -kv[1])})
    results = list_(s, S.AnalysisResult, run_id=run_id, order_by="id")
    return {"run": run, "study": study, "scenarios": scen, "results": results,
            "personas": list_(s, S.Persona, run_id=run_id, order_by="id"), "provenance": row.data_provenance,
            "recommendations": row.recommendations, "request": row.request}


def _title(f):
    return f["study"].title if f["study"] else str(f["request"].get("product", "Simulated study"))


def _ci(res):
    i = res.stated_intent_interval
    return f"{i.lower:g}-{i.upper:g}" if i else ""


# ------------------------------------------------------------------ Excel
def to_xlsx(f: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()

    def sheet(title, header, rows, first=False):
        ws = wb.active if first else wb.create_sheet(title)
        ws.title = title
        ws.append([NOTICE])
        ws["A1"].font = Font(italic=True)
        ws.append(header)
        for c in ws[2]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(r)
        return ws

    run = f["run"]
    v = run.versions
    sheet("About", ["Field", "Value"], [
        ["Study", _title(f)], ["Business problem", f["study"].business_problem if f["study"] else ""],
        ["Run", run.id], ["Engine", run.engine], ["Agents", run.sample_size], ["Word-of-mouth rounds", run.rounds],
        ["Seed", run.seed], ["Repeats", run.repeats], ["Dataset version", v.dataset], ["Behavioural model", v.behavioral_model],
        ["Social model", v.social_model], ["Confidence rubric", v.confidence_rubric], ["LLM model", v.llm_model],
        ["Exported", datetime.now(timezone.utc).isoformat(timespec="seconds")]], first=True)
    meas = ["interest_pct", "stated_intent_pct", "modelled_conversion_pct", "actual_purchases"]
    rows = []
    for x in f["scenarios"]:
        m, res = x["result"].measures, x["result"]
        rows.append([x["name"], x["scenario"].offer.price if x["scenario"] else None,
                     ", ".join(f"{k}={val}" for k, val in (x["scenario"].changed_variables.items() if x["scenario"] else [])),
                     *[getattr(m, k).value for k in meas], _ci(res), res.stability.sd if res.stability else None,
                     res.confidence.label, *[getattr(m, k).status for k in meas]])
    sheet("Scenarios", ["Scenario", "Price (EGP)", "Changed vs baseline", "Interest %", "Stated intent %",
                        "Modelled conversion %", "Actual purchases", "Stated intent 95% CI", "Repeat SD (points)",
                        "Confidence", "Interest status", "Stated intent status", "Conversion status", "Purchases status"], rows)
    name = {x["id"]: x["name"] for x in f["scenarios"]}
    seg = [r for r in f["results"] if r.metric_name == "stated_intent_pct" and r.segment_key != "all"]
    sheet("Segments", ["Scenario", "Segment", "Agents", "Stated intent %", "Status", "Method"],
          [[name.get(r.scenario_id, r.scenario_id), r.segment_key, r.n, r.metric_value, r.status, r.method] for r in seg])
    curve = sorted((r for r in f["results"] if r.metric_name.startswith("accept_pct@")),
                   key=lambda r: (r.scenario_id, float(r.metric_name.split("@")[1])))
    sheet("Pricing", ["Scenario", "Price (EGP)", "Agents accepting %", "Method"],
          [[name.get(r.scenario_id), float(r.metric_name.split("@")[1]), r.metric_value, r.method] for r in curve])
    sheet("Objections", ["Scenario", "Objection", "Agents", "% of agents (final round)"],
          [[x["name"], k, c, round(100 * c / max(x["n"], 1), 1)] for x in f["scenarios"] for k, c in x["objections"]])
    sheet("Persona facts", ["Persona (synthetic)", "Name (synthetic)", "Fact", "Value", "Status", "Source"],
          [[p.id, p.synthetic_name, fc.label, fc.value, fc.status, fc.source] for p in f["personas"] for fc in p.facts])
    sheet("Data sources", ["Fact", "Value", "Status", "Source", "URL"],
          [[d.get("fact"), str(d.get("value")), d.get("status"), d.get("source"), d.get("url")] for d in f["provenance"]])
    sheet("Recommendations", ["Recommendation (from structured results)"], [[r] for r in f["recommendations"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ PowerPoint
def to_pptx(f: dict, limitations: list[str]) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def slide(title):
        sl = prs.slides.add_slide(blank)
        tb = sl.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12.3), Inches(0.9)).text_frame
        tb.text = title
        tb.paragraphs[0].runs[0].font.size = Pt(28)
        tb.paragraphs[0].runs[0].font.bold = True
        ft = sl.shapes.add_textbox(Inches(0.5), Inches(6.9), Inches(12.3), Inches(0.4)).text_frame
        ft.text = NOTICE
        ft.paragraphs[0].runs[0].font.size = Pt(11)
        ft.paragraphs[0].runs[0].font.italic = True
        return sl

    def bullets(sl, lines, top=1.3, size=16):
        tf = sl.shapes.add_textbox(Inches(0.6), Inches(top), Inches(12.1), Inches(5.4)).text_frame
        tf.word_wrap = True
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"• {line}"
            p.font.size = Pt(size)

    def table(sl, header, rows, top=1.3):
        rows = rows[:14]
        t = sl.shapes.add_table(len(rows) + 1, len(header), Inches(0.5), Inches(top), Inches(12.3),
                                Inches(0.4 * (len(rows) + 1))).table
        for j, h in enumerate(header):
            t.cell(0, j).text = str(h)
        for i, r in enumerate(rows, 1):
            for j, val in enumerate(r):
                t.cell(i, j).text = "" if val is None else str(val)
                t.cell(i, j).text_frame.paragraphs[0].font.size = Pt(13)

    run, req = f["run"], f["request"]
    best = max(f["scenarios"], key=lambda x: x["result"].measures.stated_intent_pct.value or 0)

    s1 = slide(_title(f))
    bullets(s1, [f["study"].business_problem if f["study"] else str(req.get("business_question", "")),
                 f"{run.sample_size} simulated personas, {req.get('governorate')} ({req.get('area')}), {run.engine} engine, "
                 f"{run.rounds} word-of-mouth rounds, seed {run.seed}",
                 f"Scenarios: {', '.join(x['name'] for x in f['scenarios'])}", f"Run {run.id}"], top=1.5, size=20)
    table(slide("Results by scenario"),
          ["Scenario", "Interest %", "Stated intent %", "95% CI", "Modelled conversion % (assumption)", "Confidence"],
          [[x["name"], x["result"].measures.interest_pct.value, x["result"].measures.stated_intent_pct.value, _ci(x["result"]),
            x["result"].measures.modelled_conversion_pct.value, x["result"].confidence.label] for x in f["scenarios"]])
    seg = [r for r in f["results"] if r.scenario_id == best["id"] and r.metric_name == "stated_intent_pct" and r.segment_key != "all"]
    table(slide(f"Segments: {best['name']}"), ["Segment", "Agents", "Stated intent %"],
          [[r.segment_key, r.n, r.metric_value] for r in seg])
    table(slide(f"Top objections: {best['name']}"), ["Objection", "Agents", "% of agents"],
          [[k, c, round(100 * c / max(best["n"], 1), 1)] for k, c in best["objections"][:8]])
    bullets(slide("Recommendations (from structured results)"), f["recommendations"][:8], size=15)
    conf = best["result"].confidence
    bullets(slide("Confidence and limitations"), [f"Confidence for '{best['name']}': {conf.label} (rubric {conf.rubric})",
                                                   *conf.reasons, *limitations], size=13)
    srcs = sorted({(d.get("source"), d.get("status")) for d in f["provenance"]})
    bullets(slide("Data sources"), [f"{src} [{st}]" for src, st in srcs][:14], size=13)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()

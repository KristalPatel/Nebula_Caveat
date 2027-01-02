"""One file -> one record: extraction, template (match or draft), Week 2 rules, route."""
from __future__ import annotations
from contracts.helpers import present, missing
from contracts.schemas import DocField
from . import pipeline, templates as TP, llm as LLM
from .fields import ev

UNCERTAIN_BELOW = 0.85                       # same as policy.yaml
REQUIRED = {"receipt": ["total"], "fee": ["total"]}     # agree this list with B


def _number(v):
    try:
        return float(v) if "." in v else int(v)
    except (TypeError, ValueError):
        return v


def fee_sum_problem(fields: dict):
    """The fee lines must add up to the total."""
    fees = [v for k, v in fields.items() if k.endswith("_fee")]
    total = fields.get("total")
    if len(fees) < 2 or not all(isinstance(v, (int, float)) for v in fees + [total]):
        return None
    if abs(sum(fees) - total) <= 0.005:
        return None
    return f"Total does not match the sum of individual fees ({sum(fees)} vs {total})."


def temporary_route(record: dict):
    """Stand-in until trust/routing.py (B) exists."""
    reasons = []
    if not record["supported"]:
        reasons.append(f"unreadable_or_unsupported: {record['unsupported_reason']}")
    reasons += [f"rule_failed: {r}" for r in record["validation"]["failed_rules"]]
    reasons += [f"required_field_null: {n}" for n in record["missing_required"]]
    reasons += [f"uncertain_field: {n}" for n in record["uncertain_fields"]]
    reasons += record["template_notes"]
    return ("HUMAN_REVIEW" if reasons else "AUTO_ACCEPT"), reasons


def _router():
    try:
        from trust.routing import route_record       # B: route_record(record) -> (route, reasons)
        return route_record
    except ImportError:
        return temporary_route


def build(path, ask=None, use_cache: bool = True) -> dict:
    pages: list = []
    from trust.assess import assess_with_context     # imported here: trust already imports the pipeline
    res = pipeline.process(path, use_cache=use_cache, sink=pages)
    if not res.supported and str(path).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".pdf")):
        again: list = []                               # cleaning can ruin a clean image (as trust.report does)
        raw = pipeline.process(path, use_cache=use_cache, preprocess=False, sink=again)
        if raw.supported:
            res, pages = raw, again
            res.warnings.append("read without image preprocessing (the cleaned image was rejected)")
    lines = [l for p in pages for l in p.lines]
    notes, used, template, issue = [], None, None, None

    if lines and res.doc_type in (None, "receipt", "fee"):
        known = TP.load_all()
        template, ambiguous = TP.match(lines, known, "ACTIVE")
        if ambiguous:
            issue = "ambiguous"
            notes.append("ambiguous_template: the document resembles more than one template")
        elif template is None:
            waiting, _ = TP.match(lines, known, "DRAFT")
            issue = "draft" if waiting else "no_match"
            if waiting:                                  # one draft per format, no second LLM call
                notes.append(f"template_awaiting_approval: {waiting['template_id']}")
            elif any(any(c.isdigit() for c in l.text) for l in lines) and len(lines) >= 4:
                try:
                    new, problems = TP.draft(lines, res.source_name, ask)
                    issue = "draft" if new else "no_match"
                    notes.append(f"template_awaiting_approval: {new['template_id']}" if new else
                                 "template_rejected_by_check: " + "; ".join(problems[:3]))
                except LLM.LLMUnavailable as e:
                    notes.append(f"llm_unavailable: {e}")

    if template:
        page = pages[0]
        fields = []
        for name, got in TP.extract(template, lines).items():
            if got["value"] is None:
                x = missing(f"label '{template['fields'][name]['label']}' gave no value")
            else:
                x = present(got["raw"], got["value"], got["confidence"], "read with an approved template",
                            ev(page.page_no, got["line"].bbox, got["line"].text))
            fields.append(DocField(name=name, **x.model_dump()))
        res = res.model_copy(update={"fields": fields, "supported": True, "unsupported_reason": None,
                                     "doc_type": res.doc_type or "receipt"})
        used = {"id": template["template_id"], "version": template["version"]}

    headers = sum(l.text.lower().count("receipt") for l in lines if "cash" in l.text.lower())
    if headers >= 2 or len({f.value for f in res.fields if f.name == "total" and f.value}) >= 3:
        notes.append("multiple_receipts: this image seems to hold more than one receipt; upload them one at a time")
    have = {f.name for f in res.fields if f.value is not None}
    need = list(template["fields"]) if template else REQUIRED.get(res.doc_type, [])
    assessment = assess_with_context(res)
    # every failed rule counts, except R08 (reference number) on bills, which often have none
    failed = [r for r in assessment.rules if r.status == "fail" and not (r.rule_id == "R08" and res.doc_type == "receipt")]
    record = {
        "doc_id": res.doc_id, "source_name": res.source_name, "doc_type": res.doc_type,
        "supported": res.supported, "unsupported_reason": res.unsupported_reason,
        "fields": {f.name: _number(f.value) for f in res.fields},
        "confidence": {f.name: f.confidence for f in res.fields},
        "evidence": {f.name: f.evidence.model_dump(mode="json") for f in res.fields if f.evidence},
        "validation": {"status": "FAILED" if failed else "PASSED", "failed_rules": [r.rule_id for r in failed]},
        "conflicts": [r.message for r in failed] + [str(c.get("explanation") or c) for c in assessment.conflicts],
        "assessment_reasons": assessment.reasons, "template_issue": issue,
        "missing_required": [n for n in need if n not in have],
        "uncertain_fields": [f.name for f in res.fields if f.value is not None and f.confidence < UNCERTAIN_BELOW],
        "template": used, "template_notes": notes, "warnings": res.warnings,
        "extraction": res.model_dump(mode="json"),           # the full Week 2 output
    }
    problem = fee_sum_problem(record["fields"])
    if problem:
        record["validation"]["status"] = "FAILED"
        record["validation"]["failed_rules"].append("total_matches_fee_sum")
        record["conflicts"].append(problem)
    record["route"], record["route_reasons"] = _router()(record)
    return record

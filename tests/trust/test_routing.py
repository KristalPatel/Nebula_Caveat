from trust.routing import route_record


def test_clean_receipt_is_auto_accepted():
    record = {
        "supported": True,
        "doc_type": "receipt",
"fields": {"total": 693.0},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "AUTO_ACCEPT"
    assert reasons == []



def test_clean_fee_with_issuer_is_auto_accepted():
    record = {
        "supported": True,
        "doc_type": "fee",
        "fields": {"total": 10000},
        "extraction": {
            "issuer": {"value": "Chief Warden"}
        },
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "AUTO_ACCEPT"
    assert reasons == []


def test_fee_without_issuer_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "fee",
        "fields": {"total": 10000},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "required_field_null: issuer" in reasons


def test_receipt_without_total_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "required_field_null: total" in reasons


def test_unsupported_document_requires_human_review():
    record = {
        "supported": False,
        "unsupported_reason": "unknown_document_type",
        "doc_type": "unknown",
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert any("unsupported_document" in reason for reason in reasons)


def test_failed_validation_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {
            "status": "FAILED",
            "failed_rules": ["R15"],
        },
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "rule_failed: R15" in reasons


def test_document_with_conflict_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {"failed_rules": []},
        "conflicts": ["total conflicts with another document"],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "conflict: total conflicts with another document" in reasons


def test_uncertain_field_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": ["total"],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "uncertain_field: total" in reasons


def test_low_confidence_field_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "confidence": {"total": 0.70},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert any("low_confidence: total" in reason for reason in reasons)


def test_ambiguous_template_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": "ambiguous",
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "template_issue: ambiguous" in reasons


def test_no_matching_template_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": "no_match",
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "template_issue: no_match" in reasons


def test_draft_template_requires_human_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {"failed_rules": []},
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": "draft",
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "template_issue: draft" in reasons


def test_validation_failed_without_rule_details_requires_review():
    record = {
        "supported": True,
        "doc_type": "receipt",
        "fields": {"total": 693},
        "validation": {
            "status": "FAILED",
            "failed_rules": [],
        },
        "conflicts": [],
        "missing_required": [],
        "uncertain_fields": [],
        "template_issue": None,
    }

    route, reasons = route_record(record)

    assert route == "HUMAN_REVIEW"
    assert "validation_failed: document validation failed" in reasons

import pytest

from trust.policy import Policy, load_policy


def test_defaults():
    p = Policy()
    assert p.confidence_threshold == 0.85 and "venue" in p.critical_fields and p.known_issuers == ()


def test_repository_policy_file_loads_and_matches_defaults():
    assert load_policy("policy.yaml") == Policy()


def test_load_from_file(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("confidence_threshold: 0.9\nknown_issuers: [Dean (Academic)]\n", encoding="utf-8")
    p = load_policy(f)
    assert p.confidence_threshold == 0.9 and p.known_issuers == ("Dean (Academic)",)


@pytest.mark.parametrize("data", [{"confidence_threshold": 1.5}, {"confidence_threshold": -0.1},
                                  {"critical_fields": ["colour"]}, {"surprise": 1}])
def test_invalid_settings_are_rejected(data):
    with pytest.raises(ValueError):
        Policy.from_dict(data)


def test_non_mapping_file_is_rejected(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_policy(f)


def test_missing_policy_file_raises(tmp_path):
    with pytest.raises(OSError):
        load_policy(tmp_path / "nope.yaml")

"""llm_config.toml is read into checked settings; a mistake in it is named before a run starts."""

import pytest
from configs import CONFIG_TOML, config, config_text

from model_audit.config import ConfigError, Limits, read_config


def test_the_repo_s_audit_toml_is_read_as_written():
    assert read_config(CONFIG_TOML).text == CONFIG_TOML.read_text()


def test_limits_are_given_in_minutes_and_used_in_seconds():
    changed = config(
        {"steps": {"find_claims": {"calls": 7, "minutes": 1.5}}, "audit": {"minutes": 2}}
    )
    assert changed.steps.find_claims.limits == Limits(calls=7, seconds=90)
    assert changed.audit.limits.seconds == 120


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        (
            {"steps": {"check_claim": {"model": "glm-5-4"}}},
            "steps.check_claim.model: 'glm-5-4' is not under [models]",
        ),
        ({"steps": {"find_claims": {"calls": 0}}}, "steps.find_claims.calls: Input should be"),
        ({"audit": {"minutes": -1}}, "audit.minutes: Input should be greater than 0"),
        ({"audit": {"fix_rounds": 2.5}}, "audit.fix_rounds: Input should be a valid integer"),
        ({"audit": {"call_seconds": "600"}}, "audit.call_seconds: Input should be a valid number"),
        (
            {"steps": {"issues_for_authors": {"retry_reasoning": "xhigh"}}},
            "steps.issues_for_authors.retry_reasoning: Input should be 'low', 'medium' or 'high'",
        ),
        (
            {"models": {"glm-5-3": {"output_token": 1}}},
            "models.glm-5-3.output_token: Extra inputs are not permitted",
        ),
    ],
)
def test_a_mistake_is_named_with_its_place(tmp_path, changes, problem):
    path = tmp_path / "llm_config.toml"
    path.write_text(config_text(changes))
    with pytest.raises(ConfigError) as raised:
        read_config(path)
    assert str(raised.value).startswith(f"{path}: ") and problem in str(raised.value)


def test_a_missing_table_or_broken_toml_is_named(tmp_path):
    text = config_text()
    (tmp_path / "a.toml").write_text(text[: text.index("[audit]")])
    with pytest.raises(ConfigError, match="audit: Field required"):
        read_config(tmp_path / "a.toml")
    (tmp_path / "b.toml").write_text("calls = \n")
    with pytest.raises(ConfigError, match="not TOML"):
        read_config(tmp_path / "b.toml")

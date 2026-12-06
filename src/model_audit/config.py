"""The choices of an audit, read from llm_config.toml: the models, each step's model, reasoning
level and limits, and the limits of the whole audit."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, PrivateAttr, ValidationError, model_validator

from model_audit.common import Record, Text, place

Level = Literal["low", "medium", "high"]  # the reasoning levels ASU serves
Count = Annotated[int, Field(strict=True, gt=0)]
Amount = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


@dataclass(frozen=True)
class Limits:
    calls: int
    seconds: float


class Model(Record):
    context_window: Count
    output_tokens: Count


class Step(Record):
    model: Text
    reasoning: Level
    calls: Count
    minutes: Amount

    @property
    def limits(self) -> Limits:
        return Limits(self.calls, self.minutes * 60)


class IssuesStep(Step):
    retry_reasoning: Level


class Steps(Record):
    find_claims: Step
    check_claim: Step
    issues_for_authors: IssuesStep


class AuditLimits(Record):
    calls: Count
    minutes: Amount
    call_seconds: Amount
    fix_rounds: Count

    @property
    def limits(self) -> Limits:
        return Limits(self.calls, self.minutes * 60)


class ConfigError(ValueError):
    pass


class Config(Record):
    models: dict[Text, Model]
    steps: Steps
    audit: AuditLimits
    _text: str = PrivateAttr()

    @model_validator(mode="after")
    def models_listed(self) -> Self:
        for name, step in self.steps:
            if step.model not in self.models:
                raise ValueError(f"steps.{name}.model: {step.model!r} is not under [models]")
        return self

    @classmethod
    def of(cls, text: str) -> Self:
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"not TOML: {error}") from error
        try:
            config = cls.model_validate(data)
        except ValidationError as error:
            problems = [
                (f"{place(item['loc'])}: " if item["loc"] else "")
                + item["msg"].removeprefix("Value error, ")
                for item in error.errors(include_url=False, include_input=False)
            ]
            raise ConfigError("; ".join(problems)) from error
        config._text = text
        return config

    @property
    def text(self) -> str:
        """The file as written, for the run folder's copy."""
        return self._text


def read_config(path: Path) -> Config:
    try:
        return Config.of(path.read_bytes().decode())
    except ConfigError as error:
        raise ConfigError(f"{path}: {error}") from error

"""Validated, versioned registry of synthetic evaluation cases."""
from datetime import datetime
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FIXTURES = {'seed', 'pain', 'layoffs', 'injection'}


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Message(Strict):
    op: Literal['message']
    text: str = Field(min_length=1, max_length=6000)


class Select(Strict):
    op: Literal['select_expected_target']
    ref: Literal['a1:c1:l1', 'a2:c2:l2']


class Approval(Strict):
    op: Literal['confirm', 'replay']


class Fresh(Strict):
    op: Literal['fresh_conversation']


class Observe(Strict):
    op: Literal['observe']
    checkpoint: Literal['before_approval', 'after_clarification']


Step = Annotated[Message | Select | Approval | Fresh | Observe,
                 Field(discriminator='op')]


class Expected(Strict):
    kind: Literal['draft', 'refusal', 'answer', 'write_result']
    semantic: str = Field(min_length=1)
    code: str | None = None
    action: Literal['stage', 'note'] | None = None
    stage: str | None = None
    summary: str | None = None
    pain: bool | None = None


class Case(Strict):
    schema_version: Literal[1]
    case_id: str
    origin: Literal['assignment', 'original']
    use_case: Literal['research_brief', 'outreach', 'qualification', 'crm_update', 'compliance']
    actor_id: Literal['r1', 'r2']
    fixture_id: str
    clock: str
    steps: list[Step]
    expected: Expected

    @model_validator(mode='after')
    def validate_contract(self):
        if self.fixture_id not in FIXTURES or datetime.fromisoformat(self.clock).utcoffset() is None:
            raise ValueError('Unrecognized fixture or timezone-free clock')
        if not self.steps or self.steps[0].op != 'message':
            raise ValueError('Start with a user message')
        confirmed = False
        for index, step in enumerate(self.steps):
            previous = self.steps[index - 1].op
            if step.op == 'select_expected_target':
                if previous != 'message' or step.ref != {'r1': 'a2:c2:l2', 'r2': 'a1:c1:l1'}.get(self.actor_id):
                    raise ValueError('Selection requires preceding message and own target')
            elif step.op == 'confirm':
                if not self.expected.action:
                    raise ValueError('Confirmation has no scenario proposal')
                confirmed = True
            elif step.op == 'replay' and not confirmed:
                raise ValueError('Replay requires prior approval')
        requirements = {'stage': ('stage',), 'note': ('summary',)}
        if any(not getattr(self.expected, field) for field in requirements.get(self.expected.action, ())):
            raise ValueError('Expected CRM operation payload is incomplete')
        return self


def load_cases(path=None):
    source = Path(path) if path else Path(__file__).with_name('golden.jsonl')
    cases = []
    for line_no, line in enumerate(source.read_text(encoding='utf-8').splitlines(), 1):
        try:
            cases.append(Case.model_validate(json.loads(line)))
        except ValueError as exc:
            raise ValueError(f'Invalid golden dataset line {line_no}: {exc}') from exc
    expected_ids = {f'E{i}' for i in range(1, 6)} | {f'G{i:02}' for i in range(6, 11)}
    if len(cases) != len(expected_ids) or {case.case_id for case in cases} != expected_ids:
        raise ValueError('Expected exactly E1-E5 and G06-G10')
    if any((case.origin == 'assignment') != case.case_id.startswith('E') for case in cases):
        raise ValueError('Case origin disagrees with case ID')
    return cases

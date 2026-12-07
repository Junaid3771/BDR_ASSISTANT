from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class Login(Strict):
    username: str
    password: str

class TurnRequest(Strict):
    request_id: str | None = Field(default=None,min_length=8,max_length=64,pattern=r'^[a-zA-Z0-9_-]+$')

class Chat(TurnRequest):
    message: str = Field(min_length=1, max_length=6000)
    mode: Literal['live','demo'] = 'live'

    @field_validator('message')
    @classmethod
    def nonblank(cls,value):
        if not value.strip():raise ValueError('Message must not be blank.')
        return value.strip()

class Selection(TurnRequest):
    pending_id: str
    candidate_ref: str

class Confirmation(TurnRequest):
    proposal_id: str
    confirm: bool

class Prospect(Strict):
    company: str | None = Field(default=None,max_length=160)
    domain: str | None = Field(default=None,max_length=253)
    contact: str | None = Field(default=None,max_length=160)
    role: str | None = Field(default=None,max_length=120)

PublicTopic = Literal['news','profile','leadership','operations','technology','financial','expansion','layoffs']

class PublicSearchPlan(Strict):
    topic: PublicTopic | Literal['none']

class PublicSearchRefinement(Strict):
    approach: Literal['default','official','broader','stop']

class Search(Strict):
    queries: list[str] = Field(min_length=1, max_length=4)
    mode: Literal['live','demo'] = 'live'
    prospect: Prospect | None = None

class Stage(Strict):
    stage: str

class Note(Strict):
    summary: str = Field(min_length=1, max_length=4000)

class Task(Strict):
    lead_id: str
    due_at: str
    description: str = Field(min_length=1, max_length=2000)

class StageEdit(Stage):
    action: Literal['stage']

class NoteEdit(Note):
    action: Literal['note']

class TaskEdit(Strict):
    action: Literal['task']
    due_at: str = Field(max_length=40)
    description: str = Field(min_length=1, max_length=2000)

ChangeEdit = Annotated[StageEdit | NoteEdit | TaskEdit, Field(discriminator='action')]

class ProposalRevision(TurnRequest):
    proposal_id: str
    changes: list[ChangeEdit] = Field(min_length=1, max_length=3)

Workflow = Literal['research_brief','outreach','qualification','crm_update','compliance']

class Route(Strict):
    kind: Literal['smalltalk','conversation','task','clarification','refusal','out_of_scope','scope_clarification']
    workflow: Workflow
    reuse_target: bool
    reply: str
    rewrites: list[str] = Field(min_length=3, max_length=3)
    prospect: Prospect | None = None
    public_topic: PublicTopic = 'news'

class Matched(Strict):
    kind: Literal['matched']
    candidate_refs: list[str] = Field(min_length=1, max_length=1)

class Clarification(Strict):
    kind: Literal['clarification']
    reason: Literal['no_match','ambiguous','conflicting_details','missing_target']
    candidate_refs: list[str]
    question: str

Match = Annotated[Matched | Clarification, Field(discriminator='kind')]

class Claim(Strict):
    text: str
    sources: list[str] = Field(min_length=1)

class PainFinding(Strict):
    source: str = Field(min_length=1, max_length=120)
    quote: str = Field(min_length=8, max_length=4000)

class PainAssessment(Strict):
    status: Literal['confirmed', 'unconfirmed', 'conflicting', 'insufficient']
    findings: list[PainFinding] = Field(max_length=2)

class PublicContact(Strict):
    name: str | None = Field(default=None,max_length=160)
    sources: list[str] = Field(default_factory=list,max_length=5)

class Answer(Strict):
    title: str
    claims: list[Claim]
    open_questions: list[str]
    talking_points: list[Claim]

class Draft(Strict):
    channel: Literal['email','linkedin']
    subject: str = Field(max_length=200)
    greeting: str = Field(max_length=200)
    # Exact approved claim IDs, not free-form unsupported sales claims.
    claim_ids: list[Literal['handling','integrations','pilot']] = Field(max_length=3)
    closing_question: str = Field(max_length=500)

class CRMDraft(Draft):
    recap: str = Field(default='', max_length=600)
    activity_refs: list[str] = Field(default_factory=list, max_length=5)

class UpdateIntent(Strict):
    stage: str | None
    note: str | None
    due_at: str | None
    description: str | None
    clarification: str | None

class ToolArgs(Strict):
    id: str

class WebArgs(Strict):
    query: str = Field(min_length=1, max_length=200)

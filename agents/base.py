"""Base class for all planning agents implementing OPD properties."""

from abc import ABC, abstractmethod
from typing import AsyncIterator, TypeVar, Generic, Optional
from pydantic import BaseModel, Field
from shared.models.reasoning import AgentReasoningTrace, SATEntry, SATInputsObserved, AlternativeOption
from shared.models.guidance import PlannerGuidance
from datetime import datetime
import uuid

TInput = TypeVar("TInput")
TOutput = TypeVar("TOutput")


class AgentProgressEvent(BaseModel):
    """SSE-style progress event emitted during agent execution."""
    event_type: str  # "step_start" | "step_complete" | "complete" | "error"
    agent_id: str
    step_id: Optional[str] = None
    action: str
    confidence: Optional[float] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AgentResult(BaseModel, Generic[TOutput]):
    """Result of agent execution with reasoning trace."""
    output: TOutput
    confidence: float
    reasoning_trace: AgentReasoningTrace
    alternatives: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PlanningAgentBase(ABC, Generic[TInput, TOutput]):
    """Base class enforcing OPD (Observable, Predictable, Directable) properties."""
    
    agent_id: str = "base_agent"
    version: str = "0.1.0"
    
    @abstractmethod
    async def run(
        self,
        input_data: TInput,
        guidance: Optional[PlannerGuidance] = None,
    ) -> AgentResult[TOutput]:
        """Execute the agent. Returns AgentResult with output and reasoning trace."""
        raise NotImplementedError
    
    async def stream(
        self,
        input_data: TInput,
        guidance: Optional[PlannerGuidance] = None,
    ) -> AsyncIterator[AgentProgressEvent]:
        """Yield SSE progress events. Default: yield single complete event from run()."""
        result = await self.run(input_data, guidance)
        yield AgentProgressEvent(
            event_type="complete",
            agent_id=self.agent_id,
            step_id=None,
            action="complete",
            confidence=result.confidence,
        )
    
    def _make_sat_entry(
        self, 
        agent_id: str, 
        action: str, 
        interpretation: str,
        constraints_binding: list[str],
        alternatives: list[dict],
        selected_option_id: str, 
        selection_rationale: str,
        projected_outcome: str, 
        confidence: float,
        risk_flags: list[str]
    ) -> SATEntry:
        """Construct a SAT (Situation, Assessment, Tasks) entry for the reasoning trace."""
        return SATEntry(
            step_id=str(uuid.uuid4()),
            agent_id=agent_id,
            action=action,
            inputs_observed=SATInputsObserved(),
            interpretation=interpretation,
            constraints_binding=constraints_binding,
            alternatives_evaluated=[
                AlternativeOption(
                    option_id=a.get("option_id", str(uuid.uuid4())),
                    description=a.get("description", ""),
                    score=a.get("score", 0.0),
                    disqualifying_factors=a.get("disqualifying_factors", [])
                )
                for a in alternatives
            ],
            selected_option_id=selected_option_id,
            selection_rationale=selection_rationale,
            projected_outcome=projected_outcome,
            confidence=confidence,
            risk_flags=risk_flags,
        )

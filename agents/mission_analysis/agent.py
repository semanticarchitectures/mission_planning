"""Mission Analysis Agent - LLM-backed with rule-based fallback."""

import os
import json
from datetime import datetime
from typing import Optional
from agents.base import PlanningAgentBase, AgentResult
from shared.models import (
    PlanningInitiationPackage,
    MissionAnalysisOutput,
    PlannerGuidance,
    Task,
    CCIR,
    CCIRType,
    EvalCriterion,
    AgentReasoningTrace,
)


class MissionAnalysisAgent(PlanningAgentBase):
    """Agent for Step 2 of AFPP: Mission Analysis."""
    
    agent_id = "mission_analysis_v1"
    version = "0.1.0"
    
    async def run(
        self, 
        pip: PlanningInitiationPackage, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[MissionAnalysisOutput]:
        """Execute mission analysis using LLM if available, else rule-based."""
        if os.environ.get("ANTHROPIC_API_KEY"):
            return await self._llm_analyze(pip, guidance)
        else:
            return self._rule_based_analyze(pip, guidance)
    
    def _rule_based_analyze(
        self, 
        pip: PlanningInitiationPackage, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[MissionAnalysisOutput]:
        """Deterministic analysis for testing without API key."""
        
        # Extract facts from PIP
        facts = [
            f"Origin: {pip.routing.origin.icao}",
            f"Destination: {pip.routing.destination.icao}",
            f"Distance: {pip.routing.distance_nm:.0f} nm",
            f"Total payload: {pip.payload.total_weight_lbs:.0f} lbs",
            f"Earliest departure: {pip.timing.earliest_departure.isoformat()}",
            f"Required arrival: {pip.timing.required_arrival.isoformat()}",
            f"Aircraft authorized: {[str(a) for a in pip.available_assets.aircraft_types_authorized]}",
        ]
        
        assumptions = [
            "Weather conditions are VMC unless otherwise specified.",
            "All overflight clearances can be obtained prior to departure.",
            "Crew availability meets minimum crew rest requirements.",
        ]
        
        specified_tasks = [
            Task(
                description=f"Deliver {pip.payload.total_weight_lbs:.0f} lbs payload to {pip.routing.destination.icao}",
                task_type="SPECIFIED"
            ),
            Task(
                description=f"Depart {pip.routing.origin.icao} no earlier than {pip.timing.earliest_departure.isoformat()}",
                task_type="SPECIFIED"
            ),
            Task(
                description=f"Arrive {pip.routing.destination.icao} by {pip.timing.required_arrival.isoformat()}",
                task_type="SPECIFIED"
            ),
        ]
        
        implied_tasks = [
            Task(description="File flight plan with appropriate ATC agencies", task_type="IMPLIED"),
            Task(description="Obtain overflight clearances for all transit countries", task_type="IMPLIED"),
            Task(description="Coordinate fuel stop arrangements if required", task_type="IMPLIED"),
            Task(description="Ensure crew meets crew rest requirements before departure", task_type="IMPLIED"),
        ]
        
        essential_tasks = [
            Task(
                description=f"Deliver payload to {pip.routing.destination.icao} by deadline",
                task_type="ESSENTIAL"
            ),
        ]
        
        ccirs = [
            CCIR(
                ccir_type=CCIRType.PIR,
                question="Are overflight clearances available for all required countries?",
                associated_decision_point="Route finalization"
            ),
            CCIR(
                ccir_type=CCIRType.FFIR,
                question=f"Is aircraft of required type available at {pip.routing.origin.icao}?",
                associated_decision_point="Aircraft assignment"
            ),
            CCIR(
                ccir_type=CCIRType.EEI,
                question="What is the weather forecast along the planned route?",
                associated_decision_point="COA development"
            ),
        ]
        
        coa_eval_criteria = [
            EvalCriterion(
                description="On-time arrival", 
                weight=0.40,
                measurement_approach="Simulated arrival vs. required_arrival"
            ),
            EvalCriterion(
                description="Fuel efficiency", 
                weight=0.25,
                measurement_approach="Fuel remaining at destination vs. reserves"
            ),
            EvalCriterion(
                description="Risk level", 
                weight=0.20,
                measurement_approach="Risk score from risk assessment agent"
            ),
            EvalCriterion(
                description="Operational simplicity", 
                weight=0.15,
                measurement_approach="Number of legs and fuel stops"
            ),
        ]
        
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="rule_based_mission_analysis",
            interpretation=f"Transporting {pip.payload.total_weight_lbs:.0f} lbs over {pip.routing.distance_nm:.0f} nm with hard deadline {'enforced' if pip.timing.hard_deadline else 'not enforced'}.",
            constraints_binding=[c.id for c in pip.constraints],
            alternatives=[],
            selected_option_id="rule_based",
            selection_rationale="Rule-based analysis applied (no LLM API key available).",
            projected_outcome="Mission analysis complete; ready for COA development.",
            confidence=0.85,
            risk_flags=["Crew rest requirements must be validated during COA development."],
        )
        
        output = MissionAnalysisOutput(
            session_id="",  # caller fills this in
            specified_tasks=specified_tasks,
            implied_tasks=implied_tasks,
            essential_tasks=essential_tasks,
            constraints=pip.constraints,
            restraints=pip.restraints,
            ccirs=ccirs,
            facts=facts,
            assumptions=assumptions,
            problem_statement=f"Deliver {pip.payload.total_weight_lbs:.0f} lbs from {pip.routing.origin.icao} to {pip.routing.destination.icao} by {pip.timing.required_arrival.isoformat()}, complying with all constraints and restraints.",
            coa_evaluation_criteria=coa_eval_criteria,
            agent_reasoning=AgentReasoningTrace(steps=[sat_entry]),
        )
        
        return AgentResult(
            output=output, 
            confidence=0.85, 
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
    
    async def _llm_analyze(
        self, 
        pip: PlanningInitiationPackage, 
        guidance: Optional[PlannerGuidance] = None
    ) -> AgentResult[MissionAnalysisOutput]:
        """LLM-backed analysis using Anthropic API."""
        try:
            import anthropic
            client = anthropic.Anthropic()
            
            pip_summary = {
                "origin": pip.routing.origin.icao,
                "destination": pip.routing.destination.icao,
                "distance_nm": pip.routing.distance_nm,
                "payload_lbs": pip.payload.total_weight_lbs,
                "earliest_departure": pip.timing.earliest_departure.isoformat(),
                "required_arrival": pip.timing.required_arrival.isoformat(),
                "hard_deadline": pip.timing.hard_deadline,
                "constraints": [{"desc": c.description, "hard": c.hard} for c in pip.constraints],
                "restraints": [{"desc": r.description, "hard": r.hard} for r in pip.restraints],
                "aircraft_authorized": [str(a) for a in pip.available_assets.aircraft_types_authorized],
                "hq_guidance": pip.hq_guidance.commanders_initial_guidance if pip.hq_guidance else "",
            }
            
            schema = {
                "facts": ["string"],
                "assumptions": ["string"],
                "specified_tasks": [{"description": "string", "task_type": "SPECIFIED"}],
                "implied_tasks": [{"description": "string", "task_type": "IMPLIED"}],
                "essential_tasks": [{"description": "string", "task_type": "ESSENTIAL"}],
                "ccirs": [{"ccir_type": "PIR|FFIR|EEI", "question": "string", "associated_decision_point": "string"}],
                "problem_statement": "string",
                "coa_evaluation_criteria": [{"description": "string", "weight": 0.0, "measurement_approach": "string"}],
            }
            
            message = client.messages.create(
                model="claude-opus-4-6",
                max_tokens=4096,
                temperature=0.2,
                system=f"""You are the Mission Analysis Agent for an AI-assisted airlift mission planning system.
Your role is AFPP Step 2: analyze the Planning Initiation Package and produce structured output.
Return ONLY valid JSON matching this exact schema: {json.dumps(schema)}
Ensure weights in coa_evaluation_criteria sum to 1.0.
Be concise and precise. Focus on operationally relevant analysis.""",
                messages=[{"role": "user", "content": f"Analyze this mission: {json.dumps(pip_summary)}"}]
            )
            
            data = json.loads(message.content[0].text)
            
            # Fall back to rule-based and overlay LLM fields
            result = self._rule_based_analyze(pip, guidance)
            result.output.problem_statement = data.get("problem_statement", result.output.problem_statement)
            result.output.facts = data.get("facts", result.output.facts)
            result.output.assumptions = data.get("assumptions", result.output.assumptions)
            result.confidence = 0.90
            return result
            
        except Exception as e:
            # If LLM call fails, fall back to rule-based
            return self._rule_based_analyze(pip, guidance)

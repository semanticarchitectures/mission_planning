"""Natural Language Interface Agent."""

import os
import json
import re
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel, Field

from agents.base import PlanningAgentBase, AgentResult
from shared.models import (
    NLSessionContext,
    NLIntentType,
    ParsedIntent,
    PendingAction,
    ConversationTurn,
    CourseOfAction,
    PlanningInitiationPackage,
)
from shared.models.reasoning import AgentReasoningTrace, SATEntry, SATInputsObserved, AlternativeOption
import uuid


class NLInput(BaseModel):
    """Input to the NL Interface Agent."""
    text: str
    context: NLSessionContext
    pip: Optional[PlanningInitiationPackage] = None
    coas: list[CourseOfAction] = Field(default_factory=list)


class NLOutput(BaseModel):
    """Output from the NL Interface Agent."""
    response_text: str
    intent: ParsedIntent
    pending_action: Optional[PendingAction] = None
    action_executed: bool = False
    updated_context: NLSessionContext


class NLInterfaceAgent(PlanningAgentBase[NLInput, NLOutput]):
    """Agent for handling natural language planning input with confirm-before-commit pattern."""
    
    agent_id: str = "nl_interface_agent"
    version: str = "0.1.0"
    
    def _parse_intent_rule_based(self, text: str) -> NLIntentType:
        """Rule-based intent parser using keyword matching."""
        text_lower = text.lower().strip()
        
        # Confirmation/rejection first (these take priority)
        confirm_keywords = ["yes", "confirm", "approved", "proceed", "ok", "sure"]
        if any(kw in text_lower for kw in confirm_keywords):
            return NLIntentType.CONFIRM_ACTION
        
        reject_keywords = ["no ", "cancel", "reject", "nevermind", "don't", "dont"]
        if any(kw in text_lower for kw in reject_keywords):
            return NLIntentType.REJECT_ACTION
        
        # FRAGORD request (before timing since "time" is in fragord context)
        fragord_keywords = ["fragord", "replan", "change plan"]
        if any(kw in text_lower for kw in fragord_keywords):
            return NLIntentType.REQUEST_FRAGORD
        
        # Query COA (check before timing to avoid matching "why")
        query_keywords = ["why ", "explain", "reason", "rationale"]
        if any(kw in text_lower for kw in query_keywords):
            return NLIntentType.QUERY_COA
        
        # Timing-related
        timing_keywords = ["takeoff", "depart", "departure time", "earliest", "departure to"]
        if any(kw in text_lower for kw in timing_keywords):
            return NLIntentType.UPDATE_TIMING
        
        # Payload-related
        payload_keywords = ["payload", "cargo", "weight", "lbs", "kg", "load"]
        if any(kw in text_lower for kw in payload_keywords):
            return NLIntentType.UPDATE_PIP
        
        # Select COA
        select_keywords = ["select coa", "choose coa", "go with coa", "select ", "pick"]
        if any(kw in text_lower for kw in select_keywords):
            return NLIntentType.SELECT_COA
        
        # Summary/status
        summary_keywords = ["summary", "status", "what is the plan", "current plan", "recap"]
        if any(kw in text_lower for kw in summary_keywords):
            return NLIntentType.REQUEST_SUMMARY
        
        return NLIntentType.UNKNOWN
    
    def _parse_intent_llm(self, text: str) -> Optional[ParsedIntent]:
        """LLM-backed intent parser using Claude Sonnet."""
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
            
            schema = {
                "intent_type": "string",
                "confidence": 0.0,
                "extracted_fields": {},
                "interpretation": "string"
            }
            
            message = client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=500,
                temperature=0.1,
                system="""You are a planning assistant that parses user intent from natural language mission planning input.
                
Intent types: UPDATE_PIP, QUERY_COA, UPDATE_TIMING, SELECT_COA, REQUEST_SUMMARY, REQUEST_FRAGORD, CONFIRM_ACTION, REJECT_ACTION, UNKNOWN

Return a JSON object with: intent_type, confidence (0.0-1.0), extracted_fields (dict), interpretation (one-sentence explanation)""",
                messages=[
                    {
                        "role": "user",
                        "content": f"Parse this planning input: '{text}'"
                    }
                ]
            )
            
            response_text = message.content[0].text
            # Try to extract JSON
            import json
            try:
                data = json.loads(response_text)
                return ParsedIntent(
                    intent_type=NLIntentType[data.get("intent_type", "UNKNOWN")],
                    confidence=float(data.get("confidence", 0.5)),
                    extracted_fields=data.get("extracted_fields", {}),
                    raw_input=text,
                    interpretation=data.get("interpretation", "")
                )
            except (json.JSONDecodeError, KeyError):
                return None
        except Exception:
            return None
    
    async def run(
        self,
        input_data: NLInput,
        guidance=None,
    ) -> AgentResult[NLOutput]:
        """Execute NL interface agent."""
        text = input_data.text.strip()
        context = input_data.context
        pip = input_data.pip
        coas = input_data.coas or []
        
        # Try LLM first if API key is available
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        intent = None
        if api_key:
            intent = self._parse_intent_llm(text)
        
        # Fall back to rule-based
        if intent is None:
            intent_type = self._parse_intent_rule_based(text)
            intent = ParsedIntent(
                intent_type=intent_type,
                confidence=0.8 if intent_type != NLIntentType.UNKNOWN else 0.1,
                extracted_fields={},
                raw_input=text,
                interpretation=f"Recognized as {intent_type.value}"
            )
        
        response_text = ""
        pending_action = None
        action_executed = False
        
        # Handle confirmation of existing pending actions
        if intent.intent_type == NLIntentType.CONFIRM_ACTION:
            if context.pending_confirmations:
                pending = context.pending_confirmations[0]
                response_text = f"Action confirmed: {pending.description}"
                action_executed = True
                context.pending_confirmations = context.pending_confirmations[1:]
            else:
                response_text = "No pending actions to confirm."
        
        # Handle rejection of pending actions
        elif intent.intent_type == NLIntentType.REJECT_ACTION:
            if context.pending_confirmations:
                context.pending_confirmations = context.pending_confirmations[1:]
                response_text = "Action cancelled."
            else:
                response_text = "No pending actions to cancel."
        
        # Handle timing updates
        elif intent.intent_type == NLIntentType.UPDATE_TIMING:
            # Try to extract time from input
            time_str = self._extract_time(text)
            description = f"Update earliest_departure to {time_str}" if time_str else "Update departure time"
            
            pending_action = PendingAction(
                action_type="update_timing",
                description=description,
                payload={"field": "earliest_departure", "value": time_str or "TBD"}
            )
            context.pending_confirmations.append(pending_action)
            response_text = f"I'll {description}. Confirm? (yes/no)"
        
        # Handle PIP updates
        elif intent.intent_type == NLIntentType.UPDATE_PIP:
            weight_str = self._extract_weight(text)
            description = f"Update payload weight to {weight_str} lbs" if weight_str else "Update payload"
            
            pending_action = PendingAction(
                action_type="update_pip_field",
                description=description,
                payload={"field": "payload.total_weight_lbs", "value": weight_str or "TBD"}
            )
            context.pending_confirmations.append(pending_action)
            response_text = f"I'll {description}. Confirm? (yes/no)"
        
        # Handle COA queries
        elif intent.intent_type == NLIntentType.QUERY_COA:
            response_text = self._generate_coa_explanation(context, coas)
        
        # Handle COA selection
        elif intent.intent_type == NLIntentType.SELECT_COA:
            coa_id = self._extract_coa_id(text)
            description = f"Select COA {coa_id}"
            
            pending_action = PendingAction(
                action_type="select_coa",
                description=description,
                payload={"coa_id": coa_id}
            )
            context.pending_confirmations.append(pending_action)
            response_text = f"I'll {description}. Confirm? (yes/no)"
        
        # Handle summary requests
        elif intent.intent_type == NLIntentType.REQUEST_SUMMARY:
            response_text = self._generate_summary(context, pip, coas)
        
        # Handle FRAGORD requests
        elif intent.intent_type == NLIntentType.REQUEST_FRAGORD:
            description = "Generate FRAGORD to replan mission"
            
            pending_action = PendingAction(
                action_type="request_fragord",
                description=description,
                payload={"reason": "Replanning requested via NL interface"}
            )
            context.pending_confirmations.append(pending_action)
            response_text = f"I'll {description}. Confirm? (yes/no)"
        
        # Handle unknown input
        else:
            response_text = ("I didn't understand that. Try:\n"
                           "- 'Update takeoff to 0600Z'\n"
                           "- 'Why was Lajes selected?'\n"
                           "- 'Select COA_A'\n"
                           "- 'What is the plan status?'")
        
        # Add turn to history
        context.conversation_history.append(ConversationTurn(
            role="planner",
            content=text,
            timestamp=datetime.utcnow()
        ))
        context.conversation_history.append(ConversationTurn(
            role="system",
            content=response_text,
            timestamp=datetime.utcnow()
        ))
        context.updated_at = datetime.utcnow()
        
        # Create SAT entry
        sat_entry = self._make_sat_entry(
            agent_id=self.agent_id,
            action="nl_intent_parsing",
            interpretation=intent.interpretation,
            constraints_binding=[],
            alternatives=[],
            selected_option_id=str(intent.intent_type),
            selection_rationale=f"Rule-based parser confidence: {intent.confidence:.2f}",
            projected_outcome="Intent recognized and action queued (if applicable)",
            confidence=intent.confidence,
            risk_flags=[]
        )
        
        output = NLOutput(
            response_text=response_text,
            intent=intent,
            pending_action=pending_action,
            action_executed=action_executed,
            updated_context=context
        )
        
        return AgentResult(
            output=output,
            confidence=intent.confidence,
            reasoning_trace=AgentReasoningTrace(steps=[sat_entry])
        )
    
    def _extract_time(self, text: str) -> Optional[str]:
        """Extract a time value from text (e.g., '0600Z')."""
        # Look for patterns like 0600Z, 06:00Z, etc.
        match = re.search(r'(\d{2,4}Z?)', text)
        if match:
            return match.group(1)
        return None
    
    def _extract_weight(self, text: str) -> Optional[str]:
        """Extract a weight value from text."""
        match = re.search(r'(\d+,?\d*)\s*(lbs?|kg|pounds?)', text)
        if match:
            return match.group(1).replace(',', '')
        return None
    
    def _extract_coa_id(self, text: str) -> str:
        """Extract COA designator from text (e.g., 'COA_A')."""
        match = re.search(r'(COA[_\s]?[A-Z0-9]+)', text, re.IGNORECASE)
        if match:
            return match.group(1).replace(' ', '_').upper()
        return "COA_A"
    
    def _generate_coa_explanation(self, context: NLSessionContext, coas: list[CourseOfAction]) -> str:
        """Generate explanation of current COA selection."""
        if not context.active_coa_id:
            return "No COA is currently selected."
        
        for coa in coas:
            if coa.id == context.active_coa_id:
                explanation = coa.concept_of_operations or f"COA {coa.designator} selected"
                if coa.agent_reasoning and coa.agent_reasoning.steps:
                    reason = coa.agent_reasoning.steps[0].selection_rationale
                    return f"{explanation}\n\nRationale: {reason}"
                return explanation
        
        return f"COA {context.active_coa_id} selected but details not available."
    
    def _generate_summary(self, context: NLSessionContext, pip: Optional[PlanningInitiationPackage], coas: list[CourseOfAction]) -> str:
        """Generate a summary of current plan status."""
        lines = ["MISSION PLAN SUMMARY:"]
        
        if pip:
            lines.append(f"- Origin: {pip.routing.origin.icao}")
            lines.append(f"- Destination: {pip.routing.destination.icao}")
            lines.append(f"- Payload: {pip.payload.total_weight_lbs:.0f} lbs")
            lines.append(f"- Earliest Departure: {pip.timing.earliest_departure.strftime('%Y-%m-%d %H:%M')}Z")
            lines.append(f"- Required Arrival: {pip.timing.required_arrival.strftime('%Y-%m-%d %H:%M')}Z")
        
        if context.active_coa_id and coas:
            for coa in coas:
                if coa.id == context.active_coa_id:
                    lines.append(f"- Selected COA: {coa.designator} (v{coa.version})")
                    lines.append(f"  Status: {coa.status}")
                    if coa.legs:
                        lines.append(f"  Legs: {len(coa.legs)}")
                    break
        
        lines.append(f"- Pending Actions: {len(context.pending_confirmations)}")
        
        return "\n".join(lines)

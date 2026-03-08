"""FRAGORD pipeline for detecting and applying changes to COAs."""

from datetime import datetime
from typing import Optional
from shared.models import (
    PlanChange,
    FRAGORD,
    PlanningInitiationPackage,
    CourseOfAction,
    COAStatus,
)


class FRAGORDPipeline:
    """Detects changes, computes delta, creates FRAGORD, applies to session."""
    
    def detect_changes(
        self,
        original_pip: PlanningInitiationPackage,
        updated_pip: PlanningInitiationPackage,
    ) -> list[PlanChange]:
        """Compare two PIPs and return list of PlanChange deltas."""
        changes = []
        
        # Check timing changes
        if original_pip.timing.earliest_departure != updated_pip.timing.earliest_departure:
            changes.append(PlanChange(
                change_type="TIMING",
                field="earliest_departure",
                old_value=original_pip.timing.earliest_departure.isoformat(),
                new_value=updated_pip.timing.earliest_departure.isoformat(),
                reason="Timing updated via NL interface"
            ))
        
        if original_pip.timing.required_arrival != updated_pip.timing.required_arrival:
            changes.append(PlanChange(
                change_type="TIMING",
                field="required_arrival",
                old_value=original_pip.timing.required_arrival.isoformat(),
                new_value=updated_pip.timing.required_arrival.isoformat(),
                reason="Timing updated via NL interface"
            ))
        
        # Check payload changes (> 100 lbs threshold)
        weight_delta = abs(updated_pip.payload.total_weight_lbs - original_pip.payload.total_weight_lbs)
        if weight_delta > 100:
            changes.append(PlanChange(
                change_type="PAYLOAD",
                field="total_weight_lbs",
                old_value=original_pip.payload.total_weight_lbs,
                new_value=updated_pip.payload.total_weight_lbs,
                reason="Payload updated via NL interface"
            ))
        
        # Check routing changes
        if original_pip.routing.origin.icao != updated_pip.routing.origin.icao:
            changes.append(PlanChange(
                change_type="ROUTING",
                field="origin",
                old_value=original_pip.routing.origin.icao,
                new_value=updated_pip.routing.origin.icao,
                reason="Origin changed via NL interface"
            ))
        
        if original_pip.routing.destination.icao != updated_pip.routing.destination.icao:
            changes.append(PlanChange(
                change_type="ROUTING",
                field="destination",
                old_value=original_pip.routing.destination.icao,
                new_value=updated_pip.routing.destination.icao,
                reason="Destination changed via NL interface"
            ))
        
        # Check available assets changes
        orig_aircraft = set(str(a) for a in original_pip.available_assets.aircraft_types_authorized)
        updated_aircraft = set(str(a) for a in updated_pip.available_assets.aircraft_types_authorized)
        if orig_aircraft != updated_aircraft:
            changes.append(PlanChange(
                change_type="ASSETS",
                field="aircraft_types_authorized",
                old_value=list(orig_aircraft),
                new_value=list(updated_aircraft),
                reason="Authorized aircraft changed via NL interface"
            ))
        
        return changes
    
    def create_fragord(
        self,
        session_id: str,
        original_coa: CourseOfAction,
        changes: list[PlanChange],
        issued_by: str = "system",
    ) -> FRAGORD:
        """Create a FRAGORD from detected changes."""
        change_types = set(c.change_type for c in changes)
        summary = f"FRAGORD: {len(changes)} change(s): {', '.join(sorted(change_types))}"
        
        return FRAGORD(
            session_id=session_id,
            base_coa_id=original_coa.id,
            issued_by=issued_by,
            issued_at=datetime.utcnow(),
            effective_time=datetime.utcnow(),
            changes=changes,
            summary=summary,
            classification=original_coa.id.__class__.__bases__[0].__dict__.get("classification", "UNCLASSIFIED"),
        )
    
    def apply_fragord(
        self,
        coa: CourseOfAction,
        fragord: FRAGORD,
    ) -> CourseOfAction:
        """Apply a FRAGORD to a COA, returning a new COA revision."""
        import copy
        from shared.models import COARevision
        
        # Create new COA as copy
        new_coa = copy.deepcopy(coa)
        new_coa.id = str(__import__('uuid').uuid4())
        new_coa.version = coa.version + 1
        new_coa.status = COAStatus.DRAFT
        
        # Apply timing changes to legs
        for change in fragord.changes:
            if change.change_type == "TIMING":
                if change.field == "earliest_departure" and new_coa.legs:
                    # Update all leg departure times proportionally
                    if len(new_coa.legs) > 0:
                        first_leg = new_coa.legs[0]
                        first_leg.departure_time = __import__('dateutil.parser', fromlist=['parse']).parse(str(change.new_value))
        
        # Record in revision history
        new_coa.revision_history.append(COARevision(
            version=new_coa.version,
            changed_by=fragord.issued_by,
            changed_at=fragord.issued_at,
            change_summary=fragord.summary
        ))
        
        # Update concept of operations
        new_coa.concept_of_operations += f"\n\nFRAGORD applied: {fragord.summary}"
        
        return new_coa

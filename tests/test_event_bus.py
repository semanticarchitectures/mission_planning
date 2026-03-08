"""Tests for the event bus."""

import asyncio
import pytest

from apps.planning_api.event_bus import event_bus, PlanningEvent


@pytest.mark.asyncio
async def test_publish_subscribe():
    """Test basic publish/subscribe."""
    session_id = "test_session_1"
    q = event_bus.subscribe(session_id)
    
    event = PlanningEvent(
        event_type="test_event",
        session_id=session_id,
        payload={"test": "data"}
    )
    
    await event_bus.publish(event)
    
    # Receive the event
    received_event = await asyncio.wait_for(q.get(), timeout=1.0)
    assert received_event.event_type == "test_event"
    assert received_event.session_id == session_id
    assert received_event.payload == {"test": "data"}
    
    event_bus.unsubscribe(session_id, q)


@pytest.mark.asyncio
async def test_multiple_subscribers():
    """Test multiple subscribers receive the same event."""
    session_id = "test_session_2"
    q1 = event_bus.subscribe(session_id)
    q2 = event_bus.subscribe(session_id)
    
    event = PlanningEvent(
        event_type="multi_event",
        session_id=session_id,
        payload={"data": "test"}
    )
    
    await event_bus.publish(event)
    
    # Both queues should receive the event
    received1 = await asyncio.wait_for(q1.get(), timeout=1.0)
    received2 = await asyncio.wait_for(q2.get(), timeout=1.0)
    
    assert received1.event_type == "multi_event"
    assert received2.event_type == "multi_event"
    
    event_bus.unsubscribe(session_id, q1)
    event_bus.unsubscribe(session_id, q2)


@pytest.mark.asyncio
async def test_queue_full_no_crash():
    """Test that full queue doesn't crash."""
    session_id = "test_session_3"
    q = event_bus.subscribe(session_id)
    
    # Fill the queue to maxsize (100)
    for i in range(100):
        event = PlanningEvent(
            event_type=f"event_{i}",
            session_id=session_id,
            payload={"num": i}
        )
        await event_bus.publish(event)
    
    # Publish one more when full (should be silently dropped)
    event = PlanningEvent(
        event_type="overflow",
        session_id=session_id,
        payload={"overflow": True}
    )
    await event_bus.publish(event)
    
    # Should not raise an exception
    event_bus.unsubscribe(session_id, q)


@pytest.mark.asyncio
async def test_unsubscribe_stops_delivery():
    """Test that unsubscribe stops delivery."""
    session_id = "test_session_4"
    q = event_bus.subscribe(session_id)
    
    event_bus.unsubscribe(session_id, q)
    
    # Publish an event after unsubscribe
    event = PlanningEvent(
        event_type="test_event",
        session_id=session_id,
        payload={"test": "data"}
    )
    await event_bus.publish(event)
    
    # Queue should be empty
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(q.get(), timeout=0.1)

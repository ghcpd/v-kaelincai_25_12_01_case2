"""
Mock external calendar service interfaces with transient failures and timeouts for testing.
"""
from __future__ import annotations

import asyncio
from typing import Dict


class TransientCalendarError(Exception):
    pass


class CalendarTimeout(Exception):
    pass


class MockCalendar:
    def __init__(self):
        self._calls = 0
        self.fail_first_n = 0
        self.timeout_first_n = 0
        self.fail_permanent = False

    async def create_calendar_event(self, payload: Dict):
        self._calls += 1
        if self._calls <= self.timeout_first_n:
            await asyncio.sleep(2.0)  # simulate blocking beyond timeout
            raise CalendarTimeout("Simulated timeout")
        if self._calls <= self.fail_first_n:
            raise TransientCalendarError("Simulated transient failure")
        if self.fail_permanent:
            raise Exception("Permanent failure")
        # return a mock calendar id placed in payload
        payload["calendar_id"] = f"cal_{self._calls}"
        return {"calendar_id": payload["calendar_id"]}


# re-expose functions for the app to import
calendar_client = MockCalendar()


async def create_calendar_event(payload: Dict):
    return await calendar_client.create_calendar_event(payload)


# Config helpers used by tests

def reset_client():
    calendar_client._calls = 0
    calendar_client.fail_first_n = 0
    calendar_client.timeout_first_n = 0
    calendar_client.fail_permanent = False

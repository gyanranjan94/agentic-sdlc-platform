import asyncio
from typing import Literal

from pydantic import BaseModel, Field

Behavior = Literal["strict", "ignore-invalid"]


class Draft(BaseModel):
    story: str = Field(min_length=1, max_length=800)
    acceptance_tests: list[str] = Field(min_length=1, max_length=8)
    citations: list[str]
    behavior: Behavior


class DemoModel:
    async def draft(self, requirement: str, sources: list[dict]) -> Draft:
        return Draft(
            story="As a support operator, I want to filter tickets by status so I can focus on the right queue.",
            acceptance_tests=[
                "The open filter returns T-100 and T-102 in that order.",
                "The closed filter returns T-101.",
                "Omitting the filter returns all tickets in the original order.",
                "An unsupported status raises ValueError.",
            ],
            citations=[source["source_id"] for source in sources],
            behavior="strict",
        )


class ADKModel:
    def __init__(self, model: str):
        self.model = model

    async def draft(self, requirement: str, sources: list[dict]) -> Draft:
        from google.adk.agents import Agent
        from google.adk.runners import InMemoryRunner
        from google.genai import types

        agent = Agent(
            name="ticket_story",
            model=self.model,
            instruction=(
                "Draft a ticket status filter story and acceptance tests from the supplied policies. "
                "Cite policy IDs. Select the strict behavior when policies require errors for "
                "unsupported statuses. Return only the structured draft. Never alter repository files."
            ),
            output_schema=Draft,
        )
        runner = InMemoryRunner(agent=agent, app_name="sdlc")
        async with asyncio.timeout(45), runner:
            session = await runner.session_service.create_session(app_name="sdlc", user_id="demo")
            message = types.Content(
                role="user", parts=[types.Part(text=f"Requirement: {requirement}\nPolicies: {sources}")]
            )
            async for event in runner.run_async(
                user_id="demo", session_id=session.id, new_message=message
            ):
                if event.is_final_response() and event.content:
                    for part in event.content.parts or []:
                        if part.text and not part.thought:
                            return Draft.model_validate_json(part.text)
        raise ValueError("ADK returned no structured draft")

import uuid
from dataclasses import dataclass
from functools import lru_cache

from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompt_loader import load_prompt
from app.agent.tools import TOOLS
from app.core.config import get_settings
from app.llm.provider import LLMNotConfiguredError, LLMProvider


@dataclass
class AgentDeps:
    db: AsyncSession
    user_id: uuid.UUID
    llm: LLMProvider


def build_agent(model: Model) -> Agent[AgentDeps, str]:
    return Agent(model, deps_type=AgentDeps, instructions=load_prompt("main_agent"), tools=TOOLS)


@lru_cache
def get_agent() -> Agent[AgentDeps, str]:
    settings = get_settings()
    if not (settings.llm_base_url and settings.llm_api_key and settings.llm_model):
        raise LLMNotConfiguredError("LLM is not configured")
    provider = OpenAIProvider(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    return build_agent(OpenAIChatModel(settings.llm_model, provider=provider))

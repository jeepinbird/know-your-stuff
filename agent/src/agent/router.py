"""Complexity router — classifies questions to select model and step budget."""

import json
import logging

from pydantic import BaseModel

from ..config import settings

logger = logging.getLogger(__name__)

ROUTER_PROMPT = """You are a question classifier. Analyze the user's question and return a JSON object with:
- complexity: "trivial" | "simple" | "moderate" | "complex"
- max_steps: number of tool-use steps the agent should be allowed
- reasoning: brief explanation of your classification

Classification guide:
- trivial (max_steps: 4): greetings, acknowledgments, single-fact lookups
- simple (max_steps: 8): single concept, answer likely in one file
- moderate (max_steps: 15): multi-concept, comparisons, 2-5 file reads needed
- complex (max_steps: 25): deep analysis, cross-referencing many files, architecture questions

Return ONLY valid JSON, no markdown."""

COMPLEXITY_DEFAULTS = {
    "trivial": {"max_steps": 4, "model_attr": "router_model_trivial"},
    "simple": {"max_steps": 8, "model_attr": "router_model_simple"},
    "moderate": {"max_steps": 15, "model_attr": "router_model_moderate"},
    "complex": {"max_steps": 25, "model_attr": "router_model_complex"},
}


class RoutingResult(BaseModel):
    complexity: str = "moderate"
    max_steps: int = 15
    model: str = ""
    reasoning: str = ""


async def route_question(client, question: str, *, has_history: bool = False) -> RoutingResult:
    """Classify a question's complexity and select the appropriate model + step budget."""
    try:
        response = await client.chat.completions.create(
            model=settings.router_model,
            messages=[
                {"role": "system", "content": ROUTER_PROMPT},
                {"role": "user", "content": question},
            ],
            response_format={"type": "json_object"},
            max_tokens=200,
            temperature=0,
        )
        data = json.loads(response.choices[0].message.content)

        complexity = data.get("complexity", "moderate")
        if complexity not in COMPLEXITY_DEFAULTS:
            complexity = "moderate"

        # Follow-ups need at least "simple" — even a short question like
        # "tell me more" requires context awareness and likely a re-search.
        if has_history and complexity == "trivial":
            complexity = "simple"

        defaults = COMPLEXITY_DEFAULTS[complexity]
        model = getattr(settings, defaults["model_attr"], "") or settings.default_model

        return RoutingResult(
            complexity=complexity,
            max_steps=data.get("max_steps", defaults["max_steps"]),
            model=model,
            reasoning=data.get("reasoning", ""),
        )
    except Exception as e:
        logger.warning("Router failed, using moderate defaults: %s", e)
        return RoutingResult(
            complexity="moderate",
            max_steps=15,
            model=settings.default_model,
            reasoning="Router fallback",
        )

"""POST /api/agent/turn: one model call per request. The browser owns the loop and the
transcript; the workflow is compiled as the user, and the model is called as the app's
service principal, which is the only thing that identity does."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .agent import AgentTurnRequest, AgentTurnResponse, agent_turn
from .catalog import get_catalog
from .identity import UserContext, app_client, user_context
from .llm import ModelClient, ModelError
from .routes import compile_for
from .settings import load_settings

agent_api = APIRouter(prefix="/api")


@agent_api.post("/agent/turn")
def turn(req: AgentTurnRequest, user: UserContext = Depends(user_context)) -> AgentTurnResponse:
    s = load_settings()
    compiled = compile_for(req.workflow, user)
    model = ModelClient(app_client(), s.serving_endpoint, s.fallback_endpoint)
    try:
        return agent_turn(req, catalog=get_catalog(), compiled=compiled, model=model)
    except ModelError as e:
        raise HTTPException(502, f"The model endpoint failed: {e}")

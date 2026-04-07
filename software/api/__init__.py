"""
@file      __init__.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Public entry point for the agent control API package.

Import AgentAPI directly so callers can do: from api import AgentAPI.

@dependencies
- .agent_api (AgentAPI)
"""
from .agent_api import AgentAPI

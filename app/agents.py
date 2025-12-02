from __future__ import annotations

import asyncio
import logging
import threading
from typing import Callable, Tuple

import httpx
import nest_asyncio
import uvicorn
from a2a.client import ClientConfig, ClientFactory, create_text_message_object
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill, TransportProtocol
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from google.adk.a2a.executor.a2a_agent_executor import (
    A2aAgentExecutor,
    A2aAgentExecutorConfig,
)
from google.adk.agents import LlmAgent
from google.adk.artifacts import InMemoryArtifactService
from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

from .config import load_environment, require_env
from .db import init_database

nest_asyncio.apply()
logger = logging.getLogger(__name__)


def _make_remote_tool(target_url: str, label: str) -> Callable[[str], str]:
    def tool(query: str) -> str:
        logger.info("Router -> %s: %s", label, query)
        return _sync_send(target_url, query)

    tool.__name__ = f"ask_{label.lower().replace(' ', '_')}"
    return tool


async def _a2a_send(url: str, text: str) -> str:
    timeout = httpx.Timeout(timeout=300.0, connect=10.0, read=300.0, write=10.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(f"{url}{AGENT_CARD_WELL_KNOWN_PATH}")
        resp.raise_for_status()
        card = AgentCard(**resp.json())
        config = ClientConfig(
            httpx_client=client,
            supported_transports=[TransportProtocol.jsonrpc, TransportProtocol.http_json],
            use_client_preference=True,
        )
        a2a_client = ClientFactory(config).create(card)
        responses = []
        async for message in a2a_client.send_message(create_text_message_object(content=text)):
            responses.append(message)
        if responses and isinstance(responses[0], tuple):
            task = responses[0][0]
            artifacts = getattr(task, "artifacts", None) or []
            if artifacts:
                parts = getattr(artifacts[0], "parts", None) or []
                root = getattr(parts[0], "root", None) if parts else None
                text_value = getattr(root, "text", None) if root else None
                if text_value:
                    return text_value
            return str(task)
        return "No response received"


def _sync_send(url: str, text: str) -> str:
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    if loop.is_running():  # pragma: no cover
        temp_loop = asyncio.new_event_loop()
        try:
            return temp_loop.run_until_complete(_a2a_send(url, text))
        finally:
            temp_loop.close()
    return loop.run_until_complete(_a2a_send(url, text))


def _build_agents(mcp_url: str, data_url: str, support_url: str) -> Tuple[LlmAgent, LlmAgent, LlmAgent]:
    data_agent = LlmAgent(
        model="gemini-2.5-pro",
        name="customer_data_agent",
        instruction=(
            "You are the Customer Data Specialist. Use MCP tools to retrieve, update, and summarize "
            "customer records. Treat IDs >= 12345 or vip.example.com emails as premium."
        ),
        tools=[McpToolset(connection_params=StreamableHTTPConnectionParams(url=mcp_url))],
    )

    support_agent = LlmAgent(
        model="gemini-2.5-pro",
        name="support_agent",
        instruction=(
            "You handle account, billing, and escalation requests. Coordinate with the Data Agent "
            "through the router when context is required. Communicate next steps clearly."
        ),
        tools=[McpToolset(connection_params=StreamableHTTPConnectionParams(url=mcp_url))],
    )

    router_agent = LlmAgent(
        model="gemini-2.5-pro",
        name="router_agent",
        instruction=(
            "You orchestrate assistance by calling the Data Agent and Support Agent via their A2A "
            "endpoints. Log each hand-off and provide consolidated answers."
        ),
        tools=[_make_remote_tool(data_url, "Data Agent"), _make_remote_tool(support_url, "Support Agent")],
    )

    return data_agent, support_agent, router_agent


def _agent_cards(data_port: int, support_port: int, router_port: int) -> Tuple[AgentCard, AgentCard, AgentCard]:
    data_card = AgentCard(
        name="Data Agent",
        url=f"http://127.0.0.1:{data_port}",
        description="Customer database expert with MCP access",
        version="1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"],
        default_output_modes=["application/json"],
        preferred_transport=TransportProtocol.jsonrpc,
        skills=[
            AgentSkill(
                id="customer_data_access",
                name="Customer Data Access",
                description="Fetches and updates customer/ticket records via MCP tooling.",
                tags=["mcp", "customers", "tickets"],
                examples=["Get customer 5", "List active customers"],
            )
        ],
    )
    support_card = AgentCard(
        name="Support Agent",
        url=f"http://127.0.0.1:{support_port}",
        description="Policy and escalation specialist",
        version="1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        preferred_transport=TransportProtocol.jsonrpc,
        skills=[
            AgentSkill(
                id="support_workflows",
                name="Support Workflows",
                description="Handles billing issues, cancellations, escalations, and ticket creation.",
                tags=["support", "billing", "escalation"],
                examples=["Cancel my subscription", "Refund a double charge"],
            )
        ],
    )
    router_card = AgentCard(
        name="Router Agent",
        url=f"http://127.0.0.1:{router_port}",
        description="Orchestrator coordinating data and support specialists",
        version="1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        preferred_transport=TransportProtocol.jsonrpc,
        skills=[
            AgentSkill(
                id="customer_service_routing",
                name="Customer Service Routing",
                description="Diagnoses intent and coordinates Data + Support agents through the A2A network.",
                tags=["routing", "coordination", "a2a"],
                examples=["Need help with account 12345", "Handle urgent refund and update email"],
            )
        ],
    )
    return data_card, support_card, router_card


def _create_agent_app(agent: LlmAgent, card: AgentCard) -> A2AStarletteApplication:
    runner = Runner(
        app_name=agent.name,
        agent=agent,
        artifact_service=InMemoryArtifactService(),
        session_service=InMemorySessionService(),
        memory_service=InMemoryMemoryService(),
    )
    executor = A2aAgentExecutor(runner=runner, config=A2aAgentExecutorConfig())
    handler = DefaultRequestHandler(agent_executor=executor, task_store=InMemoryTaskStore())
    return A2AStarletteApplication(agent_card=card, http_handler=handler)


async def _run_agent_server(agent: LlmAgent, card: AgentCard, port: int) -> None:
    app = _create_agent_app(agent, card)
    config = uvicorn.Config(app.build(), host="127.0.0.1", port=port, log_level="warning", loop="none")
    server = uvicorn.Server(config)
    await server.serve()


def start_agents(
    mcp_url: str = "http://127.0.0.1:5000/mcp",
    data_port: int = 10020,
    support_port: int = 10021,
    router_port: int = 10022,
) -> None:
    load_environment()
    require_env("GOOGLE_API_KEY")
    init_database(reset=False)

    data_url = f"http://127.0.0.1:{data_port}"
    support_url = f"http://127.0.0.1:{support_port}"
    data_agent, support_agent, router_agent = _build_agents(mcp_url, data_url, support_url)

    data_card, support_card, router_card = _agent_cards(data_port, support_port, router_port)

    def run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.create_task(_run_agent_server(data_agent, data_card, data_port))
        loop.create_task(_run_agent_server(support_agent, support_card, support_port))
        loop.create_task(_run_agent_server(router_agent, router_card, router_port))
        loop.run_forever()

    thread = threading.Thread(target=run_loop, daemon=True)
    thread.start()
    logger.info("Agents listening on ports %s/%s/%s", data_port, support_port, router_port)
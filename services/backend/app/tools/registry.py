from __future__ import annotations

import asyncio
import math
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from app.permissions.engine import PermissionEngine
from app.state.task_machine import TaskManager, TaskState


ToolHandler = Callable[[dict[str, Any], "ExecutionContext"], Awaitable[dict[str, Any]]]
ToolVerifier = Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class ExecutionContext:
    task_id: str
    task_manager: TaskManager
    permission_engine: PermissionEngine
    workspace_root: str
    backup_root: str
    device_id: str = "local-desktop"

    async def progress(self, step_index: int, total_steps: int, label: str, output: dict[str, Any] | None = None) -> None:
        await self.task_manager.check_pause_or_cancel(self.task_id)
        await self.task_manager.update_task(
            self.task_id,
            state=TaskState.EXECUTING,
            progress_current=step_index,
            progress_total=total_steps,
            step_label=label,
        )
        await self.task_manager.add_checkpoint(self.task_id, step_index, label, "completed", output)


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_permissions: list[dict[str, str]]
    supported_platforms: list[str]
    risk_level: str
    timeout_sec: int
    cancellation_behavior: str
    verification_method: str
    retry_policy: dict[str, Any]
    handler: ToolHandler
    verifier: ToolVerifier
    scope_resolver: Callable[[dict[str, Any], ExecutionContext], str] = field(
        default=lambda params, ctx: ctx.workspace_root
    )
    id: str = ""
    version: str = "1.0.0"
    category: str = "general"
    supported_operations: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    availability_status: str = "available"
    recovery_behavior: str = "report_actual_error_and_suggest_alternative"
    keywords: list[str] = field(default_factory=list)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.id:
            self.id = self.name

    def semantic_text(self) -> str:
        ops = ", ".join(self.supported_operations)
        kw = ", ".join(self.keywords)
        props = ", ".join((self.input_schema.get("properties") or {}).keys())
        return f"{self.name} ({self.category}): {self.description}. Operations: {ops}. Params: {props}. Tags: {kw}"

    def to_metadata(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "category": self.category,
            "description": self.description,
            "supported_operations": self.supported_operations,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "required_permissions": self.required_permissions,
            "supported_platforms": self.supported_platforms,
            "dependencies": self.dependencies,
            "risk_level": self.risk_level,
            "availability_status": self.availability_status,
            "timeout_sec": self.timeout_sec,
            "cancellation_behavior": self.cancellation_behavior,
            "verification_method": self.verification_method,
            "recovery_behavior": self.recovery_behavior,
            "retry_policy": self.retry_policy,
            "enabled": self.enabled,
        }


class SemanticCapabilityIndex:
    """
    Hybrid semantic + lexical matcher over registered ToolDefinitions.
    Uses local cached all-MiniLM-L6-v2 embeddings when loaded, paired with token/fuzzy scoring
    so newly registered capabilities work dynamically with zero hardcoded command routing.
    """

    def __init__(self) -> None:
        self._embedder: Any = None
        self._embedder_attempted: bool = False
        self._warming: bool = False
        self._tool_vecs: dict[str, list[float]] = {}
        self.auto_neural_warmup: bool = False
        self.last_load_sec: float | None = None
        self.was_unloaded: bool = False

    def unload(self) -> bool:
        had = self._embedder is not None or bool(self._tool_vecs)
        self._embedder = None
        self._embedder_attempted = False
        self._tool_vecs.clear()
        if had:
            self.was_unloaded = True
            import gc
            gc.collect()
        return had

    @property
    def is_loaded(self) -> bool:
        return self._embedder is not None

    def start_background_warmup(self, tools: list[ToolDefinition]) -> None:
        if not self.auto_neural_warmup or os.getenv("PYTEST_CURRENT_TEST") or os.getenv("MONDAY_DISABLE_EMBEDDER") == "1":
            return
        if self._embedder is not None or self._warming or self._embedder_attempted:
            return
        import threading
        self._warming = True

        def _warm() -> None:
            emb = self._try_get_embedder()
            if emb is not None:
                for t in tools:
                    if t.name not in self._tool_vecs:
                        self.warm_tool(t)
            self._warming = False

        threading.Thread(target=_warm, name="monday-semantic-warmup", daemon=True).start()

    def _try_get_embedder(self) -> Any:
        if not self.auto_neural_warmup or os.getenv("PYTEST_CURRENT_TEST") or os.getenv("MONDAY_DISABLE_EMBEDDER") == "1":
            return None
        if self._embedder is not None:
            return self._embedder
        if self._embedder_attempted:
            return None
        self._embedder_attempted = True
        t0 = time.monotonic()
        try:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", local_files_only=True)
            self.last_load_sec = round(time.monotonic() - t0, 2)
        except Exception:
            self._embedder = None
        return self._embedder

    _STOP_WORDS = {
        "a", "an", "the", "is", "are", "was", "am", "be", "to", "of", "in", "on",
        "at", "for", "by", "or", "and", "it", "my", "me", "you", "your", "we",
        "this", "that", "what", "who", "when", "where", "why", "how", "do", "did",
        "can", "could", "would", "should", "with", "from", "have", "has", "hi", "hey",
    }

    @staticmethod
    def _lexical_score(query: str, doc: str) -> float:
        q_tokens = {
            t for t in re.findall(r"[a-z0-9\u0900-\u097f]{2,}", query.lower())
            if t not in SemanticCapabilityIndex._STOP_WORDS
        }
        d_tokens = {
            t for t in re.findall(r"[a-z0-9\u0900-\u097f]{2,}", doc.lower())
            if t not in SemanticCapabilityIndex._STOP_WORDS
        }
        if not q_tokens or not d_tokens:
            return 0.0
        overlap = len(q_tokens & d_tokens)
        partial = sum(
            0.5 for qt in q_tokens
            if qt not in d_tokens and len(qt) >= 4 and any(qt in dt or dt in qt for dt in d_tokens if len(dt) >= 4)
        )
        return min(1.0, (overlap + partial) / math.sqrt(len(q_tokens) * 3.0))

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)

    def warm_tool(self, tool: ToolDefinition) -> None:
        emb = self._try_get_embedder()
        if emb is None:
            return
        try:
            vec = emb.encode(tool.semantic_text(), normalize_embeddings=True).tolist()
            self._tool_vecs[tool.name] = vec
        except Exception:
            pass

    def rank(self, query: str, tools: list[ToolDefinition], top_k: int = 5) -> list[tuple[ToolDefinition, float]]:
        enabled_tools = [t for t in tools if t.enabled and t.availability_status != "disabled"]
        if not enabled_tools:
            return []
        # Never block user's command path for 28s cold PyTorch load; use embedder once warmed in background
        if self._embedder is None and not self._warming and not self._embedder_attempted:
            self.start_background_warmup(enabled_tools)
        emb = self._embedder
        q_vec: list[float] | None = None
        if emb is not None:
            try:
                q_vec = emb.encode(query, normalize_embeddings=True).tolist()
            except Exception:
                q_vec = None

        scored: list[tuple[ToolDefinition, float]] = []
        for tool in enabled_tools:
            lex = self._lexical_score(query, tool.semantic_text())
            sem = 0.0
            if q_vec is not None:
                if tool.name not in self._tool_vecs:
                    self.warm_tool(tool)
                t_vec = self._tool_vecs.get(tool.name)
                if t_vec is not None:
                    sem = max(0.0, self._cosine(q_vec, t_vec))
            combined = (0.62 * sem + 0.38 * lex) if q_vec is not None else lex
            scored.append((tool, round(combined, 4)))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


class ToolRegistry:
    """Central extensible capability registry enforcing permissions, timeouts, cancellation, verification, and semantic discovery."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self.semantic_index = SemanticCapabilityIndex()

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def set_enabled(self, name: str, enabled: bool) -> bool:
        tool = self._tools.get(name)
        if not tool:
            return False
        tool.enabled = enabled
        tool.availability_status = "available" if enabled else "disabled"
        return True

    def retrieve(self, query: str, top_k: int = 5) -> list[tuple[ToolDefinition, float]]:
        return self.semantic_index.rank(query, list(self._tools.values()), top_k=top_k)

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.to_metadata() for t in self._tools.values()]

    async def execute(self, name: str, params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        tool = self._tools.get(name)
        if not tool:
            raise KeyError(f"Unknown capability '{name}'")
        if not tool.enabled or tool.availability_status == "disabled":
            raise RuntimeError(f"Capability '{name}' is currently disabled")

        await ctx.task_manager.check_pause_or_cancel(ctx.task_id)

        # Enforce every required permission through the independent PermissionEngine
        resolved_scope = tool.scope_resolver(params, ctx)
        for perm in tool.required_permissions:
            await ctx.permission_engine.request_and_wait(
                task_id=ctx.task_id,
                capability=perm["capability"],
                scope=resolved_scope if perm.get("path_scoped") == "true" else perm.get("scope", "*"),
                access_level=perm.get("access_level", "write"),
                reason=perm.get("reason", f"Run {tool.name}"),
                device_id=ctx.device_id,
            )

        await ctx.task_manager.check_pause_or_cancel(ctx.task_id)
        await ctx.task_manager.update_task(
            ctx.task_id,
            state=TaskState.EXECUTING,
            step_label=f"Running {tool.name}...",
        )

        result = await asyncio.wait_for(tool.handler(params, ctx), timeout=tool.timeout_sec)

        await ctx.task_manager.check_pause_or_cancel(ctx.task_id)
        await ctx.task_manager.update_task(
            ctx.task_id,
            state=TaskState.VERIFYING,
            step_label=f"Verifying {tool.name} output...",
        )
        verification = await tool.verifier(params, result)
        if not verification.get("verified", False):
            raise RuntimeError(f"Verification failed for {tool.name}: {verification.get('reason', 'unknown')}")

        return {"result": result, "verification": verification}

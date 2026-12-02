"""MCP client adapter: registry-scoped LangChain tools over the official SDK (ADR-007).

One ``McpPlugin`` serves one request. It starts the plugin server over stdio with a whitelisted
environment, keeps only the tools that the validated manifest declares *and* that the server
publishes identically (description, annotations, schemas), and asks the policy engine about each
tool's action class. Every call is checked again (kill switch, policy), counted in the request
budget, time-limited and journaled as ``TOOL_CALL`` without the result content.

The journal never keeps an argument's value (R6, G-2, ADR-071): only its name and the digest of
its canonical JSON, by the request's ``digester``: plain SHA-256 for the orchestrator, keyed
(HMAC-SHA256, ``hmac-sha256:<key ID>:…``) for the MCP bridge, whose entries then also carry the key
ID (B362, ADR-077). A call is journaled twice (G-6): ``en_cours`` once every check has passed and
before the server is asked, so that a process that dies mid-call still leaves its trace, then its
outcome. The kill switch is watched during the call, which it cancels (``arret_urgence``, G-5); a
server start has the same time limit as a call (G-4); no absolute path reaches an error message,
returned or journaled (G-15).

``plan`` gives the tools before the server starts (B98): the registry has checked the manifest and
the policy engine scopes its tools; the server then starts at the first call, in a task of its own,
and a tool it publishes differently from the manifest is refused at its call, with the reason.

The LangChain tools answer in ``content_and_artifact`` form: the message content is a neutral
status line and the structured result travels as the artifact. External content therefore never
reaches a model through this adapter; the graph decides what the reader and the planner see (R5).

A tool of class ``EXECUTION_ISOLEE`` (the code agent, ADR-054) is offered only to a request that
the input guard classed so and that has its own task budget (``RequestScope.isolation``). Once
sent, its call charges the task's model spend to the request's meter, whatever the outcome. A
request sends one task at most (``MAX_TASKS_PER_REQUEST``): a task charged its ceiling counts no
token against ``max_tokens``, so only this bound keeps the request's spend near ``max_usd``.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool, ToolException
from mcp import Client, StdioServerParameters
from mcp.shared.exceptions import MCPError
from mcp.types import Tool

from core.audit.chain import AuditJournal
from core.audit.keyed import PLAIN_SHA256, Digester
from core.budget.gate import RequestBudget, RequestBudgetExceeded
from core.config.loader import AutonomyConfig
from core.mcp.spend import MAX_TASKS_PER_REQUEST, IsolatedTask, charge
from core.mcp.time_limit import DEFAULT_TOOL_TIMEOUT_S, time_limit_meta
from core.models.meter import LlmCall, Meter, SearchCall
from core.net.allowlist import (
    ALLOWLIST_ENV,
    LISTED_TOOLS,
    OFF_LIST_REFUSAL,
    READ_TOOLS,
    to_env,
    url_allowed,
)
from core.net.denylist import (
    DENIED_REFUSAL,
    UNLISTED_TOOLS,
    URL_TOOLS,
    url_refused,
)
from core.policy.engine import PolicyDecision, decide, kill_switch_engaged
from core.registry.manifest import PluginManifest, ToolSpec, validate_plugin
from core.verification.links import NOT_GIVEN_REFUSAL, link_call, link_given

TOOL_TIMEOUT_S = DEFAULT_TOOL_TIMEOUT_S  # a server's start, and a call by default (ADR-052)
START_TIMEOUT_S = TOOL_TIMEOUT_S  # G-4: a server that does not start within it is cut
KILL_SWITCH_POLL_S = 0.2  # G-5: how often a running call looks at the kill switch (R4)
MAX_ARGUMENT_CHARS = 2048
MAX_ERROR_CHARS = 300
ISOLATED = "EXECUTION_ISOLEE"
DIGEST = re.compile(r"[0-9a-f]{64}")
ISOLATION_REFUSAL = (
    "classe EXECUTION_ISOLEE : la requête n'est pas classée EXECUTION_ISOLEE par le contrôle "
    "d'entrée (ADR-054)"
)
TASK_LIMIT_REFUSAL = (
    f"une requête confie {MAX_TASKS_PER_REQUEST} tâche à l'agent de code au plus (ADR-054) : "
    "réponds avec le résultat de la première"
)
KILL_SWITCH_STOP = "kill switch engagé pendant l'appel (R4) : appel annulé"
# The only arguments the journal keeps in clear (ADR-071): a Copilot backtest is a trial of its
# strategy's family, which ``cerveau strategy protocol`` replays from the journal so that the
# deflated Sharpe ratio never under-counts N (ADR-027). They name a registry entry, a grid point
# and dates, constrained by the tool's schema; nothing about the user.
KEPT_ARGUMENTS: Mapping[tuple[str, str], frozenset[str]] = {
    ("finance_research", "strategy_lab"): frozenset(
        {"strategie", "mode", "params", "as_of", "debut", "fin"}
    ),
}
# An absolute path (G-15): a file URL, a POSIX path of two parts at least (not inside a URL or a
# word such as km/h), a Windows drive path, a UNC path.
_PATH = re.compile(
    r"file://\S+"
    r"|(?<![\w/.~:-])~?/(?:[^\s/\"'«»<>|]+/)+[^\s/\"'«»<>|,;:)\]]*"
    r"|\b[A-Za-z]:[\\/](?:[^\s\\/\"'«»<>|]+[\\/])*[^\s\\/\"'«»<>|,;:)\]]*"
    r"|\\\\[^\s\\]+\\[^\s\"'«»<>|,;)\]]*"
)


class McpAdapterError(Exception):
    """The plugin cannot be used: refused by the registry, unknown runtime, server down."""


class KillSwitchStop(Exception):
    """The kill switch engaged while a call was running: the call is cancelled (G-5)."""


class ToolRefusedError(Exception):
    """The policy refuses a call (kill switch, autonomy matrix); the request must stop."""

    def __init__(self, decision: PolicyDecision) -> None:
        super().__init__(" ; ".join(decision.reasons))
        self.decision = decision


@dataclass(frozen=True)
class RequestScope:
    """What every tool call of one request is checked against and journaled with."""

    request_id: str
    domain: str
    autonomy: AutonomyConfig
    journal: AuditJournal
    budget: RequestBudget
    meter: Meter
    project_root: Path
    live_enabled: bool  # an enabled live configuration refuses every call (R3, ADR-030)
    # The code agent's task (ADR-054): set only for a request classed EXECUTION_ISOLEE.
    isolation: IsolatedTask | None = None
    # The domain's closed list of web hosts (ADR-058), normalised; ``None``: the web is open.
    web_allowlist: frozenset[str] | None = None
    # The domain's denied sites (ADR-080), normalised; ``None``: no site is denied by name.
    web_denylist: frozenset[str] | None = None
    # The addresses the user gave for this request, in normal form (``core.verification.links``):
    # the only ones ``offres`` may read in ``lien`` mode. ``None``: no proof, every link refused
    # (ADR-080, review of PR2). The orchestrator reads them in the request's text, the bridge in
    # the user's journaled messages.
    user_links: frozenset[str] | None = None
    # How argument values are digested (B362): plain SHA-256 by default (the orchestrator, D2);
    # the MCP bridge passes its keyed digester, and its entries then carry the key ID.
    digester: Digester = PLAIN_SHA256


def patch_digest(result: Any) -> str | None:
    """The SHA-256 of the patch an isolated task returned (``patch.sha256``), journaled so that
    the patch the user applies can be traced to its request (R11); ``None`` when there is none."""
    patch = result.get("patch") if isinstance(result, Mapping) else None
    digest = patch.get("sha256") if isinstance(patch, Mapping) else None
    return digest if isinstance(digest, str) and DIGEST.fullmatch(digest) else None


def server_environment(names: Sequence[str], environ: Mapping[str, str]) -> dict[str, str]:
    """The declared variables only, copied by name; their values are never logged.

    The SDK adds its own short list of non-secret system variables (PATH, SYSTEMROOT, TEMP…).
    """
    return {name: environ[name] for name in names if environ.get(name)}


def scoped_environment(environ: Mapping[str, str], scope: RequestScope) -> dict[str, str]:
    """``environ`` with the request's web list in ``ALLOWLIST_ENV`` (ADR-058): set from the
    configuration, never inherited, so that only the orchestrator decides it. A plugin receives it
    only if its manifest declares the variable in ``runtime.env``."""
    source = {name: value for name, value in environ.items() if name != ALLOWLIST_ENV}
    if scope.web_allowlist is not None:
        source[ALLOWLIST_ENV] = to_env(scope.web_allowlist) or ","  # an empty list stays a list
    return source


def value_digest(value: Any) -> str:
    """``sha256:`` and the hex SHA-256 of ``value``'s canonical JSON (sorted keys, no spaces)."""
    return PLAIN_SHA256.digest("bridge-argument", value)


def argument_digests(arguments: Mapping[str, Any], digester: Digester) -> dict[str, str]:
    """What the journal keeps of a call's arguments (R6, G-2): each name and its value's digest.

    A digest proves which value was sent without keeping it. A plain SHA-256 of a short value (a
    name, an IBAN) can still be confirmed by whoever guesses it, which is why a caller gives the
    masked form of what the user wrote (``journaled``) and the digest is taken over that form; a
    keyed digest (the bridge's, ADR-077) confirms nothing without the key. The argument's name is
    not part of the digest (D6).
    """
    return {
        str(key)[:64]: digester.digest("bridge-argument", value) for key, value in arguments.items()
    }


def scrub_paths(text: str) -> str:
    """``text`` without an absolute path (G-15): each one is cut to its last component."""

    def last(match: re.Match[str]) -> str:
        parts = [part for part in re.split(r"[\\/]", match.group(0)) if part]
        return "…/" + (parts[-1] if parts else "")

    return _PATH.sub(last, text)


def _published_annotations(tool: Tool) -> dict[str, Any] | None:
    if tool.annotations is None:
        return None
    return tool.annotations.model_dump(by_alias=True, exclude_none=True)


def _clip(arguments: Mapping[str, Any]) -> dict[str, Any]:
    clipped: dict[str, Any] = {}
    for key, value in arguments.items():
        if not isinstance(value, str | int | float | bool | None):
            value = json.dumps(value, ensure_ascii=False, default=str)
        if isinstance(value, str) and len(value) > MAX_ARGUMENT_CHARS:
            value = value[:MAX_ARGUMENT_CHARS] + "…"
        clipped[str(key)[:64]] = value
    return clipped


class McpPlugin:
    """A plugin server opened for one request: ``async with McpPlugin(...) as plugin``."""

    def __init__(
        self,
        directory: Path,
        scope: RequestScope,
        *,
        target: Any = None,
        timeout_s: float | None = None,
        environ: Mapping[str, str] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        report = validate_plugin(directory)
        if not report.ok or report.manifest is None:
            raise McpAdapterError(
                scrub_paths(
                    f"plugin « {directory.name} » refusé par le registre : "
                    + " ; ".join(report.errors)
                )
            )
        self.manifest: PluginManifest = report.manifest
        if self.manifest.transport == "in-process":
            raise McpAdapterError(
                f"plugin « {self.manifest.id} » : agent in-process, il ne s'ouvre pas comme un "
                "serveur MCP (ADR-028)"
            )
        self.directory = directory
        runtime = self.manifest.runtime
        unbound = LISTED_TOOLS & {tool.name for tool in self.manifest.tools}
        if (
            scope.web_allowlist is not None
            and unbound
            and (runtime is None or ALLOWLIST_ENV not in runtime.env)
        ):  # ADR-058: its server would follow redirections and search off the list
            raise McpAdapterError(
                f"plugin « {self.manifest.id} » : {sorted(unbound)} sans {ALLOWLIST_ENV} "
                "dans runtime.env, refusé pour un domaine à liste de sites (ADR-058)"
            )
        published = UNLISTED_TOOLS & {tool.name for tool in self.manifest.tools}
        if scope.web_denylist is not None and published:  # ADR-080: hops the adapter never sees
            raise McpAdapterError(
                f"plugin « {self.manifest.id} » : {sorted(published)} refusé pour un domaine à "
                "liste de sites exclus (ADR-080)"
            )
        self._priced_tools: Mapping[str, str] = runtime.priced_tools if runtime else {}
        if target is None:
            if runtime is None:
                raise McpAdapterError(
                    f"plugin « {self.manifest.id} » : démarrage inconnu (bloc runtime absent)"
                )
            source = scoped_environment(os.environ if environ is None else environ, scope)
            target = StdioServerParameters(
                command=sys.executable,
                args=["-m", runtime.module],
                env=server_environment(runtime.env, source),
                cwd=str(scope.project_root),
            )
        self._target = target
        self._scope = scope
        # ADR-052: the manifest's limit of a call, unless the caller sets one (tests)
        declared = runtime.tool_timeout_s if runtime else TOOL_TIMEOUT_S
        self._timeout_s = declared if timeout_s is None else timeout_s
        self._clock = clock
        self._stack = AsyncExitStack()
        self._client: Client | None = None
        self.tools: list[BaseTool] = []
        self.skipped: dict[str, str] = {}
        self._connect: Callable[[], Awaitable[None]] | None = None
        self._connecting = asyncio.Lock()
        self._connected = False
        self._connect_error: str | None = None

    async def __aenter__(self) -> McpPlugin:
        # G-4: a start never holds the caller beyond the limit of a start or the request's budget
        limit = max(min(START_TIMEOUT_S, self._scope.budget.remaining_seconds()), 0.0)
        try:
            async with asyncio.timeout(limit):
                try:
                    self._client = await self._stack.enter_async_context(Client(self._target))
                    listed = (await self._client.list_tools()).tools
                except asyncio.CancelledError:  # a start cut at its timeout leaves no server
                    await self._stack.aclose()
                    self._client = None
                    raise
                except Exception as exc:
                    await self._stack.aclose()
                    raise McpAdapterError(
                        f"plugin « {self.manifest.id} » : serveur injoignable "
                        f"({type(exc).__name__})"
                    ) from None
        except TimeoutError:
            raise McpAdapterError(
                f"plugin « {self.manifest.id} » : démarrage au-delà de {limit:.0f} s"
            ) from None
        self.tools = self._scope_tools(listed)
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self._stack.aclose()
        self._client = None

    @property
    def version(self) -> str:
        return f"{self.manifest.id}@{self.manifest.version}"

    def plan(self, connect: Callable[[], Awaitable[None]]) -> None:
        """B98: the manifest's tools that the policy engine allows, before the server starts.

        ``connect`` starts the server (``async with`` this plugin, in a task that keeps it open);
        the first call awaits it, then checks the published tools as ``__aenter__`` does.
        """
        self._connect = connect
        self.tools = []
        for spec in self.manifest.tools:
            reason = self._refusal(spec)
            if reason is None:
                self.tools.append(self._as_langchain(spec))
            else:
                self.skipped[spec.name] = reason

    async def _started(self) -> str | None:
        """Starts a planned server once, whoever calls first; the reason it could not start.

        Every call takes the lock, so none goes through before the published tools are checked.
        """
        if self._connect is None:
            return None
        async with self._connecting:
            if not self._connected and self._connect_error is None:
                budget = self._scope.budget.remaining_seconds()
                timeout = min(self._timeout_s, TOOL_TIMEOUT_S, budget)  # a long call, not start
                try:
                    await asyncio.wait_for(self._connect(), max(timeout, 0.0))
                except McpAdapterError as exc:
                    self._connect_error = str(exc)
                except TimeoutError:
                    self._connect_error = (
                        f"plugin « {self.manifest.id} » : démarrage au-delà de {timeout:.0f} s"
                    )
                else:
                    self._connected = True
        return self._connect_error

    def _decide(self, spec: ToolSpec, *, kill_switch: bool | None = None) -> PolicyDecision:
        scope = self._scope
        engaged = kill_switch_engaged(scope.project_root) if kill_switch is None else kill_switch
        return decide(
            scope.autonomy,
            request_id=scope.request_id,
            domain=scope.domain,
            action_class=spec.action_class,
            kill_switch=engaged,
            live_enabled=scope.live_enabled,
            max_level=self.manifest.max_autonomy_level,
        )

    def _refusal(self, spec: ToolSpec) -> str | None:
        """Why the request cannot have this tool: out of its isolation, or refused by policy."""
        if spec.action_class == ISOLATED and self._scope.isolation is None:
            return ISOLATION_REFUSAL
        decision = self._decide(spec)
        if decision.effect != "executer":
            return "politique : " + " ; ".join(decision.reasons)
        return None

    def _schema(self, path: str) -> dict[str, Any]:
        schema = json.loads((self.directory / path).read_text(encoding="utf-8"))
        schema.pop("$schema", None)
        return schema

    def _mismatch(self, spec: ToolSpec, tool: Tool | None) -> str | None:
        if tool is None:
            return "déclaré dans le manifeste mais non publié par le serveur"
        if tool.description != spec.description:
            return "description publiée différente du manifeste"
        if _published_annotations(tool) != spec.annotations.model_dump():
            return "annotations publiées différentes du manifeste"
        if tool.input_schema != self._schema(spec.input_schema):
            return "schéma d'entrée publié différent du manifeste"
        if tool.output_schema != self._schema(spec.output_schema):
            return "schéma de sortie publié différent du manifeste"
        return None

    def _scope_tools(self, listed: Sequence[Tool]) -> list[BaseTool]:
        published = {tool.name: tool for tool in listed}
        kept: list[BaseTool] = []
        for spec in self.manifest.tools:
            reason = self._mismatch(spec, published.pop(spec.name, None))
            if reason is None:
                reason = self._refusal(spec)
            if reason is not None:
                self.skipped[spec.name] = reason
            else:
                kept.append(self._as_langchain(spec))
        for name in published:
            self.skipped[name] = "publié par le serveur mais absent du manifeste"
        return kept

    def _as_langchain(self, spec: ToolSpec) -> BaseTool:
        async def run(**arguments: Any) -> tuple[str, dict[str, Any]]:
            return await self.call(spec, arguments)

        return StructuredTool.from_function(
            coroutine=run,
            name=spec.name,
            description=spec.description,
            args_schema=self._schema(spec.input_schema),
            response_format="content_and_artifact",
            handle_tool_error=True,
        )

    def _journal(self, spec: ToolSpec, arguments: Mapping[str, Any], **details: Any) -> None:
        payload: dict[str, Any] = {
            "plugin": self.manifest.id,
            "tool": spec.name,
            "action_class": spec.action_class,
            "arguments": argument_digests(arguments, self._scope.digester),  # never values (R6)
        }
        if self._scope.digester.key_id is not None:  # the key that digested them (ADR-077)
            payload["digest_key_id"] = self._scope.digester.key_id
        kept = KEPT_ARGUMENTS.get((self.manifest.id, spec.name))
        if kept:  # a Copilot trial, replayed by the protocol (ADR-027, ADR-071)
            payload["replay_arguments"] = _clip(
                {key: value for key, value in arguments.items() if key in kept}
            )
        self._scope.journal.append(
            actor="orchestrator",
            event="TOOL_CALL",
            request_id=self._scope.request_id,
            versions={"plugin": self.version},
            payload=payload | details,
            redactions=("result_content", "arguments"),
        )

    async def _watched(self, call: Awaitable[Any]) -> Any:
        """``call``, cancelled as soon as the kill switch engages (R4, G-5): ``KillSwitchStop``."""
        task = asyncio.ensure_future(call)
        try:
            while True:
                done, _pending = await asyncio.wait({task}, timeout=KILL_SWITCH_POLL_S)
                if done:
                    return task.result()
                if kill_switch_engaged(self._scope.project_root):
                    raise KillSwitchStop
        finally:
            if not task.done():
                task.cancel()
                await asyncio.wait({task})  # its end; a cancellation of ours still propagates
            if not task.cancelled():
                task.exception()  # retrieved: the caller already has it, or it is discarded

    async def call(
        self,
        spec: ToolSpec,
        arguments: dict[str, Any],
        *,
        journaled: Mapping[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """One checked, counted, time-limited and journaled call; errors become ToolException.

        ``journaled`` stands for ``arguments`` in the journal when these hold data about the user
        (R6): an address he gave is digested in its masked form, so that the journal cannot even
        confirm a guess of it (ADR-071).

        Once every check has passed, an ``en_cours`` entry is written before the server is asked
        (G-6), then the outcome. A kill switch engaged during the call cancels it: its entry says
        ``arret_urgence`` and the call ends as a policy refusal (R4, G-5).
        """
        shown = arguments if journaled is None else journaled
        isolation = self._scope.isolation
        if spec.action_class == ISOLATED and isolation is None:
            self._journal(spec, shown, status="hors_perimetre", error=ISOLATION_REFUSAL)
            raise ToolException(f"{spec.name} : {ISOLATION_REFUSAL}")
        decision = self._decide(spec)
        if decision.effect != "executer":
            self._journal(spec, shown, status="refuse", policy=decision.to_payload())
            raise ToolRefusedError(decision)
        allowlist = self._scope.web_allowlist
        if (
            allowlist is not None
            and spec.name in READ_TOOLS
            and not url_allowed(str(arguments.get("url", "")), allowlist)
        ):  # ADR-058: refused before the call, never sent
            self._journal(spec, shown, status="hors_liste", error=OFF_LIST_REFUSAL)
            raise ToolException(f"{spec.name} : {OFF_LIST_REFUSAL}")
        url = arguments.get("url")
        if (
            spec.name in URL_TOOLS
            and url is not None
            and url_refused(str(url), self._scope.web_denylist)
        ):  # ADR-080: refused before the call, never sent; LinkedIn and Indeed in every domain
            self._journal(spec, shown, status="site_exclu", error=DENIED_REFUSAL)
            raise ToolException(f"{spec.name} : {DENIED_REFUSAL}")
        if link_call(spec.name, arguments) is not None and not link_given(
            url, self._scope.user_links
        ):  # ADR-080: an address only the user gave, refused before the call, never sent
            self._journal(spec, shown, status="lien_non_donne", error=NOT_GIVEN_REFUSAL)
            raise ToolException(f"{spec.name} : {NOT_GIVEN_REFUSAL}")
        isolated = isolation if spec.action_class == ISOLATED else None
        if isolated is not None and isolated.sent >= MAX_TASKS_PER_REQUEST:
            self._journal(spec, shown, status="budget_depasse", limit="isolated_tasks")
            raise ToolException(f"{spec.name} : {TASK_LIMIT_REFUSAL}")
        try:
            self._scope.budget.charge_tool_call()
        except RequestBudgetExceeded as exc:
            self._journal(spec, shown, status="budget_depasse", limit=exc.limit)
            raise
        if isolated is not None:  # counted before any await: a concurrent call sees it
            isolated.sent += 1
        # G-6: the trace exists before anything can hang or die
        self._journal(spec, shown, status="en_cours", tool_calls=self._scope.budget.tool_calls)
        failure = await self._started()
        if failure is not None or self._client is None:
            failure = scrub_paths(failure or f"plugin « {self.manifest.id} » : session fermée")
            self._journal(
                spec, shown, status="demarrage_impossible", error=failure[:MAX_ERROR_CHARS]
            )
            raise McpAdapterError(failure)
        if self._connect is not None and spec.name in self.skipped:  # published ≠ manifest
            reason = self.skipped[spec.name]
            self._journal(spec, shown, status="indisponible", error=reason[:MAX_ERROR_CHARS])
            raise ToolException(f"{spec.name} : outil indisponible ({reason})")
        timeout = min(self._timeout_s, self._scope.budget.remaining_seconds())
        provider = self._priced_tools.get(spec.name)
        search: SearchCall | None = None
        status, error, size, result = "ok", None, None, None
        start = self._clock()
        try:
            if provider is not None:  # counted once sent, whatever the outcome (prudence)
                search = self._scope.meter.record_search(provider)
            reply = await self._watched(
                asyncio.wait_for(
                    self._client.call_tool(
                        spec.name,
                        arguments,
                        read_timeout_seconds=timeout,
                        meta=time_limit_meta(timeout),
                    ),
                    timeout,
                )
            )
        except KillSwitchStop:
            status, error = "arret_urgence", KILL_SWITCH_STOP
        except TimeoutError:
            status, error = "delai", f"délai de {timeout:.0f} s dépassé"
        except MCPError as exc:
            status, error = "erreur_protocole", f"MCP {exc.code} : {exc.message}"
        except Exception as exc:
            status, error = "erreur_client", f"appel impossible ({type(exc).__name__})"
        else:
            if reply.is_error:
                texts = (getattr(block, "text", "") for block in reply.content)
                status, error = "erreur", " ".join(texts).strip() or "erreur sans message"
            elif reply.structured_content is None:
                status, error = "resultat_invalide", "résultat non structuré"
            else:
                result = reply.structured_content
                size = len(json.dumps(result, ensure_ascii=False).encode("utf-8"))
        error = scrub_paths(error)[:MAX_ERROR_CHARS] if error else None  # G-15
        spend: tuple[LlmCall, ...] = ()
        task: dict[str, Any] = {}
        if isolated is not None:  # sent: never zero (R7)
            spend = charge(self._scope.meter, isolated, role=self.manifest.id, result=result)
            task["patch_sha256"] = patch_digest(result)
        self._journal(
            spec,
            shown,
            status=status,
            duration_ms=round((self._clock() - start) * 1000),
            result_bytes=size,
            error=error,
            search=search.to_payload() if search else None,
            spend=[call.to_payload() for call in spend] if spend else None,
            tool_calls=self._scope.budget.tool_calls,
            **task,
        )
        if status == "arret_urgence":  # the request stops, as for any kill switch refusal
            raise ToolRefusedError(self._decide(spec, kill_switch=True))
        if result is None:
            raise ToolException(f"{spec.name} : {error or ''}")
        return f"{spec.name} : résultat structuré de {size} octets (données externes).", result

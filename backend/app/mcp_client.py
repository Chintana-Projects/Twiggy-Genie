import json
from collections.abc import Mapping
from typing import Any

from jsonschema import ValidationError as JSONSchemaValidationError
from jsonschema import validators
from mcp.client.client import Client
from mcp.client.oauth import AuthorizationRequiredError, BearerAuth
from mcp.shared.exceptions import MCPError

from .config import get_mcp_url


class MCPClientError(RuntimeError):
    pass


class MCPAuthenticationError(MCPClientError):
    pass


class MCPConnectionError(MCPClientError):
    pass


class MCPToolArgumentError(MCPClientError):
    pass


class MCPToolExecutionError(MCPClientError):
    pass


_AUTH_ARGUMENT_NAMES = {
    "user_id",
    "token",
    "access_token",
    "jwt",
    "authorization",
    "bearer",
}


class RemoteMCPClient:
    def __init__(self, jwt_token: str, mcp_url: str | None = None):
        token = (jwt_token or "").strip()
        if not token:
            raise MCPAuthenticationError("Authentication required")

        self._jwt_token = token
        self._mcp_url = (mcp_url or get_mcp_url()).strip()
        if not self._mcp_url:
            raise MCPConnectionError("MCP URL is not configured")

        self._client = Client(
            self._mcp_url,
            auth=BearerAuth(
                token,
                allow_insecure_http=self._mcp_url.startswith("http://"),
            ),
        )
        self._entered = False

    async def __aenter__(self) -> "RemoteMCPClient":
        try:
            await self._client.__aenter__()
            self._entered = True
            return self
        except AuthorizationRequiredError as exc:
            raise MCPAuthenticationError("Missing or invalid MCP authentication") from exc
        except (MCPError, OSError, TimeoutError) as exc:
            raise MCPConnectionError("Unable to connect to the MCP server") from exc
        except Exception as exc:
            raise MCPConnectionError("Unable to connect to the MCP server") from exc

    async def __aexit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        if self._entered:
            try:
                await self._client.__aexit__(exc_type, exc_value, traceback)
            finally:
                self._entered = False

    async def close(self) -> None:
        if self._entered:
            await self._client.__aexit__(None, None, None)
            self._entered = False

    async def connect(self) -> "RemoteMCPClient":
        if not self._entered:
            try:
                await self._client.__aenter__()
                self._entered = True
            except AuthorizationRequiredError as exc:
                raise MCPAuthenticationError("Missing or invalid MCP authentication") from exc
            except (MCPError, OSError, TimeoutError) as exc:
                raise MCPConnectionError("Unable to connect to the MCP server") from exc
            except Exception as exc:
                raise MCPConnectionError("Unable to connect to the MCP server") from exc
        return self

    async def list_tools(self) -> list[dict[str, Any]]:
        self._require_connected()
        try:
            result = await self._client.list_tools()
        except AuthorizationRequiredError as exc:
            raise MCPAuthenticationError("Missing or invalid MCP authentication") from exc
        except (MCPError, OSError, TimeoutError) as exc:
            raise MCPConnectionError("Unable to communicate with the MCP server") from exc
        except Exception as exc:
            raise MCPConnectionError("Unable to communicate with the MCP server") from exc

        tools = getattr(result, "tools", [])
        return [
            {
                "name": tool.name,
                "description": getattr(tool, "description", None),
                "input_schema": getattr(
                    tool,
                    "input_schema",
                    getattr(tool, "inputSchema", {}),
                ),
            }
            for tool in tools
        ]

    def _require_connected(self) -> None:
        if not self._entered:
            raise MCPConnectionError("MCP client is not connected")

    @staticmethod
    def _reject_auth_arguments(arguments: Mapping[str, Any]) -> None:
        supplied = sorted(
            str(key).lower()
            for key in arguments
            if str(key).lower() in _AUTH_ARGUMENT_NAMES
        )
        if supplied:
            raise MCPToolArgumentError(
                "Tool arguments must not contain authentication or user identity fields"
            )

    async def _tool_input_schema(self, tool_name: str) -> dict[str, Any] | None:
        tools = await self.list_tools()
        for tool in tools:
            if tool["name"] == tool_name:
                return tool["input_schema"]
        raise MCPToolArgumentError("Unknown MCP tool")

    async def call_tool(
        self,
        tool_name: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_connected()
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise MCPToolArgumentError("Tool name must be a non-empty string")

        tool_name = tool_name.strip()
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            raise MCPToolArgumentError("Tool arguments must be a mapping")

        checked_arguments = dict(arguments)
        self._reject_auth_arguments(checked_arguments)

        input_schema = await self._tool_input_schema(tool_name)
        if input_schema:
            validator_class = validators.validator_for(input_schema)
            validator_class.check_schema(input_schema)
            validator = validator_class(input_schema)
            try:
                validator.validate(checked_arguments)
            except JSONSchemaValidationError as exc:
                raise MCPToolArgumentError(
                    "Invalid arguments for the requested MCP tool"
                ) from exc

        try:
            result = await self._client.call_tool(
                tool_name,
                arguments=checked_arguments,
            )
        except AuthorizationRequiredError as exc:
            raise MCPAuthenticationError("Missing or invalid MCP authentication") from exc
        except (MCPError, OSError, TimeoutError) as exc:
            raise MCPToolExecutionError("MCP tool execution failed") from exc
        except Exception as exc:
            raise MCPToolExecutionError("MCP tool execution failed") from exc

        if getattr(result, "is_error", False):
            raise MCPToolExecutionError("MCP tool rejected the request")

        return self._serialize_result(result)

    @staticmethod
    def _serialize_result(result: Any) -> dict[str, Any]:
        structured = getattr(
            result,
            "structured_content",
            getattr(result, "structuredContent", None),
        )

        content_items = []
        for item in getattr(result, "content", []) or []:
            text = getattr(item, "text", None)
            if text is not None:
                try:
                    content_items.append(json.loads(text))
                except (json.JSONDecodeError, TypeError):
                    content_items.append(text)
                continue

            item_type = getattr(item, "type", None)
            if item_type is not None:
                content_items.append({"type": item_type})

        return {
            "structured_content": structured,
            "content": content_items,
            "is_error": bool(getattr(result, "is_error", False)),
        }

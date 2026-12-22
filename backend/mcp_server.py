
import os
import secrets
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.auth.provider import TokenVerifier, AccessToken
from mcp.server.auth.settings import AuthSettings

from mcp.server.transport_security import TransportSecuritySettings


from backend.task_tools import TOOLS, init_db

load_dotenv()

MCP_ACCESS_TOKEN = os.getenv("MCP_ACCESS_TOKEN")

if not MCP_ACCESS_TOKEN:
    raise RuntimeError(
        "MCP_ACCESS_TOKEN is missing. Add it to your .env file."
    )


class StaticTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, MCP_ACCESS_TOKEN):
            return None

        return AccessToken(
            token=token,
            client_id="campuspilot-client",
            scopes=["tasks:read", "tasks:write"],
        )



mcp = FastMCP(
    "CampusPilot AI",
    host="127.0.0.1",
    port=8001,
    token_verifier=StaticTokenVerifier(),
    auth=AuthSettings(
        issuer_url="https://magazine-against-governments-dressing.trycloudflare.com",
        resource_server_url="https://magazine-against-governments-dressing.trycloudflare.com/",
        required_scopes=["tasks:read", "tasks:write"],
        validate_token_resource=False,
    ),
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "magazine-against-governments-dressing.trycloudflare.com",
            "magazine-against-governments-dressing.trycloudflare.com:443",
            "localhost:8001",
            "127.0.0.1:8001",
        ],
        allowed_origins=[
            "https://magazine-against-governments-dressing.trycloudflare.com",
        ],
    ),
)

for tool in TOOLS.values():
    mcp.tool()(tool)

if __name__ == "__main__":
    init_db()
    mcp.run(transport="streamable-http")

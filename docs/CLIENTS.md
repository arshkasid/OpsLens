# Connecting MCP clients to OpsLens

OpsLens speaks MCP over two transports:

- **stdio**: the client launches `opslens` as a subprocess. Best for local use.
- **streamable-http**: a long-running server. The endpoint path is **`/mcp`**
  (default `streamable_http_path="/mcp"` in the installed `mcp` package, `mcp/server/mcpserver/server.py`).
  Example URL: `http://127.0.0.1:8000/mcp`.

Start the HTTP server:

```bash
opslens --corpus data --transport streamable-http --host 127.0.0.1 --port 8000
# or
docker compose up
```

Replace `/path/to/data` and `/path/to/venv` below with your own paths. If `opslens` is not on the
client's PATH, use the absolute path to the venv binary (for example `/path/to/venv/bin/opslens`).

## Claude Desktop

Edit `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`).

stdio:

```json
{
  "mcpServers": {
    "opslens": {
      "command": "/path/to/venv/bin/opslens",
      "args": ["--corpus", "/path/to/data"]
    }
  }
}
```

streamable-http: Claude Desktop's config file only launches local processes. For remote servers use
Settings > Connectors (requires an HTTPS URL), or bridge with `mcp-remote`:

```json
{
  "mcpServers": {
    "opslens": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://127.0.0.1:8000/mcp"]
    }
  }
}
```

## Claude Code

stdio:

```bash
claude mcp add opslens -- /path/to/venv/bin/opslens --corpus /path/to/data
```

streamable-http:

```bash
claude mcp add --transport http opslens http://127.0.0.1:8000/mcp
# with a bearer token (see the Caddy section below)
claude mcp add --transport http opslens https://opslens.example.com/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

## Cursor

`~/.cursor/mcp.json` (or `.cursor/mcp.json` in a project).

stdio:

```json
{
  "mcpServers": {
    "opslens": {
      "command": "/path/to/venv/bin/opslens",
      "args": ["--corpus", "/path/to/data"]
    }
  }
}
```

streamable-http:

```json
{
  "mcpServers": {
    "opslens": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

## MCP Inspector

stdio:

```bash
npx @modelcontextprotocol/inspector /path/to/venv/bin/opslens --corpus /path/to/data
```

streamable-http: run `npx @modelcontextprotocol/inspector`, then choose Transport Type
"Streamable HTTP" and URL `http://127.0.0.1:8000/mcp`. Add an `Authorization` header in the
Authentication section if a proxy requires one.

## Exposing the HTTP server publicly

**The OpsLens HTTP server has no authentication and no TLS.** Anyone who can reach the port can
query your runbooks and IaC. Do not publish port 8000 directly. Bind to localhost (the compose file
does) and put a reverse proxy in front.

Caddy with a bearer token (automatic HTTPS via Let's Encrypt; needs a DNS name pointing at the host):

```caddyfile
opslens.example.com {
    @unauthorized not header Authorization "Bearer {env.OPSLENS_TOKEN}"
    respond @unauthorized "unauthorized" 401

    reverse_proxy 127.0.0.1:8000 {
        flush_interval -1
    }
}
```

Run with `OPSLENS_TOKEN=$(openssl rand -hex 32) caddy run --config Caddyfile`. Basic auth alternative:

```caddyfile
opslens.example.com {
    basicauth {
        # generate with: caddy hash-password
        alice $2a$14$REPLACE_WITH_HASH
    }
    reverse_proxy 127.0.0.1:8000 {
        flush_interval -1
    }
}
```

`flush_interval -1` keeps streamed responses unbuffered. Basic auth works with clients that let you
set an `Authorization: Basic ...` header; bearer is simpler for most MCP clients. Both only protect
the proxy path: keep the upstream bound to localhost or a private network so it cannot be reached
around the proxy.

Note: when the server binds to a non-loopback host (such as `0.0.0.0` in the container), the `mcp`
package does not auto-enable its DNS rebinding protection (it only does so for localhost binds), so
network-level controls matter.

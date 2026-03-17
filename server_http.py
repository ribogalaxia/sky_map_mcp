"""
HTTP/SSE transport for the sky_map MCP server.
Implements MCP protocol over SSE for remote access.
"""
import os
import json
import uuid
import asyncio
from typing import AsyncGenerator

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
import uvicorn

# Set ephemeris path before importing swisseph
os.environ.setdefault('SWISSEPH_PATH', os.path.join(os.path.dirname(__file__), 'ephe'))

import swisseph as swe
swe.set_ephe_path(os.environ.get('SWISSEPH_PATH', './ephe'))

# Import your MCP tools
from server import get_birth_chart, get_transits, get_daily_panchanga


# Tool registry
TOOLS = {
    "get_birth_chart": {
        "function": get_birth_chart,
        "description": "Calculate a comprehensive Vedic birth chart with Lagna, Navamsa, planetary dignities, aspects, conjunctions, house lordships, yogas, and Vimshottari dasha.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "day": {"type": "integer", "description": "Birth day"},
                "month": {"type": "integer", "description": "Birth month"},
                "year": {"type": "integer", "description": "Birth year"},
                "hour": {"type": "integer", "description": "Birth hour (24-hour format)"},
                "minute": {"type": "integer", "description": "Birth minute"},
                "second": {"type": "integer", "description": "Birth second"},
                "lat": {"type": "number", "description": "Latitude in decimal degrees"},
                "lon": {"type": "number", "description": "Longitude in decimal degrees"},
                "tz_offset": {"type": "number", "description": "Timezone offset from UTC in hours"},
                "ayanamsa": {"type": "integer", "description": "Ayanamsa system (1=Lahiri, 3=Raman, 27=Krishnamurti)", "default": 1},
            },
            "required": ["day", "month", "year", "hour", "minute", "second", "lat", "lon", "tz_offset"],
        },
    },
    "get_transits": {
        "function": get_transits,
        "description": "Get current planetary transits overlaid on a natal chart. Shows where each transit planet falls in the natal houses, transit-to-natal aspects, Sade Sati status, and current dasha context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "birth_day": {"type": "integer", "description": "Birth day"},
                "birth_month": {"type": "integer", "description": "Birth month"},
                "birth_year": {"type": "integer", "description": "Birth year"},
                "birth_hour": {"type": "integer", "description": "Birth hour (24-hour format)"},
                "birth_minute": {"type": "integer", "description": "Birth minute"},
                "birth_second": {"type": "integer", "description": "Birth second"},
                "lat": {"type": "number", "description": "Birth latitude in decimal degrees"},
                "lon": {"type": "number", "description": "Birth longitude in decimal degrees"},
                "tz_offset": {"type": "number", "description": "Timezone offset from UTC in hours"},
                "ayanamsa": {"type": "integer", "description": "Ayanamsa system (1=Lahiri, 3=Raman, 27=Krishnamurti)", "default": 1},
            },
            "required": ["birth_day", "birth_month", "birth_year", "birth_hour", "birth_minute", "birth_second", "lat", "lon", "tz_offset"],
        },
    },
    "get_daily_panchanga": {
        "function": get_daily_panchanga,
        "description": "Calculate Hindu calendar details (Tithi, Nakshatra, Yoga, Karana, Vara) for a specific date and location.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "day": {"type": "integer", "description": "Day"},
                "month": {"type": "integer", "description": "Month"},
                "year": {"type": "integer", "description": "Year"},
                "lat": {"type": "number", "description": "Latitude in decimal degrees"},
                "lon": {"type": "number", "description": "Longitude in decimal degrees"},
                "tz_offset": {"type": "number", "description": "Timezone offset from UTC in hours"},
            },
            "required": ["day", "month", "year", "lat", "lon", "tz_offset"],
        },
    },
}

# Store active SSE sessions
sessions: dict[str, asyncio.Queue] = {}


async def handle_sse(request: Request):
    """SSE endpoint - client connects here to receive server messages."""
    session_id = str(uuid.uuid4())
    queue: asyncio.Queue = asyncio.Queue()
    sessions[session_id] = queue
    
    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            # Send the endpoint event telling client where to POST messages
            endpoint_url = f"/messages?sessionId={session_id}"
            yield f"event: endpoint\ndata: {endpoint_url}\n\n"
            
            # Keep connection alive and forward any messages from the queue
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield f"event: message\ndata: {json.dumps(message)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive ping
                    yield ": ping\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            sessions.pop(session_id, None)
    
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Access-Control-Allow-Origin": "*",
        }
    )


async def handle_messages(request: Request):
    """Handle incoming MCP JSON-RPC messages from client."""
    session_id = request.query_params.get("sessionId")
    
    if not session_id or session_id not in sessions:
        return JSONResponse(
            {"jsonrpc": "2.0", "error": {"code": -32000, "message": "Invalid or missing sessionId"}, "id": None},
            status_code=400
        )
    
    body = await request.json()
    queue = sessions[session_id]
    
    method = body.get("method")
    params = body.get("params", {})
    msg_id = body.get("id")
    
    response = {"jsonrpc": "2.0", "id": msg_id}
    
    try:
        if method == "initialize":
            response["result"] = {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "sky_map", "version": "1.0.0"},
                "capabilities": {
                    "tools": {"listChanged": False},
                },
            }
        
        elif method == "notifications/initialized":
            # Notification - acknowledge but no JSON-RPC response
            await queue.put({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return JSONResponse({"ok": True})
        
        elif method == "tools/list":
            tools_list = []
            for name, info in TOOLS.items():
                tools_list.append({
                    "name": name,
                    "description": info["description"],
                    "inputSchema": info["inputSchema"],
                })
            response["result"] = {"tools": tools_list}
        
        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            
            if tool_name not in TOOLS:
                response["error"] = {"code": -32601, "message": f"Unknown tool: {tool_name}"}
            else:
                func = TOOLS[tool_name]["function"]
                result = func(**tool_args)
                response["result"] = {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}]
                }
        
        elif method == "ping":
            response["result"] = {}
        
        else:
            response["error"] = {"code": -32601, "message": f"Unknown method: {method}"}
    
    except Exception as e:
        response["error"] = {"code": -32000, "message": str(e)}
    
    # Push response to SSE stream
    await queue.put(response)
    
    # Return accepted (the response goes via SSE)
    return JSONResponse({"ok": True}, status_code=202)


async def health(request: Request):
    """Health check endpoint."""
    return JSONResponse({"status": "ok", "server": "sky_map", "version": "1.0.0"})


# CORS preflight handler
async def options_handler(request: Request):
    return JSONResponse(
        {},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
        }
    )


app = Starlette(
    routes=[
        Route("/", health),
        Route("/health", health),
        Route("/sse", handle_sse),
        Route("/messages", handle_messages, methods=["POST"]),
        Route("/messages", options_handler, methods=["OPTIONS"]),
    ]
)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Starting sky_map MCP server on port {port}")
    print(f"SSE endpoint: http://0.0.0.0:{port}/sse")
    uvicorn.run(app, host="0.0.0.0", port=port)

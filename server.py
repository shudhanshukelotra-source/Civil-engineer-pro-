

import os
import math
from mcp.server import MCPServer

mcp = MCPServer("Civil Engineer Pro")

@mcp.tool()
def calculate_concrete(length: float, width: float, depth: float) -> dict:
    """Calculate concrete volume in cubic metres."""
    if not all(math.isfinite(x) and x > 0 for x in (length, width, depth)):
        raise ValueError("Dimensions must be positive.")
    v = length * width * depth
    return {"volume_m3": round(v, 3), "volume_litres": round(v * 1000, 2)}

@mcp.tool()
def calculate_steel_weight(diameter_mm: float, length_m: float) -> dict:
    """Calculate theoretical steel bar weight."""
    if not all(math.isfinite(x) and x > 0 for x in (diameter_mm, length_m)):
        raise ValueError("Inputs must be positive.")
    unit = diameter_mm ** 2 / 162
    return {"unit_weight_kg_m": round(unit, 3), "total_weight_kg": round(unit * length_m, 3)}

@mcp.tool()
def calculate_brickwork(length: float, height: float, thickness: float) -> dict:
    """Calculate gross brickwork volume in cubic metres."""
    if not all(math.isfinite(x) and x > 0 for x in (length, height, thickness)):
        raise ValueError("Dimensions must be positive.")
    return {"volume_m3": round(length * height * thickness, 3)}

@mcp.tool()
def calculate_excavation(length: float, width: float, depth: float) -> dict:
    """Calculate excavation volume in cubic metres."""
    if not all(math.isfinite(x) and x > 0 for x in (length, width, depth)):
        raise ValueError("Dimensions must be positive.")
    return {"volume_m3": round(length * width * depth, 3)}

if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000"))
    )

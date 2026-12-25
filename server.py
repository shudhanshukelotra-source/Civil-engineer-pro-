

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


@mcp.tool()
def rcc_beam_design(
    width_mm: float,
    effective_depth_mm: float,
    fck_mpa: float,
    fy_mpa: float,
    factored_moment_knm: float,
    bar_diameter_mm: float = 16
) -> dict:
    """Preliminary singly reinforced rectangular RCC beam
    flexural design using IS 456 limit-state equations.
    This does not replace complete structural design."""

    values = [
        width_mm, effective_depth_mm, fck_mpa,
        fy_mpa, factored_moment_knm, bar_diameter_mm
    ]

    if not all(math.isfinite(x) and x > 0 for x in values):
        raise ValueError("All inputs must be positive and finite.")

    if width_mm > 1000 or effective_depth_mm > 2000:
        raise ValueError("Check beam dimensions.")

    if fy_mpa not in (250, 415, 500, 550):
        raise ValueError("Supported steel grades: 250, 415, 500, 550.")

    xu_ratio = {
        250: 0.53,
        415: 0.48,
        500: 0.46,
        550: 0.44
    }[int(fy_mpa)]

    b = width_mm
    d = effective_depth_mm
    fck = fck_mpa
    fy = fy_mpa
    Mu = factored_moment_knm * 1e6

    xu_lim = xu_ratio * d
    Ast_lim = 0.36 * fck * b * xu_lim / (0.87 * fy)

    def moment_capacity(ast):
        xu = 0.87 * fy * ast / (0.36 * fck * b)
        return 0.87 * fy * ast * (d - 0.42 * xu)

    Mu_lim = moment_capacity(Ast_lim)

    if Mu > Mu_lim:
        return {
            "status": "NOT ADEQUATE",
            "reason": "Singly reinforced section exceeds limiting moment.",
            "limiting_moment_kNm": round(Mu_lim / 1e6, 3),
            "recommendation": "Revise section or perform doubly reinforced design."
        }

    low = 0.0
    high = Ast_lim

    for _ in range(100):
        mid = (low + high) / 2
        if moment_capacity(mid) < Mu:
            low = mid
        else:
            high = mid

    Ast_required = high
    Ast_min = 0.85 * b * d / fy
    Ast_max = 0.04 * b * width_mm

    Ast_design = max(Ast_required, Ast_min)

    if Ast_design > Ast_max:
        return {"status": "NOT ADEQUATE", "reason": "Maximum steel limit exceeded."}

    bar_area = math.pi * bar_diameter_mm**2 / 4
    number_bars = math.ceil(Ast_design / bar_area)
    Ast_provided = number_bars * bar_area

    return {
        "status": "PRELIMINARY FLEXURAL DESIGN",
        "limiting_moment_kNm": round(Mu_lim / 1e6, 3),
        "required_Ast_mm2": round(Ast_required, 2),
        "minimum_Ast_mm2": round(Ast_min, 2),
        "design_Ast_mm2": round(Ast_design, 2),
        "suggested_bars": number_bars,
        "bar_diameter_mm": bar_diameter_mm,
        "provided_Ast_mm2": round(Ast_provided, 2),
        "warning": "Verify spacing, cover, shear, deflection, anchorage, ductility and all applicable IS 456 provisions before construction."
    }
if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000"))
    )

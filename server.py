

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

import math

@mcp.tool()
def rcc_column_design(
    width_mm: float,
    depth_mm: float,
    fck_mpa: float,
    fy_mpa: float,
    factored_load_kn: float,
    effective_length_x_mm: float,
    effective_length_y_mm: float,
    number_of_bars: int,
    bar_diameter_mm: float,
    tie_diameter_mm: float = 8
):
    """
    Preliminary RCC rectangular tied column calculation.
    IS 456:2000 axial capacity check for short columns.
    Not a complete structural design.
    """

    if min(width_mm, depth_mm, fck_mpa, fy_mpa,
           factored_load_kn, effective_length_x_mm,
           effective_length_y_mm, bar_diameter_mm,
           tie_diameter_mm) <= 0:
        return {"status": "error", "message": "All dimensions and strengths must be positive."}

    if number_of_bars < 4:
        return {"status": "error", "message": "Rectangular column requires at least 4 longitudinal bars."}

    Ag = width_mm * depth_mm
    bar_area = math.pi * bar_diameter_mm**2 / 4
    Ast_provided = number_of_bars * bar_area
    Ac = Ag - Ast_provided

    if Ac <= 0:
        return {"status": "error", "message": "Provided reinforcement exceeds gross column area."}

    steel_percent = Ast_provided / Ag * 100
    Ast_min = 0.008 * Ag
    Ast_max = 0.06 * Ag

    # IS 456 short column slenderness checks
    slenderness_x = effective_length_x_mm / width_mm
    slenderness_y = effective_length_y_mm / depth_mm

    is_short = slenderness_x <= 12 and slenderness_y <= 12

    # Minimum eccentricity checks
    emin_x = max(
        effective_length_x_mm / 500 + width_mm / 30, 20
    )
    emin_y = max(
        effective_length_y_mm / 500 + depth_mm / 30, 20
    )

    eccentricity_ok = (
        emin_x <= 0.05 * width_mm
        and emin_y <= 0.05 * depth_mm
    )

    # IS 456 Clause 39.3 axial capacity expression
    axial_capacity_kn = (
        0.4 * fck_mpa * Ac
        + 0.67 * fy_mpa * Ast_provided
    ) / 1000

    # Preliminary required longitudinal steel
    denominator = 0.67 * fy_mpa - 0.4 * fck_mpa

    if denominator <= 0:
        return {"status": "error", "message": "Invalid material strength combination."}

    Ast_required = max(
        Ast_min,
        (factored_load_kn * 1000 - 0.4 * fck_mpa * Ag) / denominator
    )

    # Lateral tie spacing limits
    tie_min_diameter = max(6, bar_diameter_mm / 4)
    tie_max_spacing = min(
        width_mm,
        depth_mm,
        16 * bar_diameter_mm,
        300
    )

    capacity_ok = axial_capacity_kn >= factored_load_kn
    steel_ok = Ast_min <= Ast_provided <= Ast_max
    tie_diameter_ok = tie_diameter_mm >= tie_min_diameter

    axial_formula_applicable = is_short and eccentricity_ok

    return {
        "status": "success",
        "design_type": "Preliminary short tied rectangular column",
        "gross_area_mm2": round(Ag, 2),
        "minimum_steel_mm2": round(Ast_min, 2),
        "maximum_steel_mm2": round(Ast_max, 2),
        "required_steel_mm2": round(Ast_required, 2),
        "provided_steel_mm2": round(Ast_provided, 2),
        "steel_percentage": round(steel_percent, 2),
        "axial_capacity_kn": round(axial_capacity_kn, 2),
        "factored_load_kn": factored_load_kn,
        "slenderness_x": round(slenderness_x, 2),
        "slenderness_y": round(slenderness_y, 2),
        "minimum_eccentricity_x_mm": round(emin_x, 2),
        "minimum_eccentricity_y_mm": round(emin_y, 2),
        "maximum_tie_spacing_mm": round(tie_max_spacing, 2),
        "minimum_tie_diameter_mm": round(tie_min_diameter, 2),
        "checks": {
            "short_column": is_short,
            "minimum_eccentricity_condition": eccentricity_ok,
            "axial_formula_applicable": axial_formula_applicable,
            "axial_capacity_check": capacity_ok,
            "reinforcement_percentage_check": steel_ok,
            "tie_diameter_check": tie_diameter_ok
        },
        "warning": "Preliminary axial check only. If any applicability check fails, a full axial-moment interaction design and detailing verification is required. Do not use this output directly for construction."
    }
if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000"))
    )

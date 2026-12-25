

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

@mcp.tool()
def rcc_slab_design(
    design_type: str,
    span_x_m: float,
    span_y_m: float,
    thickness_mm: float,
    cover_mm: float,
    fck_mpa: float,
    fy_mpa: float,
    live_load_kn_m2: float,
    floor_finish_kn_m2: float = 1.0,
    bar_diameter_mm: float = 10,
    distribution_bar_diameter_mm: float = 8,
    support_type: str = "simply_supported",
    moment_coefficient: float = 0.125,
    alpha_x: float = 0.062,
    alpha_y: float = 0.047
):
    """
    Preliminary RCC slab flexural design calculator.
    IS 456:2000 basis.
    One-way and two-way slab calculations.
    Not a complete structural design.
    """

    if design_type not in ["one_way", "two_way"]:
        return {"status": "error", "message": "design_type must be one_way or two_way."}

    if support_type not in ["simply_supported", "cantilever", "custom"]:
        return {"status": "error", "message": "Invalid support_type."}

    values = [
        span_x_m, span_y_m, thickness_mm, cover_mm,
        fck_mpa, fy_mpa, live_load_kn_m2,
        floor_finish_kn_m2, bar_diameter_mm,
        distribution_bar_diameter_mm
    ]

    if any(v <= 0 for v in values):
        return {"status": "error", "message": "All dimensions, loads and material strengths must be positive."}

    if cover_mm + bar_diameter_mm >= thickness_mm:
        return {"status": "error", "message": "Insufficient slab depth for the specified cover and bars."}

    if design_type == "two_way" and span_y_m / span_x_m >= 2:
        return {
            "status": "error",
            "message": "For two-way slab design, longer span / shorter span must be less than 2. Check one-way slab design."
        }

    if design_type == "one_way":
        if support_type == "simply_supported":
            coefficient = 0.125
        elif support_type == "cantilever":
            coefficient = 0.5
        else:
            if moment_coefficient <= 0:
                return {"status": "error", "message": "Custom moment coefficient must be positive."}
            coefficient = moment_coefficient

    if design_type == "two_way" and (alpha_x <= 0 or alpha_y <= 0):
        return {"status": "error", "message": "Two-way slab coefficients must be positive."}

    # Loads per square metre
    self_weight = (thickness_mm / 1000) * 25
    dead_load = self_weight + floor_finish_kn_m2
    service_load = dead_load + live_load_kn_m2
    factored_load = 1.5 * service_load

    # Slab design strip width
    b = 1000

    # IS 456 limiting neutral axis ratio
    if fy_mpa <= 250:
        xu_max_ratio = 0.53
        min_steel_percent = 0.15
    elif fy_mpa <= 415:
        xu_max_ratio = 0.48
        min_steel_percent = 0.12
    else:
        xu_max_ratio = 0.46
        min_steel_percent = 0.12

    def calculate_steel(moment_knm, effective_depth):
        Mu = moment_knm * 1e6

        xu_max = xu_max_ratio * effective_depth
        Ast_min = min_steel_percent / 100 * b * thickness_mm

        Ast_lim = (
            0.36 * fck_mpa * b * xu_max
            / (0.87 * fy_mpa)
        )

        Mu_lim = (
            0.36 * fck_mpa * b * xu_max
            * (effective_depth - 0.42 * xu_max)
        )

        if Mu > Mu_lim:
            return {
                "status": "error",
                "message": "Moment exceeds limiting moment. Increase slab depth or redesign."
            }

        low = 0.0
        high = Ast_lim

        for _ in range(100):
            mid = (low + high) / 2
            xu = 0.87 * fy_mpa * mid / (0.36 * fck_mpa * b)

            capacity = (
                0.87 * fy_mpa * mid
                * (effective_depth - 0.42 * xu)
            )

            if capacity < Mu:
                low = mid
            else:
                high = mid

        Ast_required = max(high, Ast_min)

        bar_area = math.pi * bar_diameter_mm**2 / 4
        spacing = (bar_area * 1000 / Ast_required)

        max_spacing = min(3 * effective_depth, 300)
        provided_spacing = min(spacing, max_spacing)

        Ast_provided = bar_area * 1000 / provided_spacing

        return {
            "required_Ast_mm2_per_m": round(Ast_required, 2),
            "minimum_Ast_mm2_per_m": round(Ast_min, 2),
            "provided_Ast_mm2_per_m": round(Ast_provided, 2),
            "bar_diameter_mm": bar_diameter_mm,
            "bar_spacing_mm": round(provided_spacing, 2),
            "maximum_spacing_mm": round(max_spacing, 2),
            "limiting_moment_kNm_per_m": round(Mu_lim / 1e6, 2),
            "moment_kNm_per_m": round(moment_knm, 2),
            "flexural_capacity_check": Ast_provided >= Ast_required
        }

    d_x = thickness_mm - cover_mm - bar_diameter_mm / 2

    if design_type == "one_way":
        moment_x = (
            coefficient * factored_load
            * span_x_m**2
        )

        main_steel = calculate_steel(moment_x, d_x)

        if main_steel.get("status") == "error":
            return main_steel

        # Distribution steel: minimum slab reinforcement
        dist_area = math.pi * distribution_bar_diameter_mm**2 / 4
        dist_Ast_min = min_steel_percent / 100 * 1000 * thickness_mm
        dist_spacing = min(
            dist_area * 1000 / dist_Ast_min,
            min(5 * thickness_mm, 450)
        )

        return {
            "status": "success",
            "design_type": "One-way slab",
            "self_weight_kn_m2": round(self_weight, 2),
            "dead_load_kn_m2": round(dead_load, 2),
            "service_load_kn_m2": round(service_load, 2),
            "factored_load_kn_m2": round(factored_load, 2),
            "effective_depth_mm": round(d_x, 2),
            "main_reinforcement": main_steel,
            "distribution_reinforcement": {
                "minimum_Ast_mm2_per_m": round(dist_Ast_min, 2),
                "bar_diameter_mm": distribution_bar_diameter_mm,
                "spacing_mm": round(dist_spacing, 2)
            },
            "warning": "Preliminary flexural design only. Shear, deflection, development length, support moments and detailing must be checked separately."
        }

    # Two-way slab: shorter span is span_x
    d_y = thickness_mm - cover_mm - bar_diameter_mm * 1.5

    if d_y <= 0:
        return {"status": "error", "message": "Insufficient effective depth for second reinforcement layer."}

    moment_x = alpha_x * factored_load * span_x_m**2
    moment_y = alpha_y * factored_load * span_x_m**2

    steel_x = calculate_steel(moment_x, d_x)
    steel_y = calculate_steel(moment_y, d_y)

    if steel_x.get("status") == "error":
        return {"status": "error", "direction": "X", "details": steel_x}

    if steel_y.get("status") == "error":
        return {"status": "error", "direction": "Y", "details": steel_y}

    return {
        "status": "success",
        "design_type": "Two-way slab",
        "span_ratio": round(span_y_m / span_x_m, 2),
        "self_weight_kn_m2": round(self_weight, 2),
        "dead_load_kn_m2": round(dead_load, 2),
        "service_load_kn_m2": round(service_load, 2),
        "factored_load_kn_m2": round(factored_load, 2),
        "short_direction_X": steel_x,
        "long_direction_Y": steel_y,
        "warning": "User-supplied alpha coefficients must be selected from the applicable IS 456 moment coefficient tables for the actual support conditions and aspect ratio. Preliminary flexural design only; other structural checks are not included."
    }

@mcp.tool()
def rcc_footing_design(
    column_load_kn: float,
    sbc_kn_m2: float,
    footing_length_m: float,
    footing_width_m: float,
    column_length_mm: float,
    column_width_mm: float,
    thickness_mm: float,
    cover_mm: float,
    fck_mpa: float,
    fy_mpa: float,
    bar_diameter_mm: float = 12,
    footing_weight_factor: float = 1.10
):
    """
    Preliminary isolated rectangular RCC footing calculator.
    IS 456:2000 basis.
    Not a complete structural design.
    """

    values = [
        column_load_kn, sbc_kn_m2,
        footing_length_m, footing_width_m,
        column_length_mm, column_width_mm,
        thickness_mm, cover_mm, fck_mpa,
        fy_mpa, bar_diameter_mm, footing_weight_factor
    ]

    if any(v <= 0 for v in values):
        return {
            "status": "error",
            "message": "All inputs must be positive."
        }

    if (column_length_mm / 1000 >= footing_length_m
            or column_width_mm / 1000 >= footing_width_m):
        return {
            "status": "error",
            "message": "Footing must be larger than the column in both directions."
        }

    area = footing_length_m * footing_width_m
    self_weight = (
        area * (thickness_mm / 1000) * 25
        * footing_weight_factor
    )

    # Gross service soil pressure
    service_total_load = column_load_kn + self_weight
    service_pressure = service_total_load / area

    # Net factored pressure for structural design.
    # Footing self-weight is excluded from this net pressure.
    factored_column_load = 1.5 * column_load_kn
    qu = factored_column_load / area

    # Effective depth
    d = thickness_mm - cover_mm - bar_diameter_mm / 2

    if d <= 0:
        return {
            "status": "error",
            "message": "Effective depth is zero or negative."
        }

    lx = footing_length_m - column_length_mm / 1000
    ly = footing_width_m - column_width_mm / 1000

    projection_x = lx / 2
    projection_y = ly / 2

    # Flexural moments at column faces, per metre width
    Mu_x = qu * projection_x**2 / 2
    Mu_y = qu * projection_y**2 / 2

    # Minimum reinforcement assumption for HYSD bars
    Ast_min = 0.0012 * 1000 * thickness_mm

    xu_max_ratio = 0.48 if fy_mpa <= 415 else 0.46

    def flexural_steel(moment_knm):
        Mu = moment_knm * 1e6
        xu_max = xu_max_ratio * d

        Mu_lim = (
            0.36 * fck_mpa * 1000 * xu_max
            * (d - 0.42 * xu_max)
        )

        if Mu > Mu_lim:
            return {
                "status": "error",
                "message": "Moment exceeds limiting moment. Increase depth or redesign."
            }

        low = 0.0
        high = 0.04 * 1000 * thickness_mm

        for _ in range(100):
            mid = (low + high) / 2
            xu = 0.87 * fy_mpa * mid / (
                0.36 * fck_mpa * 1000
            )

            capacity = (
                0.87 * fy_mpa * mid
                * (d - 0.42 * xu)
            )

            if capacity < Mu:
                low = mid
            else:
                high = mid

        Ast_req = max(high, Ast_min)

        bar_area = math.pi * bar_diameter_mm**2 / 4
        spacing = min(
            bar_area * 1000 / Ast_req,
            300
        )

        Ast_provided = bar_area * 1000 / spacing

        return {
            "required_Ast_mm2_per_m": round(Ast_req, 2),
            "provided_Ast_mm2_per_m": round(Ast_provided, 2),
            "minimum_Ast_mm2_per_m": round(Ast_min, 2),
            "bar_diameter_mm": bar_diameter_mm,
            "spacing_mm": round(spacing, 2),
            "moment_kNm_per_m": round(moment_knm, 2),
            "limiting_moment_kNm_per_m": round(Mu_lim / 1e6, 2),
            "flexural_check": Ast_provided >= Ast_req
        }

    steel_x = flexural_steel(Mu_x)
    steel_y = flexural_steel(Mu_y)

    if steel_x.get("status") == "error":
        return {"status": "error", "direction": "X", "details": steel_x}

    if steel_y.get("status") == "error":
        return {"status": "error", "direction": "Y", "details": steel_y}

    # One-way shear stress at distance d from column face
    d_m = d / 1000

    shear_depth_x = max(0, projection_x - d_m)
    shear_depth_y = max(0, projection_y - d_m)

    Vx_kn_per_m = qu * shear_depth_x
    Vy_kn_per_m = qu * shear_depth_y

    tau_x = Vx_kn_per_m * 1000 / (1000 * d)
    tau_y = Vy_kn_per_m * 1000 / (1000 * d)

    # Punching shear at d/2 from column faces
    cx = column_length_mm / 1000
    cy = column_width_mm / 1000

    critical_area = (cx + d_m) * (cy + d_m)
    critical_perimeter = 2 * (cx + cy + 2 * d_m)

    punching_force = max(
        0,
        factored_column_load - qu * critical_area
    )

    punching_stress = (
        punching_force * 1000
        / (critical_perimeter * 1000 * d)
    )

    beta_c = min(cx, cy) / max(cx, cy)
    ks = min(1.0, 0.5 + beta_c)

    punching_capacity = ks * 0.25 * math.sqrt(fck_mpa)

    # Development length estimate.
    # Approximate M25-and-above bond stress; verify Table 26.
    if fck_mpa >= 25:
        tau_bd_plain = 1.4
    elif fck_mpa >= 20:
        tau_bd_plain = 1.2
    elif fck_mpa >= 15:
        tau_bd_plain = 1.0
    else:
        tau_bd_plain = 0.7

    tau_bd = tau_bd_plain * 1.6

    development_length = (
        bar_diameter_mm * 0.87 * fy_mpa
        / (4 * tau_bd)
    )

    return {
        "status": "success",
        "design_type": "Isolated rectangular footing - preliminary",

        "footing_area_m2": round(area, 3),
        "estimated_footing_weight_kn": round(self_weight, 2),
        "service_total_load_kn": round(service_total_load, 2),
        "service_soil_pressure_kn_m2": round(service_pressure, 2),
        "allowable_sbc_kn_m2": sbc_kn_m2,
        "SBC_check": service_pressure <= sbc_kn_m2,

        "factored_column_load_kn": round(factored_column_load, 2),
        "net_factored_soil_pressure_kn_m2": round(qu, 2),

        "effective_depth_mm": round(d, 2),

        "flexural_design_X": steel_x,
        "flexural_design_Y": steel_y,

        "one_way_shear": {
            "stress_X_mpa": round(tau_x, 3),
            "stress_Y_mpa": round(tau_y, 3),
            "note": "Compare demand with applicable IS 456 Table 19 concrete shear strength. No pass/fail conclusion is made."
        },

        "punching_shear": {
            "critical_perimeter_m": round(critical_perimeter, 3),
            "punching_stress_mpa": round(punching_stress, 3),
            "permissible_stress_mpa": round(punching_capacity, 3),
            "screening_check": punching_stress <= punching_capacity
        },

        "development_length": {
            "estimated_Ld_mm": round(development_length, 2),
            "note": "Verify bond stress, bar type, anchorage and actual detailing using IS 456 Table 26."
        },

        "warnings": [
            "Assumes concentric axial column load and uniform soil pressure.",
            "SBC check uses estimated footing self-weight only; backfill and groundwater effects are excluded.",
            "One-way shear requires IS 456 Table 19 verification.",
            "Punching shear screening does not replace full critical perimeter and detailing checks.",
            "Check reinforcement distribution, anchorage, dowels, cover and development length.",
            "No eccentric, biaxial, seismic, settlement or geotechnical design is included.",
            "Not approved for construction; qualified structural engineer verification is mandatory."
        ]
    }

@mcp.tool()
def rcc_staircase_design(
    floor_height_mm: float,
    riser_mm: float,
    tread_mm: float,
    tread_count: int,
    waist_thickness_mm: float,
    cover_mm: float,
    fck_mpa: float,
    fy_mpa: float,
    live_load_kn_m2: float,
    floor_finish_kn_m2: float = 1.0,
    bar_diameter_mm: float = 12,
    distribution_bar_diameter_mm: float = 8,
    support_type: str = "simply_supported"
):
    """
    Preliminary longitudinal RCC waist-slab staircase calculator.
    IS 456:2000 basis.
    One metre width design strip.
    Not a complete staircase structural design.
    """

    values = [
        floor_height_mm, riser_mm, tread_mm,
        waist_thickness_mm, cover_mm,
        fck_mpa, fy_mpa, live_load_kn_m2,
        floor_finish_kn_m2, bar_diameter_mm,
        distribution_bar_diameter_mm
    ]

    if any(v <= 0 for v in values):
        return {
            "status": "error",
            "message": "All dimensions, loads and material strengths must be positive."
        }

    if tread_count < 1:
        return {
            "status": "error",
            "message": "Tread count must be at least 1."
        }

    if support_type not in ["simply_supported", "cantilever"]:
        return {
            "status": "error",
            "message": "Support type must be simply_supported or cantilever."
        }

    if riser_mm >= floor_height_mm:
        return {
            "status": "error",
            "message": "Riser must be smaller than floor height."
        }

    if cover_mm + bar_diameter_mm >= waist_thickness_mm:
        return {
            "status": "error",
            "message": "Insufficient waist slab effective depth."
        }

    import math

    number_of_risers = round(floor_height_mm / riser_mm)

    actual_riser = floor_height_mm / number_of_risers

    # Staircase geometry
    total_rise_m = floor_height_mm / 1000
    actual_riser_m = actual_riser / 1000
    tread_m = tread_mm / 1000

    horizontal_run_m = tread_count * tread_m

    slope_angle_rad = math.atan(
        total_rise_m / horizontal_run_m
    )

    slope_angle_deg = math.degrees(slope_angle_rad)
    cos_theta = math.cos(slope_angle_rad)

    # Effective depth of waist slab
    d = waist_thickness_mm - cover_mm - bar_diameter_mm / 2

    if d <= 0:
        return {
            "status": "error",
            "message": "Effective depth is not positive."
        }

    # Loads per square metre of horizontal projection
    waist_self_weight = (
        25 * (waist_thickness_mm / 1000) / cos_theta
    )

    step_weight = 25 * actual_riser_m / 2

    dead_load = (
        waist_self_weight
        + step_weight
        + floor_finish_kn_m2
    )

    service_load = dead_load + live_load_kn_m2
    factored_load = 1.5 * service_load

    # One metre wide strip
    b = 1000

    # Simple support moment coefficients
    if support_type == "simply_supported":
        moment_coefficient = 0.125
    else:
        moment_coefficient = 0.5

    Mu = (
        moment_coefficient
        * factored_load
        * horizontal_run_m**2
    )

    # IS 456 limiting neutral axis ratio
    if fy_mpa <= 250:
        xu_max_ratio = 0.53
        min_steel_percent = 0.15
    elif fy_mpa <= 415:
        xu_max_ratio = 0.48
        min_steel_percent = 0.12
    else:
        xu_max_ratio = 0.46
        min_steel_percent = 0.12

    xu_max = xu_max_ratio * d

    Mu_lim = (
        0.36 * fck_mpa * b * xu_max
        * (d - 0.42 * xu_max)
    ) / 1e6

    if Mu > Mu_lim:
        return {
            "status": "error",
            "message": "Moment exceeds limiting moment. Increase waist slab depth or redesign.",
            "factored_moment_kNm_per_m": round(Mu, 2),
            "limiting_moment_kNm_per_m": round(Mu_lim, 2)
        }

    Ast_min = (
        min_steel_percent / 100
        * b * waist_thickness_mm
    )

    low = 0.0
    high = 0.04 * b * waist_thickness_mm

    for _ in range(100):
        mid = (low + high) / 2

        xu = (
            0.87 * fy_mpa * mid
            / (0.36 * fck_mpa * b)
        )

        capacity = (
            0.87 * fy_mpa * mid
            * (d - 0.42 * xu)
        ) / 1e6

        if capacity < Mu:
            low = mid
        else:
            high = mid

    Ast_required = max(high, Ast_min)

    # Main reinforcement
    main_bar_area = math.pi * bar_diameter_mm**2 / 4

    max_main_spacing = min(3 * d, 300)

    main_spacing = min(
        main_bar_area * 1000 / Ast_required,
        max_main_spacing
    )

    main_Ast_provided = (
        main_bar_area * 1000 / main_spacing
    )

    # Distribution reinforcement
    dist_bar_area = (
        math.pi * distribution_bar_diameter_mm**2 / 4
    )

    dist_Ast_min = Ast_min

    max_dist_spacing = min(
        5 * waist_thickness_mm,
        450
    )

    dist_spacing = min(
        dist_bar_area * 1000 / dist_Ast_min,
        max_dist_spacing
    )

    dist_Ast_provided = (
        dist_bar_area * 1000 / dist_spacing
    )

    # Preliminary one-way shear stress at distance d
    shear_distance_m = max(
        0,
        horizontal_run_m / 2 - d / 1000
    )

    shear_force_kn_per_m = factored_load * shear_distance_m

    nominal_shear_stress = (
        shear_force_kn_per_m * 1000
        / (b * d)
    )

    return {
        "status": "success",
        "design_type": "RCC waist slab staircase - preliminary",

        "geometry": {
            "floor_height_mm": floor_height_mm,
            "number_of_risers": number_of_risers,
            "actual_riser_mm": round(actual_riser, 2),
            "tread_mm": tread_mm,
            "tread_count": tread_count,
            "horizontal_run_m": round(horizontal_run_m, 3),
            "slope_angle_degrees": round(slope_angle_deg, 2),
            "support_type": support_type
        },

        "loads_kn_m2": {
            "waist_slab_self_weight": round(waist_self_weight, 2),
            "step_weight": round(step_weight, 2),
            "floor_finish": floor_finish_kn_m2,
            "dead_load": round(dead_load, 2),
            "live_load": live_load_kn_m2,
            "service_load": round(service_load, 2),
            "factored_load": round(factored_load, 2)
        },

        "flexural_design": {
            "effective_depth_mm": round(d, 2),
            "factored_moment_kNm_per_m": round(Mu, 2),
            "limiting_moment_kNm_per_m": round(Mu_lim, 2),
            "required_Ast_mm2_per_m": round(Ast_required, 2),
            "provided_Ast_mm2_per_m": round(main_Ast_provided, 2),
            "main_bar_diameter_mm": bar_diameter_mm,
            "main_bar_spacing_mm": round(main_spacing, 2)
        },

        "distribution_reinforcement": {
            "minimum_Ast_mm2_per_m": round(dist_Ast_min, 2),
            "provided_Ast_mm2_per_m": round(dist_Ast_provided, 2),
            "bar_diameter_mm": distribution_bar_diameter_mm,
            "spacing_mm": round(dist_spacing, 2)
        },

        "shear_screening": {
            "nominal_shear_stress_mpa": round(nominal_shear_stress, 3),
            "note": "Compare with applicable IS 456 Table 19 and verify actual support shear."
        },

        "checks": {
            "flexural_limiting_moment": Mu <= Mu_lim,
            "main_reinforcement": main_Ast_provided >= Ast_required,
            "distribution_reinforcement": dist_Ast_provided >= dist_Ast_min
        },

        "warnings": [
            "Assumes a straight waist slab spanning longitudinally.",
            "Landing, support beams and landing loads are excluded.",
            "Support moment coefficients are simplified assumptions.",
            "Deflection, development length and full shear design are not verified.",
            "Check actual staircase geometry, reinforcement anchorage and detailing.",
            "Not approved for construction. Qualified structural engineer verification is mandatory."
        ]
    }

# ==========================================
# CIVIL ENGINEER PRO - 16 ADDITIONAL TOOLS
# ==========================================

import math


# 10. RCC RETAINING WALL PRELIMINARY CHECK
@mcp.tool()
def rcc_retaining_wall_design(
    height_m: float,
    soil_unit_weight_kn_m3: float = 18,
    friction_angle_deg: float = 30,
    surcharge_kn_m2: float = 0
) -> dict:
    """Preliminary active earth pressure calculation for retaining wall."""
    if height_m <= 0 or soil_unit_weight_kn_m3 <= 0:
        return {"error": "Height and soil unit weight must be positive."}
    if not 0 < friction_angle_deg < 90 or surcharge_kn_m2 < 0:
        return {"error": "Invalid friction angle or surcharge."}

    phi = math.radians(friction_angle_deg)
    ka = (1 - math.sin(phi)) / (1 + math.sin(phi))
    soil_pressure = 0.5 * ka * soil_unit_weight_kn_m3 * height_m**2
    surcharge_pressure = ka * surcharge_kn_m2 * height_m
    total = soil_pressure + surcharge_pressure

    return {
        "active_pressure_coefficient": round(ka, 3),
        "soil_thrust_kN_per_m": round(soil_pressure, 2),
        "surcharge_thrust_kN_per_m": round(surcharge_pressure, 2),
        "total_horizontal_thrust_kN_per_m": round(total, 2),
        "status": "Preliminary only. Check water pressure, sliding, overturning, bearing and structural design."
    }


# 11. BEAM LOAD CALCULATOR
@mcp.tool()
def beam_load_calculator(
    span_m: float,
    width_m: float,
    depth_m: float,
    concrete_density_kn_m3: float = 25,
    additional_load_kn_m: float = 0
) -> dict:
    """Calculate beam self-weight and total uniformly distributed load."""
    if min(span_m, width_m, depth_m) <= 0 or additional_load_kn_m < 0:
        return {"error": "Dimensions must be positive and additional load non-negative."}

    self_weight = width_m * depth_m * concrete_density_kn_m3
    total_udl = self_weight + additional_load_kn_m

    return {
        "self_weight_kN_per_m": round(self_weight, 2),
        "total_load_kN_per_m": round(total_udl, 2),
        "total_load_kN": round(total_udl * span_m, 2),
        "simply_supported_max_moment_kNm": round(total_udl * span_m**2 / 8, 2),
        "simply_supported_max_shear_kN": round(total_udl * span_m / 2, 2)
    }


# 12. COLUMN LOAD CALCULATOR
@mcp.tool()
def column_load_calculator(
    floors: int,
    floor_load_kn: float,
    column_self_weight_kn: float = 0,
    beam_load_kn: float = 0
) -> dict:
    """Calculate accumulated service load on a column."""
    if floors <= 0 or min(floor_load_kn, column_self_weight_kn, beam_load_kn) < 0:
        return {"error": "Floors must be positive and loads non-negative."}

    total = floors * (floor_load_kn + beam_load_kn) + column_self_weight_kn
    return {
        "service_load_kN": round(total, 2),
        "floors": floors,
        "note": "Load estimate only; include tributary area, load combinations, moments and seismic effects."
    }


# 13. BAR BENDING SCHEDULE
@mcp.tool()
def bar_bending_schedule(
    bar_diameter_mm: float,
    number_of_bars: int,
    cutting_length_m: float
) -> dict:
    """Basic straight bar BBS and steel weight calculator."""
    if min(bar_diameter_mm, number_of_bars, cutting_length_m) <= 0:
        return {"error": "All inputs must be positive."}

    unit_weight = bar_diameter_mm**2 / 162
    total_length = number_of_bars * cutting_length_m
    total_weight = total_length * unit_weight

    return {
        "bar_diameter_mm": bar_diameter_mm,
        "number_of_bars": number_of_bars,
        "total_length_m": round(total_length, 2),
        "unit_weight_kg_per_m": round(unit_weight, 3),
        "total_steel_weight_kg": round(total_weight, 2),
        "note": "Add actual hooks, bends, laps and anchorage allowances to cutting lengths."
    }


# 14. CONSTRUCTION COST ESTIMATOR
@mcp.tool()
def construction_cost_estimator(
    built_up_area_sqft: float,
    rate_per_sqft: float,
    extra_cost: float = 0
) -> dict:
    """Estimate construction cost from built-up area and rate."""
    if min(built_up_area_sqft, rate_per_sqft) <= 0 or extra_cost < 0:
        return {"error": "Area and rate must be positive; extra cost cannot be negative."}

    base = built_up_area_sqft * rate_per_sqft
    return {
        "base_cost": round(base, 2),
        "extra_cost": round(extra_cost, 2),
        "total_estimated_cost": round(base + extra_cost, 2),
        "note": "Estimate only; verify specifications, taxes, labour and local market rates."
    }


# 15. CEMENT SAND AGGREGATE CALCULATOR
@mcp.tool()
def cement_sand_aggregate_calculator(
    wet_volume_m3: float,
    cement_ratio: float,
    sand_ratio: float,
    aggregate_ratio: float,
    dry_volume_factor: float = 1.54
) -> dict:
    """Estimate materials for nominal concrete mix proportions."""
    if min(wet_volume_m3, cement_ratio, sand_ratio, aggregate_ratio, dry_volume_factor) <= 0:
        return {"error": "All inputs must be positive."}

    total_ratio = cement_ratio + sand_ratio + aggregate_ratio
    dry_volume = wet_volume_m3 * dry_volume_factor

    cement_volume = dry_volume * cement_ratio / total_ratio
    sand_volume = dry_volume * sand_ratio / total_ratio
    aggregate_volume = dry_volume * aggregate_ratio / total_ratio

    return {
        "cement_bags_approx": round(cement_volume / 0.0347, 2),
        "sand_volume_m3": round(sand_volume, 3),
        "aggregate_volume_m3": round(aggregate_volume, 3),
        "dry_volume_m3": round(dry_volume, 3),
        "note": "Nominal proportion estimate only; use approved mix design for structural concrete."
    }


# 16. PLASTER CALCULATOR
@mcp.tool()
def plaster_calculator(
    wall_area_m2: float,
    thickness_mm: float,
    cement_ratio: float = 1,
    sand_ratio: float = 4
) -> dict:
    """Estimate cement and sand for plaster."""
    if min(wall_area_m2, thickness_mm, cement_ratio, sand_ratio) <= 0:
        return {"error": "All inputs must be positive."}

    wet_volume = wall_area_m2 * thickness_mm / 1000
    dry_volume = wet_volume * 1.33
    total_ratio = cement_ratio + sand_ratio

    cement_volume = dry_volume * cement_ratio / total_ratio
    sand_volume = dry_volume * sand_ratio / total_ratio

    return {
        "wet_mortar_volume_m3": round(wet_volume, 3),
        "cement_bags_approx": round(cement_volume / 0.0347, 2),
        "sand_volume_m3": round(sand_volume, 3)
    }


# 17. TILE CALCULATOR
@mcp.tool()
def tile_calculator(
    floor_area_sqft: float,
    tile_length_mm: float,
    tile_width_mm: float,
    wastage_percent: float = 5
) -> dict:
    """Calculate approximate tile quantity."""
    if min(floor_area_sqft, tile_length_mm, tile_width_mm) <= 0:
        return {"error": "Area and tile dimensions must be positive."}
    if not 0 <= wastage_percent <= 50:
        return {"error": "Wastage must be between 0 and 50 percent."}

    tile_area_sqft = (tile_length_mm * tile_width_mm) / 92903.04
    count = math.ceil(floor_area_sqft / tile_area_sqft * (1 + wastage_percent / 100))

    return {
        "tile_area_sqft": round(tile_area_sqft, 3),
        "tiles_required": count,
        "wastage_percent": wastage_percent
    }


# 18. PAINT CALCULATOR
@mcp.tool()
def paint_calculator(
    wall_area_m2: float,
    coats: int = 2,
    coverage_m2_per_litre: float = 10
) -> dict:
    """Estimate paint quantity."""
    if min(wall_area_m2, coats, coverage_m2_per_litre) <= 0:
        return {"error": "All inputs must be positive."}

    litres = wall_area_m2 * coats / coverage_m2_per_litre
    return {
        "paint_required_litres": round(litres, 2),
        "area_m2": wall_area_m2,
        "coats": coats
    }


# 19. SURVEYING CALCULATOR
@mcp.tool()
def surveying_calculator(
    backsight_m: float,
    foresight_m: float,
    benchmark_rl_m: float
) -> dict:
    """Calculate height of instrument and reduced level."""
    hi = benchmark_rl_m + backsight_m
    rl = hi - foresight_m

    return {
        "height_of_instrument_m": round(hi, 3),
        "reduced_level_m": round(rl, 3)
    }


# 20. EARTHWORK CALCULATOR
@mcp.tool()
def earthwork_calculator(
    length_m: float,
    width_m: float,
    depth1_m: float,
    depth2_m: float = None
) -> dict:
    """Calculate earthwork volume using average end area method."""
    if depth2_m is None:
        depth2_m = depth1_m

    if min(length_m, width_m, depth1_m, depth2_m) < 0:
        return {"error": "Dimensions and depths cannot be negative."}

    area1 = width_m * depth1_m
    area2 = width_m * depth2_m
    volume = length_m * (area1 + area2) / 2

    return {
        "earthwork_volume_m3": round(volume, 3),
        "end_area_1_m2": round(area1, 3),
        "end_area_2_m2": round(area2, 3)
    }


# 21. ROAD QUANTITY CALCULATOR
@mcp.tool()
def road_quantity_calculator(
    length_m: float,
    width_m: float,
    thickness_mm: float
) -> dict:
    """Calculate road layer material volume."""
    if min(length_m, width_m, thickness_mm) <= 0:
        return {"error": "All inputs must be positive."}

    volume = length_m * width_m * thickness_mm / 1000
    return {
        "road_area_m2": round(length_m * width_m, 2),
        "layer_volume_m3": round(volume, 3)
    }


# 22. WATER TANK CALCULATOR
@mcp.tool()
def water_tank_calculator(
    length_m: float,
    width_m: float,
    water_depth_m: float
) -> dict:
    """Calculate rectangular water tank capacity."""
    if min(length_m, width_m, water_depth_m) <= 0:
        return {"error": "All dimensions must be positive."}

    volume = length_m * width_m * water_depth_m
    return {
        "capacity_litres": round(volume * 1000, 2),
        "capacity_m3": round(volume, 3)
    }


# 23. UNIT CONVERSION CALCULATOR
@mcp.tool()
def civil_unit_converter(
    value: float,
    from_unit: str,
    to_unit: str
) -> dict:
    """Convert common civil engineering length, area, volume and weight units."""
    units = {
        "m": ("length", 1),
        "mm": ("length", 0.001),
        "cm": ("length", 0.01),
        "ft": ("length", 0.3048),
        "inch": ("length", 0.0254),
        "m2": ("area", 1),
        "sqft": ("area", 0.09290304),
        "m3": ("volume", 1),
        "litre": ("volume", 0.001),
        "cft": ("volume", 0.02831685),
        "kg": ("mass", 1),
        "tonne": ("mass", 1000)
    }

    if from_unit not in units or to_unit not in units:
        return {"error": "Unsupported unit."}

    type1, factor1 = units[from_unit]
    type2, factor2 = units[to_unit]

    if type1 != type2:
        return {"error": "Units must belong to the same category."}

    result = value * factor1 / factor2
    return {
        "converted_value": round(result, 6),
        "from_unit": from_unit,
        "to_unit": to_unit
    }


# 24. CONCRETE MIX DESIGN ASSISTANT
@mcp.tool()
def concrete_mix_design_assistant(
    grade: str,
    target_mean_strength_mpa: float,
    water_cement_ratio: float,
    water_content_kg_m3: float
) -> dict:
    """Preliminary mix proportion helper, not an approved mix design."""
    if min(target_mean_strength_mpa, water_cement_ratio, water_content_kg_m3) <= 0:
        return {"error": "All values must be positive."}
    if water_cement_ratio > 1:
        return {"error": "Water cement ratio should be checked."}

    cement = water_content_kg_m3 / water_cement_ratio

    return {
        "grade": grade,
        "target_mean_strength_mpa": target_mean_strength_mpa,
        "water_content_kg_m3": water_content_kg_m3,
        "water_cement_ratio": water_cement_ratio,
        "cement_content_kg_m3": round(cement, 2),
        "note": "Aggregate proportions, durability, trial mixes and IS 10262 checks are still required."
    }


# 25. FOUNDATION ESTIMATOR
@mcp.tool()
def foundation_estimator(
    column_load_kn: float,
    safe_bearing_capacity_kn_m2: float,
    depth_factor: float = 1.1
) -> dict:
    """Preliminary isolated footing area estimator."""
    if min(column_load_kn, safe_bearing_capacity_kn_m2, depth_factor) <= 0:
        return {"error": "All inputs must be positive."}

    required_area = column_load_kn * depth_factor / safe_bearing_capacity_kn_m2
    square_side = math.sqrt(required_area)

    return {
        "required_area_m2": round(required_area, 3),
        "approx_square_footing_side_m": round(square_side, 3),
        "note": "Preliminary sizing only. Check moments, eccentricity, punching shear, one-way shear and settlement."
    }


# ==========================================
# END OF 16 ADDITIONAL TOOLS
# ==========================================

# ==============================================
# CIVIL ENGINEER PRO - BUILDING PLANNING MODULE
# 20 ADDITIONAL MCP TOOLS
# Paste above if __name__ == "__main__":
# ==============================================

import math
import json


# 1. VASTU DIRECTION PLANNER
@mcp.tool()
def vastu_direction_planner(facing: str) -> dict:
    """Give traditional Vastu room placement suggestions for a plot."""
    directions = {
        "north": {
            "entrance": "North or suitable north-facing zone",
            "kitchen": "South-East",
            "master_bedroom": "South-West",
            "pooja": "North-East",
            "living": "North or East",
            "toilet": "West or North-West, subject to layout"
        },
        "south": {
            "entrance": "Suitable South-facing zone",
            "kitchen": "South-East",
            "master_bedroom": "South-West",
            "pooja": "North-East",
            "living": "North or East",
            "toilet": "West or North-West, subject to layout"
        },
        "east": {
            "entrance": "East-facing suitable zone",
            "kitchen": "South-East",
            "master_bedroom": "South-West",
            "pooja": "North-East",
            "living": "North or East",
            "toilet": "West or North-West, subject to layout"
        },
        "west": {
            "entrance": "West-facing suitable zone",
            "kitchen": "South-East",
            "master_bedroom": "South-West",
            "pooja": "North-East",
            "living": "North or East",
            "toilet": "West or North-West, subject to layout"
        }
    }
    key = facing.strip().lower()
    if key not in directions:
        return {"error": "Facing must be north, south, east or west."}
    return {
        "facing": key,
        "traditional_vastu_suggestions": directions[key],
        "note": "Traditional guidance only; not a scientific or statutory building rule."
    }


# 2. AUTOMATIC CONCEPT FLOOR PLANNER
@mcp.tool()
def automatic_floor_planner(
    plot_width_ft: float,
    plot_depth_ft: float,
    front_setback_ft: float = 10,
    rear_setback_ft: float = 5,
    side_setback_ft: float = 3
) -> dict:
    """Calculate a buildable rectangular envelope for concept planning."""
    if min(plot_width_ft, plot_depth_ft) <= 0:
        return {"error": "Plot dimensions must be positive."}
    if min(front_setback_ft, rear_setback_ft, side_setback_ft) < 0:
        return {"error": "Setbacks cannot be negative."}

    width = plot_width_ft - 2 * side_setback_ft
    depth = plot_depth_ft - front_setback_ft - rear_setback_ft
    if min(width, depth) <= 0:
        return {"error": "Setbacks leave no usable building area."}

    return {
        "plot_area_sqft": round(plot_width_ft * plot_depth_ft, 2),
        "buildable_width_ft": round(width, 2),
        "buildable_depth_ft": round(depth, 2),
        "maximum_envelope_area_sqft": round(width * depth, 2),
        "note": "Concept envelope only. Confirm local development-control rules."
    }


# 3. MANUAL ROOM PLANNER
@mcp.tool()
def manual_room_planner(
    room_name: str,
    length_ft: float,
    width_ft: float
) -> dict:
    """Calculate room area and perimeter from manually entered dimensions."""
    if min(length_ft, width_ft) <= 0:
        return {"error": "Room dimensions must be positive."}
    return {
        "room": room_name,
        "length_ft": length_ft,
        "width_ft": width_ft,
        "area_sqft": round(length_ft * width_ft, 2),
        "perimeter_ft": round(2 * (length_ft + width_ft), 2)
    }


# 4. ROOM DIMENSION SUGGESTER
@mcp.tool()
def room_dimension_suggester(
    room_type: str,
    target_area_sqft: float
) -> dict:
    """Suggest a simple rectangular room size for a target area."""
    if target_area_sqft <= 0:
        return {"error": "Area must be positive."}
    ratios = {
        "bedroom": 1.25,
        "master bedroom": 1.3,
        "living": 1.5,
        "kitchen": 1.2,
        "bathroom": 1.0,
        "pooja": 1.0,
        "study": 1.2,
        "dining": 1.3,
        "store": 1.0
    }
    key = room_type.strip().lower()
    ratio = ratios.get(key, 1.25)
    width = math.sqrt(target_area_sqft / ratio)
    length = target_area_sqft / width
    return {
        "room_type": room_type,
        "suggested_length_ft": round(length, 2),
        "suggested_width_ft": round(width, 2),
        "area_sqft": target_area_sqft,
        "note": "Concept dimensions; verify furniture, circulation and local requirements."
    }


# 5. DOOR AND WINDOW SCHEDULE
@mcp.tool()
def door_window_schedule(
    door_count: int,
    door_width_ft: float,
    door_height_ft: float,
    window_count: int,
    window_width_ft: float,
    window_height_ft: float
) -> dict:
    """Prepare a basic door and window area schedule."""
    if min(door_count, window_count) < 0 or min(
        door_width_ft, door_height_ft, window_width_ft, window_height_ft
    ) < 0:
        return {"error": "Counts and dimensions cannot be negative."}
    return {
        "door_count": door_count,
        "total_door_area_sqft": round(
            door_count * door_width_ft * door_height_ft, 2
        ),
        "window_count": window_count,
        "total_window_area_sqft": round(
            window_count * window_width_ft * window_height_ft, 2
        )
    }


# 6. PARKING PLANNER
@mcp.tool()
def parking_planner(
    car_count: int,
    car_width_ft: float = 8.5,
    car_length_ft: float = 16,
    circulation_factor: float = 1.5
) -> dict:
    """Estimate parking area including a circulation allowance."""
    if car_count <= 0 or min(car_width_ft, car_length_ft, circulation_factor) <= 0:
        return {"error": "Inputs must be positive."}
    base = car_count * car_width_ft * car_length_ft
    return {
        "car_count": car_count,
        "basic_vehicle_area_sqft": round(base, 2),
        "estimated_total_area_sqft": round(base * circulation_factor, 2),
        "note": "Check turning radius, column positions, ramp and local parking rules."
    }


# 7. STAIRCASE GEOMETRY PLANNER
@mcp.tool()
def staircase_geometry_planner(
    floor_height_ft: float,
    riser_in: float = 7,
    tread_in: float = 10
) -> dict:
    """Estimate stair riser count and horizontal going."""
    if min(floor_height_ft, riser_in, tread_in) <= 0:
        return {"error": "All dimensions must be positive."}
    total_rise_in = floor_height_ft * 12
    risers = math.ceil(total_rise_in / riser_in)
    actual_riser = total_rise_in / risers
    goings = max(risers - 1, 0)
    return {
        "number_of_risers": risers,
        "actual_riser_height_in": round(actual_riser, 2),
        "tread_depth_in": tread_in,
        "approx_straight_flight_run_ft": round(goings * tread_in / 12, 2),
        "note": "Check headroom, landing, width, handrails and applicable stair codes."
    }


# 8. KITCHEN PLANNER
@mcp.tool()
def kitchen_planner(
    length_ft: float,
    width_ft: float,
    layout_type: str = "L-shaped"
) -> dict:
    """Calculate kitchen area and provide a basic layout checklist."""
    if min(length_ft, width_ft) <= 0:
        return {"error": "Dimensions must be positive."}
    return {
        "kitchen_area_sqft": round(length_ft * width_ft, 2),
        "layout_type": layout_type,
        "zones": ["Refrigerator", "Sink", "Preparation counter", "Cooktop"],
        "note": "Maintain safe clearances, ventilation and service access."
    }


# 9. BATHROOM PLANNER
@mcp.tool()
def bathroom_planner(
    length_ft: float,
    width_ft: float,
    include_shower: bool = True
) -> dict:
    """Calculate bathroom area and basic fixture checklist."""
    if min(length_ft, width_ft) <= 0:
        return {"error": "Dimensions must be positive."}
    fixtures = ["WC", "Wash basin"]
    if include_shower:
        fixtures.append("Shower")
    return {
        "area_sqft": round(length_ft * width_ft, 2),
        "fixtures": fixtures,
        "note": "Verify door swing, waterproofing, ventilation and accessibility."
    }


# 10. ELECTRICAL LOAD PLANNER
@mcp.tool()
def electrical_load_planner(
    lighting_w: float,
    fan_w: float,
    socket_load_w: float,
    ac_load_w: float = 0,
    other_load_w: float = 0
) -> dict:
    """Estimate connected electrical load in watts and kW."""
    loads = [lighting_w, fan_w, socket_load_w, ac_load_w, other_load_w]
    if min(loads) < 0:
        return {"error": "Loads cannot be negative."}
    total = sum(loads)
    return {
        "connected_load_w": round(total, 2),
        "connected_load_kw": round(total / 1000, 3),
        "note": "Not a demand or sanctioned-load calculation. Engineer must select circuits and protection."
    }


# 11. LIGHTING PLANNER
@mcp.tool()
def lighting_planner(
    room_area_m2: float,
    target_lux: float,
    lamp_lumens: float,
    utilization_factor: float = 0.6,
    maintenance_factor: float = 0.8
) -> dict:
    """Estimate number of luminaires using the lumen method."""
    if min(room_area_m2, target_lux, lamp_lumens,
           utilization_factor, maintenance_factor) <= 0:
        return {"error": "All inputs must be positive."}
    if utilization_factor > 1 or maintenance_factor > 1:
        return {"error": "Utilization and maintenance factors must not exceed 1."}
    count = math.ceil(
        room_area_m2 * target_lux /
        (lamp_lumens * utilization_factor * maintenance_factor)
    )
    return {
        "estimated_luminaires": count,
        "target_lux": target_lux,
        "note": "Verify uniformity, glare, colour rendering and actual product photometry."
    }


# 12. WATER SUPPLY PLANNER
@mcp.tool()
def water_supply_planner(
    occupants: int,
    litres_per_person_per_day: float = 135
) -> dict:
    """Estimate daily domestic water demand."""
    if occupants <= 0 or litres_per_person_per_day <= 0:
        return {"error": "Occupants and consumption must be positive."}
    daily = occupants * litres_per_person_per_day
    return {
        "daily_water_demand_litres": round(daily, 2),
        "daily_water_demand_kl": round(daily / 1000, 3),
        "note": "Confirm applicable local water-supply standards and actual usage."
    }


# 13. PIPE FLOW PLANNER
@mcp.tool()
def pipe_flow_planner(
    flow_litres_per_second: float,
    velocity_m_per_second: float
) -> dict:
    """Estimate theoretical internal pipe diameter from flow and velocity."""
    if min(flow_litres_per_second, velocity_m_per_second) <= 0:
        return {"error": "Flow and velocity must be positive."}
    flow_m3s = flow_litres_per_second / 1000
    area = flow_m3s / velocity_m_per_second
    diameter_m = math.sqrt(4 * area / math.pi)
    return {
        "theoretical_internal_diameter_mm": round(diameter_m * 1000, 2),
        "flow_lps": flow_litres_per_second,
        "velocity_mps": velocity_m_per_second,
        "note": "Check pressure loss, fittings, material, residual pressure and code limits."
    }


# 14. SANITARY DRAINAGE PLANNER
@mcp.tool()
def sanitary_drainage_planner(
    pipe_length_m: float,
    slope_percent: float
) -> dict:
    """Calculate fall over a sanitary drainage pipe length."""
    if pipe_length_m <= 0 or slope_percent <= 0:
        return {"error": "Length and slope must be positive."}
    fall_mm = pipe_length_m * slope_percent / 100 * 1000
    return {
        "pipe_length_m": pipe_length_m,
        "slope_percent": slope_percent,
        "required_fall_mm": round(fall_mm, 2),
        "note": "Select slope and pipe diameter according to applicable plumbing standards."
    }


# 15. SEPTIC TANK ESTIMATOR
@mcp.tool()
def septic_tank_estimator(
    occupants: int,
    litres_per_person_per_day: float = 90,
    retention_days: float = 1
) -> dict:
    """Estimate preliminary liquid capacity for a septic tank."""
    if min(occupants, litres_per_person_per_day, retention_days) <= 0:
        return {"error": "Inputs must be positive."}
    capacity = occupants * litres_per_person_per_day * retention_days
    return {
        "preliminary_liquid_capacity_litres": round(capacity, 2),
        "preliminary_liquid_capacity_m3": round(capacity / 1000, 3),
        "note": "Does not include sludge storage, freeboard or local regulatory requirements."
    }


# 16. RAINWATER HARVESTING PLANNER
@mcp.tool()
def rainwater_harvesting_planner(
    roof_area_m2: float,
    rainfall_mm: float,
    runoff_coefficient: float = 0.8
) -> dict:
    """Estimate roof rainwater collection potential."""
    if min(roof_area_m2, rainfall_mm) < 0:
        return {"error": "Area and rainfall cannot be negative."}
    if not 0 <= runoff_coefficient <= 1:
        return {"error": "Runoff coefficient must be between 0 and 1."}
    litres = roof_area_m2 * rainfall_mm * runoff_coefficient
    return {
        "estimated_collection_litres": round(litres, 2),
        "estimated_collection_m3": round(litres / 1000, 3)
    }


# 17. HVAC COOLING LOAD SCREEN
@mcp.tool()
def hvac_cooling_load_screen(
    room_area_sqft: float,
    watts_per_sqft: float = 50
) -> dict:
    """Very preliminary area-based cooling load screen."""
    if min(room_area_sqft, watts_per_sqft) <= 0:
        return {"error": "Inputs must be positive."}
    watts = room_area_sqft * watts_per_sqft
    return {
        "screening_load_w": round(watts, 2),
        "screening_load_kw": round(watts / 1000, 2),
        "note": "Not an HVAC design. Use a full heat-gain calculation for equipment selection."
    }


# 18. SOLAR ROOFTOP PLANNER
@mcp.tool()
def solar_rooftop_planner(
    usable_roof_area_m2: float,
    panel_area_m2: float = 2,
    panel_capacity_kw: float = 0.55
) -> dict:
    """Estimate rooftop solar panel count and DC capacity."""
    if min(usable_roof_area_m2, panel_area_m2, panel_capacity_kw) <= 0:
        return {"error": "Inputs must be positive."}
    count = math.floor(usable_roof_area_m2 / panel_area_m2)
    return {
        "estimated_panel_count": count,
        "estimated_capacity_kw": round(count * panel_capacity_kw, 2),
        "note": "Allow for setbacks, shading, tilt, access paths and structural capacity."
    }


# 19. FIRE SAFETY PLANNING CHECKLIST
@mcp.tool()
def fire_safety_planning_checklist(
    building_use: str,
    floor_count: int,
    building_height_m: float
) -> dict:
    """Create a preliminary fire-safety review checklist."""
    if floor_count <= 0 or building_height_m <= 0:
        return {"error": "Floor count and height must be positive."}
    return {
        "building_use": building_use,
        "floor_count": floor_count,
        "height_m": building_height_m,
        "review_items": [
            "Means of escape and exit widths",
            "Travel distances",
            "Fire detection and alarm",
            "Fire extinguishers and hose systems",
            "Emergency lighting and signage",
            "Fire service access",
            "Applicable fire authority approvals"
        ],
        "note": "Checklist only. Fire strategy must be designed to applicable regulations."
    }


# 20. FURNITURE LAYOUT PLANNER
@mcp.tool()
def furniture_layout_planner(
    room_length_ft: float,
    room_width_ft: float,
    furniture_items_json: str
) -> dict:
    """Check manually entered furniture rectangles against room boundaries."""
    if min(room_length_ft, room_width_ft) <= 0:
        return {"error": "Room dimensions must be positive."}
    try:
        items = json.loads(furniture_items_json)
        if not isinstance(items, list):
            return {"error": "Furniture input must be a JSON list."}
    except Exception:
        return {"error": "Invalid furniture JSON."}

    results = []
    for item in items:
        try:
            x = float(item["x"])
            y = float(item["y"])
            w = float(item["width"])
            h = float(item["height"])
            inside = (
                x >= 0 and y >= 0 and w > 0 and h > 0
                and x + w <= room_length_ft
                and y + h <= room_width_ft
            )
            results.append({
                "name": str(item.get("name", "Furniture")),
                "inside_room": inside
            })
        except (KeyError, TypeError, ValueError):
            results.append({"error": "Each item needs x, y, width and height."})

    return {
        "room_size_ft": [room_length_ft, room_width_ft],
        "furniture_checks": results
    }


# ==============================================
# END OF BUILDING PLANNING MODULE
# ==============================================
if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000"))
    )

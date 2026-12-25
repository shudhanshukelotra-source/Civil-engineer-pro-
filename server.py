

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
if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000"))
    )

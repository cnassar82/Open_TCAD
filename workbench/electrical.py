"""Generate Genius electrical measurements and collect their result artifacts."""

from math import copysign, isfinite, log10
import json
from pathlib import Path
import re

from curves import read_table

MEASUREMENTS = ("ID–VDS family", "ID–VGS transfer", "BVDSS", "C–V (quasi-static)")
CV = MEASUREMENTS[3]
MARKER = "# workbench-measurement "
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]*")
PREFIX = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,63}")


def number_list(text, label, limit):
    """Bias levels typed as numbers separated by commas or spaces ([] when empty)."""
    text = (text or "").strip()
    if not text:
        return []
    try:
        levels = list(dict.fromkeys(float(token) for token in re.split(r"[ ,\t]+", text)))
    except ValueError:
        raise ValueError(f"Enter the {label} as numbers separated by commas or spaces.") from None
    if not 1 <= len(levels) <= limit or not all(map(isfinite, levels)):
        raise ValueError(f"Enter between 1 and {limit} finite {label}.")
    return levels


def measurement_cards(kind, values):
    def number(name):
        try:
            result = float(values[name])
        except ValueError:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} requires a number.") from None
        if not isfinite(result):
            raise ValueError("Measurement voltages, steps, and currents must be finite.")
        return result

    def magnitude(name):
        value = number(name)
        if value <= 0:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} must be positive.")
        return value

    def fmt(value):
        return format(value, ".12g")

    def sweep(contact, start, stop, step, output):
        if start == stop:
            return
        increment = copysign(min(step, abs(stop - start)), stop - start)
        cards.append(f"SOLVE Type=DCSWEEP VScan={contact} VStart={fmt(start)} "
                     f"VStep={fmt(increment)} VStop={fmt(stop)} out.prefix={output}")

    if kind == CV:
        return cv_cards(values, number, magnitude, fmt)
    drain, gate, source = (values[name] for name in ("drain", "gate", "source"))
    if any(not IDENTIFIER.fullmatch(name) for name in (drain, gate, source)):
        raise ValueError("Enter the existing Genius drain, gate, and source electrode labels.")
    if len(set(name.casefold() for name in (drain, gate, source))) != 3:
        raise ValueError("The drain, gate, and source labels must be distinct.")
    prefix = values["prefix"]
    if not PREFIX.fullmatch(prefix):
        raise ValueError("Use a filename prefix starting with a letter or underscore.")
    sweep_contact = gate if kind == MEASUREMENTS[1] else drain
    meta = {"kind": kind, "prefix": prefix, "drain": drain, "gate": gate, "source": source,
            "x": f"Vapp({sweep_contact}) [V]", "y": f"I({drain}) [A]", "curves": []}
    cards = []
    stop = number("stop")
    step = magnitude("sweep_step")
    if kind == "BVDSS" and values["impact"] != "Existing model":
        region = values["region"]
        if not IDENTIFIER.fullmatch(region):
            raise ValueError("Enter the Genius semiconductor region label for the impact model.")
        cards.append(f"PMI Region={region} Type=Impact Model=Valdinoci")
        cards.append(f"MODEL Region={region} II={values['impact']} II.Force=GradQf")
    cards.append("SOLVE Type=Equilibrium")
    if kind == MEASUREMENTS[0]:
        if stop == 0:
            raise ValueError("VDS stop must differ from zero.")
        try:
            levels = list(dict.fromkeys(float(token) for token in re.split(r"[ ,\t]+", values["levels"].strip())))
        except ValueError:
            raise ValueError("Enter gate biases separated by commas or spaces.") from None
        if not 1 <= len(levels) <= 32 or not all(map(isfinite, levels)):
            raise ValueError("Enter between 1 and 32 finite gate biases.")
        ramp = magnitude("ramp_step")
        previous = 0.0
        for index, bias in enumerate(levels, start=1):
            name = f"{prefix}_vg{index:02}"
            sweep(gate, previous, bias, ramp, name + "_gate")
            sweep(drain, 0, stop, step, name)
            if index < len(levels):
                sweep(drain, stop, 0, step, name + "_return")
            meta["curves"].append({"name": f"VGS = {fmt(bias)} V", "file": name + ".dat"})
            previous = bias
    elif kind == MEASUREMENTS[1]:
        start, bias = number("start"), number("drain_bias")
        if start == stop:
            raise ValueError("The VGS start and stop must differ.")
        ramp = magnitude("ramp_step")
        meta["direction"] = 1 if stop > start else -1
        if values.get("criterion"):
            meta["criterion_A"] = magnitude("criterion")
            if bias == 0:
                raise ValueError("Use a nonzero fixed VDS to extract VT.")
        body = (values.get("body") or "").strip()
        body_levels = number_list(values.get("body_biases"), "body biases", 8)
        high = number("drain_bias_high") if (values.get("drain_bias_high") or "").strip() else None
        if body_levels and not body:
            raise ValueError("Enter the body electrode to sweep body biases.")
        if body:
            if not IDENTIFIER.fullmatch(body) or body.casefold() in {n.casefold() for n in (drain, gate, source)}:
                raise ValueError("Enter a body electrode label distinct from drain, gate, and source.")
            meta["body"] = body
        if (values.get("phi_b") or "").strip():
            meta["phi_b_V"] = magnitude("phi_b")
        if high is not None and (high == bias or high * bias <= 0):
            raise ValueError("The high VDS for DIBL must have the sign of the fixed VDS and differ from it.")
        sweep(drain, 0, bias, ramp, prefix + "_prebias")
        sweep(gate, 0, start, ramp, prefix + "_gate")
        previous_body = 0.0
        levels = body_levels or [None]
        for index, level in enumerate(levels, start=1):
            name = prefix if level is None else f"{prefix}_vbs{index:02}"
            if level is not None:
                sweep(body, previous_body, level, ramp, name + "_body")
                previous_body = level
            sweep(gate, start, stop, step, name)
            label = f"VDS = {fmt(bias)} V" + ("" if level is None else f", VBS = {fmt(level)} V")
            meta["curves"].append({"name": label, "file": name + ".dat", "role": "linear",
                                   **({} if level is None else {"vbs": level})})
            if index < len(levels) or high is not None:
                sweep(gate, stop, start, step, name + "_return")
        if high is not None:
            if body_levels:   # DIBL is measured at zero body bias
                sweep(body, previous_body, 0, ramp, prefix + "_body_zero")
            sweep(drain, bias, high, ramp, prefix + "_high_ramp")
            sweep(gate, start, stop, step, prefix + "_high")
            meta["curves"].append({"name": f"VDS = {fmt(high)} V", "file": prefix + "_high.dat", "role": "high"})
    else:
        if stop == 0:
            raise ValueError("BVDSS requires a nonzero drain sweep.")
        criterion = magnitude("criterion")
        meta["criterion_A"] = criterion
        meta["target_V"] = stop
        meta["x"] = f"P({drain}) [V]"
        meta["curves"].append({"name": "VGS = 0 V", "file": prefix + ".dat"})
        istop = max(criterion * 20.0, 1e-4)
        istepmax = istop / 10.0
        increment = copysign(min(step, abs(stop)), stop)
        cards.append(
            f"SOLVE Type=TRACE VScan={drain} VStart=0 VStep={fmt(increment)} "
            f"VStepMax={fmt(step)} VStop={fmt(stop)} IStop={fmt(istop)} "
            f"IStepMax={fmt(istepmax)} out.prefix={prefix}"
        )
        cards.append(f"EXPORT VTKFile={prefix}_final.vtu")
    return "\n".join([MARKER + json.dumps(meta, separators=(",", ":")), *cards])


def cv_cards(values, number, magnitude, fmt):
    """Quasi-static gate C-V: two DC gate sweeps from 0 V with every bias point written as VTK.

    Genius's AC solver fails in this build, so C = dQ/dVg comes from the gate charge, which
    collect_measurements takes from Gauss's law in the gate oxide (genius_vtu.gate_charge).  The
    inversion layer follows the gate, so this is the low-frequency curve.
    """
    gate, body = values["gate"], values["body"]
    if any(not IDENTIFIER.fullmatch(name) for name in (gate, body)) or gate.casefold() == body.casefold():
        raise ValueError("Enter distinct gate and body electrode labels.")
    prefix = values["prefix"]
    if not PREFIX.fullmatch(prefix):
        raise ValueError("Use a filename prefix starting with a letter or underscore.")
    low, high, step = number("start"), number("stop"), magnitude("sweep_step")
    if not low < 0 < high:
        raise ValueError("The C-V sweep runs from a negative VG start to a positive VG stop through 0 V.")
    if max(abs(low), high) / step > 400:
        raise ValueError("Use at most 400 C-V points per leg (a larger step).")
    meta = {"kind": CV, "prefix": prefix, "gate": gate, "body": body, "x": "Vgate [V]", "y": "C [fF/um2]",
            "legs": [prefix + "_acc_pos", prefix + "_neg"],
            "curves": [{"name": "C-V (quasi-static)", "file": prefix + "_cv.csv"}]}
    if (values.get("x_center") or "").strip():
        meta["x_center_um"] = number("x_center")
    meta["half_width_um"] = magnitude("half_width") if (values.get("half_width") or "").strip() else 0.2
    cards = ["SOLVE Type=Equilibrium", "HOOK Load=vtk",
             f"SOLVE Type=DCSWEEP VScan={gate} VStart=0 VStep={fmt(step)} VStop={fmt(high)} "
             f"out.prefix={prefix}_acc_pos",
             # back to 0 V in coarse steps (its VTK files are not used), then the negative leg
             f"SOLVE Type=DCSWEEP VScan={gate} VStart={fmt(high)} VStep={fmt(-max(step, high / 8))} VStop=0 "
             f"out.prefix={prefix}_return",
             f"SOLVE Type=DCSWEEP VScan={gate} VStart=0 VStep={fmt(-step)} VStop={fmt(low)} "
             f"out.prefix={prefix}_neg"]
    return "\n".join([MARKER + json.dumps(meta, separators=(",", ":")), *cards])


def cv_result(directory, measurement):
    """Gate charge per bias from the VTK series of both legs, C = dQ/dVg, written as <prefix>_cv.csv."""
    import genius_vtu
    charges = {}
    for leg in measurement["legs"]:
        collection = directory / f"{leg}.pvd"
        if not collection.is_file():
            continue
        for voltage, name in re.findall(r'timestep="([^"]+)"[^>]*file="([^"]+)"', collection.read_text()):
            charges[round(float(voltage), 6)] = genius_vtu.gate_charge(
                directory / name, measurement.get("x_center_um"), measurement["half_width_um"])
    if len(charges) < 3:
        return {"status": "no_curve", "points": len(charges)}
    vg = sorted(charges)
    q = [charges[v] for v in vg]
    c = []
    for k in range(len(vg)):   # central differences, one-sided at the ends; F/cm2 -> fF/um2
        a, b = max(k - 1, 0), min(k + 1, len(vg) - 1)
        c.append((q[b] - q[a]) / (vg[b] - vg[a]) * 1e7)
    table = directory / measurement["curves"][0]["file"]
    table.write_text("Vgate [V],Q [C/cm2],C [fF/um2]\n"
                     + "".join(f"{v:.6g},{charge:.6e},{cap:.6g}\n" for v, charge, cap in zip(vg, q, c)),
                     encoding="utf-8")
    return {"status": "curve_ready", "points": len(vg), "Vg_min_V": vg[0], "Vg_max_V": vg[-1],
            "C_max_fF_um2": max(c), "C_min_fF_um2": min(c),
            "C_at_min_V": vg[c.index(min(c))]}


def current_crossing(volts, currents, criterion, *, low_drive_first=False):
    """Interpolate the first rising crossing of an absolute-current criterion."""
    if criterion <= 0 or not isfinite(criterion):
        raise ValueError("Enter a finite, positive current criterion in amperes.")
    points = [(v, abs(current)) if isfinite(v) and isfinite(current) else None
              for v, current in zip(volts, currents)]
    valid = [point for point in points if point is not None]
    result = {"criterion_A": criterion}
    if not valid:
        return dict(result, status="no_converged_points")
    if low_drive_first and abs(valid[0][0]) > abs(valid[-1][0]):
        points.reverse()
        valid.reverse()
    result.update(last_voltage_V=valid[-1][0], max_abs_Id_A=max(i for _, i in valid))
    first_v, first_i = valid[0]
    if first_i > criterion:
        return dict(result, status="criterion_already_exceeded")
    if first_i == criterion:
        return dict(result, status="criterion_reached", voltage_V=first_v)
    for previous, current in zip(points, points[1:]):
        if previous is None or current is None:
            continue
        (v0, i0), (v1, i1) = previous, current
        if i0 < criterion <= i1 and v0 != v1:
            # currents vary exponentially across VT / breakdown: interpolate log10|I|, linear only
            # when the lower point carries no current (2026-12-02, audit G5)
            if i0 > 0:
                voltage = v0 + (v1 - v0) * (log10(criterion) - log10(i0)) / (log10(i1) - log10(i0))
            else:
                voltage = v0 + (v1 - v0) * (criterion - i0) / (i1 - i0)
            return dict(result, status="criterion_reached", voltage_V=voltage)
    status = "crossing_unresolved" if result["max_abs_Id_A"] >= criterion else "criterion_not_reached"
    return dict(result, status=status)


def column_indices(columns, name):
    names = [column.casefold() for column in columns]
    key = name.casefold()
    if key in names:
        return [names.index(key)]
    # Imported Genius contacts can be reported as Electrode[boundary].
    terminal, separator, unit = key.rpartition(")")
    matches = [i for i, column in enumerate(names)
               if separator and column.startswith(terminal + "[") and column.endswith("])" + unit)]
    if matches:
        return matches
    raise ValueError(f"Missing column {name}.")


def column_index(columns, name):
    matches = column_indices(columns, name)
    if len(matches) == 1 or name.casefold().startswith(("vapp(", "p(")):
        return matches[0]
    raise ValueError(f"Multiple boundary columns match {name}. Choose the intended curve columns.")


def table_column(columns, data, name):
    matches = column_indices(columns, name)
    if len(matches) == 1 or name.casefold().startswith(("vapp(", "p(")):
        return data[matches[0]]
    if name.casefold().startswith(("i(", "ie(", "ih(")):
        return [sum(values) for values in zip(*(data[i] for i in matches))]
    raise ValueError(f"Multiple boundary columns match {name}. Choose the intended curve columns.")


def terminal_voltages(columns, data, measurement):
    return tuple(table_column(columns, data, f"Vapp({measurement[name]}) [V]")
                 for name in ("drain", "gate", "source"))


def breakdown(columns, data, measurement):
    drain, gate, source = terminal_voltages(columns, data, measurement)
    if any(not (isfinite(vg) and isfinite(vs)) or abs(vg - vs) > 1e-8 or abs(vs) > 1e-8
           for vg, vs in zip(gate, source)):
        return {"status": "gate_or_source_not_at_zero", "criterion_A": measurement["criterion_A"]}
    result = current_crossing((vd - vs for vd, vs in zip(drain, source)),
                              table_column(columns, data, measurement["y"]), measurement["criterion_A"],
                              low_drive_first=True)
    if "voltage_V" in result:
        result["BVDSS_V"] = result.pop("voltage_V")
    if "last_voltage_V" in result:
        result["last_Vds_V"] = result.pop("last_voltage_V")
    if "target_V" in measurement:
        result["target_V"] = measurement["target_V"]
    return result


def threshold(columns, data, measurement):
    drain, gate, source = terminal_voltages(columns, data, measurement)
    bias = [vd - vs for vd, vs in zip(drain, source)]
    if not bias or abs(bias[0]) <= 1e-8 or any(not isfinite(v) or abs(v - bias[0]) > 1e-8 for v in bias):
        return {"status": "vds_not_fixed_and_nonzero", "criterion_A": measurement["criterion_A"]}
    result = current_crossing((vg - vs for vg, vs in zip(gate, source)),
                              table_column(columns, data, measurement["y"]), measurement["criterion_A"],
                              low_drive_first=True)
    result["Vds_V"] = bias[0]
    if "voltage_V" in result:
        result["VT_V"] = result.pop("voltage_V")
    return result


def _transfer_points(columns, data, measurement):
    """(u, |Id|) sorted by u = direction * (VG - VS), so an NMOS and a PMOS sweep read alike."""
    drain, gate, source = terminal_voltages(columns, data, measurement)
    current = table_column(columns, data, measurement["y"])
    direction = measurement.get("direction", 1)
    points = sorted((direction * (vg - vs), abs(i)) for vg, vs, i in zip(gate, source, current)
                    if isfinite(vg) and isfinite(vs) and isfinite(i))
    unique = []
    for u, i in points:
        if unique and abs(u - unique[-1][0]) < 1e-9:
            continue
        unique.append((u, i))
    return [u for u, _ in unique], [i for _, i in unique]


def linear_threshold(u, i, vds):
    """Linear-extrapolation VT at maximum transconductance minus |VDS|/2 (the UCB Table 8 method).

    Returns (VT magnitude along the sweep, gm_max in S per Genius width); None when the curve is too short.
    """
    n = len(u)
    if n < 4:
        return None
    gm = []
    for k in range(n):
        a, b = max(k - 1, 0), min(k + 1, n - 1)
        gm.append((i[b] - i[a]) / (u[b] - u[a]) if u[b] != u[a] else 0.0)
    j = max(range(n), key=gm.__getitem__)
    if gm[j] <= 0:
        return None
    return u[j] - i[j] / gm[j] - abs(vds) / 2, gm[j]


def subthreshold_swing(u, i, low=1e-13, high=1e-7):
    """Minimum subthreshold swing (mV/decade) over three-step windows with currents inside [low, high] A."""
    best = None
    for k in range(len(u) - 3):
        if low <= i[k] and i[k + 3] <= high and u[k + 3] > u[k] and i[k] > 0:
            slope = (log10(i[k + 3]) - log10(i[k])) / (u[k + 3] - u[k])
            if slope > 0:
                best = min(best if best is not None else float("inf"), 1000 / slope)
    return best


def _interpolate(x, xs, ys):
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1 and x1 != x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return None


def transfer_metrics(columns, data, measurement):
    """VT (constant current and linear extrapolation), gm, beta, SS, Ion and Ioff of one transfer curve.

    Voltages keep the device's sign (a PMOS VT is negative); currents are magnitudes per Genius width.
    """
    drain, _, source = terminal_voltages(columns, data, measurement)
    bias = [vd - vs for vd, vs in zip(drain, source)]
    if not bias or abs(bias[0]) <= 1e-8 or any(not isfinite(v) or abs(v - bias[0]) > 1e-8 for v in bias):
        return {"status": "vds_not_fixed_and_nonzero"}
    result = {"Vds_V": bias[0]}   # "status" only from the VT criterion, as before these metrics
    if measurement.get("body"):
        body = table_column(columns, data, f"Vapp({measurement['body']}) [V]")
        result["Vbs_V"] = body[0] - source[0]
    if "criterion_A" in measurement:
        crossing = threshold(columns, data, measurement)
        result.update({key: value for key, value in crossing.items() if key != "Vds_V"})
        result["status"] = crossing["status"]
    direction = measurement.get("direction", 1)
    u, i = _transfer_points(columns, data, measurement)
    linear = linear_threshold(u, i, bias[0])
    if linear:
        result["VT_lin_V"] = direction * linear[0]
        result["gm_max_S"] = linear[1]
        result["beta_A_V2"] = linear[1] / abs(bias[0])
    swing = subthreshold_swing(u, i)
    if swing is not None:
        result["SS_mV_dec"] = swing
    if u:
        result["Ion_A"] = i[-1]
        result["Ion_Vgs_V"] = direction * u[-1]
        off = _interpolate(0.0, u, i) if u[0] <= 0 <= u[-1] else None
        result["Ioff_A"] = off if off is not None else i[0]
        result["Ioff_Vgs_V"] = 0.0 if off is not None else direction * u[0]
    return result


def transfer_result(directory, curves, measurement):
    """Metrics of every transfer curve, the first linear curve's at the top level (as before), body
    effect across VBS levels, and DIBL from the high-VDS curve."""
    per_curve = []
    for curve in curves:
        try:
            metrics = transfer_metrics(*read_table(directory / curve["file"]), measurement)
        except (OSError, ValueError) as error:
            metrics = {"status": "unavailable", "detail": str(error)}
        per_curve.append({"curve": curve["name"], "role": curve.get("role", "linear"), **metrics})
    linear = [m for m in per_curve if m["role"] == "linear"]
    high = next((m for m in per_curve if m["role"] == "high"), None)
    if not linear:
        return {"status": "no_curve"}
    result = {key: value for key, value in linear[0].items() if key not in {"curve", "role"}}
    if len(per_curve) > 1:
        result["per_curve"] = per_curve
    phi = measurement.get("phi_b_V")
    with_body = [m for m in linear if "Vbs_V" in m and "VT_lin_V" in m]
    if phi and len(with_body) > 1:
        base = with_body[0]
        root = lambda m: (phi + abs(m["Vbs_V"])) ** 0.5   # noqa: E731
        result["gamma_V05"] = [abs(m["VT_lin_V"] - base["VT_lin_V"]) / (root(m) - root(base))
                               for m in with_body[1:] if root(m) != root(base)]
        for m in with_body[1:]:   # also by |VBS|, as Table-8 style reports quote them (γ at 1 V, 3 V)
            if root(m) != root(base):
                result[f"gamma_vbs{abs(m['Vbs_V']):g}_V05"] = abs(m["VT_lin_V"] - base["VT_lin_V"]) / (root(m) - root(base))
    if high and high.get("status") == "criterion_reached" and "VT_V" in high and "VT_V" in result:
        result["VT_high_V"] = high["VT_V"]
        result["DIBL_mV_V"] = 1000 * abs(result["VT_V"] - high["VT_V"]) / abs(high["Vds_V"] - result["Vds_V"])
    if high and "Ion_A" in high:   # on and off currents belong to the high-VDS (supply) curve
        result.update(Ion_A=high["Ion_A"], Ion_Vgs_V=high["Ion_Vgs_V"], Ion_Vds_V=high["Vds_V"],
                      Ioff_A=high["Ioff_A"], Ioff_Vgs_V=high["Ioff_Vgs_V"])
    return result


def collect_measurements(directory, deck, simulation_status):
    warnings = []
    with deck.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if not line.startswith(MARKER):
                continue
            try:
                measurement = json.loads(line[len(MARKER):])
                prefix = measurement["prefix"]
                if not PREFIX.fullmatch(prefix) or measurement["kind"] not in MEASUREMENTS:
                    raise ValueError("Invalid measurement specification.")
                if measurement["kind"] == CV:   # its table is computed from the VTK series first
                    try:
                        measurement["result"] = cv_result(directory, measurement)
                    except (OSError, ValueError, KeyError, ImportError) as error:
                        measurement["result"] = {"status": "unavailable", "detail": str(error)}
                curves = [curve for curve in measurement["curves"]
                          if Path(curve["file"]).name == curve["file"] and
                          (directory / curve["file"]).is_file()]
                measurement.update(simulator_status=simulation_status, expected_curves=len(measurement["curves"]),
                                   curves=curves)
                if measurement["kind"] == MEASUREMENTS[1]:
                    measurement["result"] = (transfer_result(directory, curves, measurement) if curves
                                             else {"status": "no_curve"})
                elif "criterion_A" in measurement and measurement["kind"] == "BVDSS":
                    if curves:
                        try:
                            measurement["result"] = breakdown(*read_table(directory / curves[0]["file"]),
                                                              measurement)
                        except (OSError, ValueError) as error:
                            measurement["result"] = {"status": "unavailable", "detail": str(error)}
                    else:
                        measurement["result"] = {"status": "no_curve"}
                (directory / f"{prefix}.measurement.json").write_text(
                    json.dumps(measurement, indent=2) + "\n", encoding="utf-8",
                )
            except (OSError, ValueError, KeyError, TypeError) as error:
                warnings.append(str(error))
    return warnings

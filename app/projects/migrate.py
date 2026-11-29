CURRENT_PROJECT_VERSION = 4


def migrate_v1_to_v2(snapshot):
    state = snapshot["state"]
    if "extensions" not in state:
        state["extensions"] = {"gaussian": {
            key: state.pop(key) for key in ("fits", "fit_number", "analysis")
        }}
    for bundle in state["bundles"]:
        for line in bundle["lines"]:
            line.setdefault("extension_key", "gaussian" if line["fit_id"] is not None else None)
    view = state["view"]
    if isinstance(view["section"], int):
        view["section"] = ("experimental", "literature", "gaussian", "lines")[view["section"]]
    if isinstance(view["tool"], int):
        view["tool"] = ("pan", "zoom", "spanselector", "pan", "measure")[view["tool"]]
    view.setdefault("compact_sidebar", False)
    return snapshot


def migrate_v2_to_v3(snapshot):
    for bundle in snapshot["state"]["bundles"]:
        bundle["provenance"] = None
    return snapshot


def migrate_v3_to_v4(snapshot):
    simulations = snapshot["state"].get("simulations", {})
    for name in ("simple_exp_modell", "simple_exp_modell_2"):
        simulations.pop(name, None)
    mie = simulations.get("mie_modell")
    if mie is not None and "number_density_um3" not in {p["name"] for p in mie["parameters"]}:
        simulations.pop("mie_modell")
    return snapshot


MIGRATIONS = {1: migrate_v1_to_v2, 2: migrate_v2_to_v3, 3: migrate_v3_to_v4}


def validate_version(version):
    if type(version) is not int or not 1 <= version <= CURRENT_PROJECT_VERSION:
        raise ValueError(f"Unsupported project version: {version}")


def migrate(snapshot, version):
    validate_version(version)
    while version < CURRENT_PROJECT_VERSION:
        snapshot = MIGRATIONS[version](snapshot)
        version += 1
    return snapshot

"""Gera os dados Sobol de 45 °C e registra a proveniência da geração."""
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version as package_version
import json
import platform
from pathlib import Path

import refcycle as rc
import sensitivity
from sensitivity import sobol_convergence_all
from version import __version__


SAMPLE_SIZES = (256, 512, 1024, 2048)
SEED = 42


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write_metadata(output: Path, metadata_path: Path) -> None:
    root = Path(__file__).resolve().parent
    source_files = (
        "version.py", "refcycle.py", "sensitivity.py",
        "gerar_sobol_convergencia.py", "requirements.txt",
    )
    unit_by_parameter = {
        "eta_is": "adimensional", "eta_motor": "adimensional",
        "superheat_k": "K", "subcooling_k": "K",
        "dp_evap_pa": "Pa", "dp_cond_pa": "Pa",
        "annual_leakage": "fração da carga/ano",
        "grid_kgco2_per_kwh": "kg CO2/kWh",
    }
    bounds = {**rc.DEFAULT_RANGES, **rc.DEFAULT_ENV_RANGES}
    metadata = {
        "metadata_schema_version": 1,
        "model_version": __version__,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "scenario": {
            "heat_sink_temperature_c": 45.0,
            "fluids": rc.FLUIDS,
            "base_cycle_parameters": rc.Params().__dict__,
            "base_environment_parameters": {
                "capacity_w": 1000.0, "hours_per_year": 1000.0,
                "lifetime_years": 10.0, "annual_leakage": 0.10,
                "charge_kg": 1.0, "grid_kgco2_per_kwh": rc.EnvParams().grid_kgco2_per_kwh,
            },
            "gwp_variants": {"AR4": rc.GWP_AR4, "AR6": rc.GWP_AR6},
        },
        "method": {
            "sampler": "SALib.sample.sobol.sample",
            "analyzer": "SALib.analyze.sobol.analyze",
            "base_sample_sizes_N": list(SAMPLE_SIZES),
            "seed": SEED,
            "scramble": True,
            "num_parameters_D": len(bounds),
            "simulations_per_N_per_fluid": "N * (D + 2); calc_second_order=False",
            "calc_second_order": False,
            "bootstrap_resamples": 100,
            "confidence_level": 0.95,
            "indices": ["S1", "ST"],
            "r744_initial_pressure_grid_points": sensitivity.R744_SOBOL_GRID_POINTS,
            "parameter_bounds": {
                name: {"min": values[0], "max": values[1], "unit": unit_by_parameter[name]}
                for name, values in bounds.items()
            },
        },
        "runtime": {
            "python_version": platform.python_version(),
            "packages": {
                package: package_version(package)
                for package in ("CoolProp", "numpy", "pandas", "scipy", "SALib")
            },
        },
        "source_sha256": {
            name: file_sha256(root / name) for name in source_files
        },
        "results_file": output.name,
        "results_sha256": file_sha256(output),
        "results_rows": sum(1 for _ in output.open(encoding="utf-8")) - 1,
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    results = sobol_convergence_all(
        rc.FLUIDS,
        t_sink_c=45.0,
        sample_sizes=SAMPLE_SIZES,
        seed=SEED,
        gwp_variants={"AR4": rc.GWP_AR4, "AR6": rc.GWP_AR6},
        progress_callback=print,
    )
    output = Path(__file__).with_name("sobol_convergence_45C.csv")
    results.to_csv(output, index=False)
    print(f"Arquivo salvo: {output}")
    metadata_path = Path(__file__).with_name("sobol_metadata_45C.json")
    write_metadata(output, metadata_path)
    print(f"Proveniência salva: {metadata_path}")


if __name__ == "__main__":
    main()

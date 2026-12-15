"""Sensibilidade global (Sobol) do COP e do TEWI com SALib.

Índices: S1 = efeito isolado do parâmetro; ST = efeito total (inclui interações).
As faixas são as de ``refcycle.DEFAULT_RANGES`` / ``DEFAULT_ENV_RANGES``
(ilustrativas: justifique-as antes de publicar).
"""
from __future__ import annotations

from dataclasses import replace
from typing import Callable, Dict, Iterable

import numpy as np
import pandas as pd
from SALib.analyze import sobol
from SALib.sample import sobol as sobol_sample

import refcycle as rc


# A coarse bracket grid is sufficient for the 1-D bounded refinement in the
# R744 optimizer and makes the high-N convergence study practical.
R744_SOBOL_GRID_POINTS = 21


def _simulate_for_sobol(fluid: str, t_sink_c: float, params: rc.Params):
    if fluid == "R744":
        return rc.simulate_r744(t_sink_c, params, n_grid=R744_SOBOL_GRID_POINTS)
    return rc.simulate(fluid, t_sink_c, params)


def sobol_indices(fluid: str, t_sink_c: float, base: rc.Params = rc.Params(),
                  env: rc.EnvParams = rc.EnvParams(),
                  ranges: Dict[str, tuple] = rc.DEFAULT_RANGES,
                  env_ranges: Dict[str, tuple] = rc.DEFAULT_ENV_RANGES,
                  n: int = 256, seed: int = 42,
                  gwp_variants: Dict[str, Dict[str, float]] | None = None) -> pd.DataFrame:
    """Índices de Sobol (1ª ordem e total) de COP e TEWI para um fluido.

    Número de simulações = n * (D + 2), com D = nº de parâmetros e sem S2.
    """
    names = list(ranges) + list(env_ranges)
    problem = {"num_vars": len(names), "names": names,
               "bounds": [list(ranges[k]) if k in ranges else list(env_ranges[k])
                          for k in names]}
    X = sobol_sample.sample(problem, n, calc_second_order=False, seed=seed)
    variants = gwp_variants or {"AR4": rc.GWP_AR4}
    cop = np.empty(len(X))
    tewi_by_basis = {basis: np.empty(len(X)) for basis in variants}
    for i, x in enumerate(X):
        vals = dict(zip(names, map(float, x)))
        q = replace(base, **{k: vals[k] for k in ranges})
        e = replace(env, **{k: vals[k] for k in env_ranges})
        r = _simulate_for_sobol(fluid, t_sink_c, q)  # se falhar, o erro aparece
        cop[i] = r.cop
        for basis, gwp_values in variants.items():
            tewi_by_basis[basis][i] = rc.tewi(r, q, replace(e, gwp=gwp_values))["tewi"]
    rows = []
    outputs = [("cop", basis, cop) for basis in variants]
    outputs.extend(("tewi", basis, y) for basis, y in tewi_by_basis.items())
    for label, basis, y in outputs:
        res = sobol.analyze(problem, y, calc_second_order=False, seed=seed,
                            print_to_console=False)
        for k, s1, st, s1c, stc in zip(names, res["S1"], res["ST"],
                                       res["S1_conf"], res["ST_conf"]):
            rows.append({"fluid": fluid, "saida": label, "gwp_basis": basis,
                         "parametro": k, "S1": s1, "ST": st,
                         "S1_conf": s1c, "ST_conf": stc})
    return pd.DataFrame(rows)


def sobol_all(fluids: Iterable[str], t_sink_c: float, **kw) -> pd.DataFrame:
    return pd.concat([sobol_indices(f, t_sink_c, **kw) for f in fluids],
                     ignore_index=True)


def sobol_convergence_all(fluids: Iterable[str], t_sink_c: float,
                          sample_sizes: Iterable[int] = (256, 512, 1024, 2048),
                          progress_callback: Callable[[str], None] | None = None,
                          **kw) -> pd.DataFrame:
    """Compara S1/ST entre tamanhos de amostra e calcula a mudança de ST.

    Usa a mesma semente em cada N para que a comparação entre níveis seja
    reprodutível. ``delta_ST`` é a diferença absoluta em relação ao N anterior.
    """
    sizes = tuple(sample_sizes)
    if not sizes or any(n <= 0 or n & (n - 1) for n in sizes):
        raise ValueError("Cada tamanho de amostra deve ser uma potência de 2 positiva.")
    if tuple(sorted(set(sizes))) != sizes:
        raise ValueError("Os tamanhos de amostra devem ser únicos e crescentes.")

    fluid_list = list(fluids)
    frames = []
    for n in sizes:
        for fluid in fluid_list:
            if progress_callback:
                progress_callback(f"N={n}: calculando {fluid}")
            frame = sobol_indices(fluid, t_sink_c, n=n, **kw)
            frame.insert(2, "N", n)
            frames.append(frame)
    result = pd.concat(frames, ignore_index=True)
    result["delta_ST"] = result.groupby(
        ["fluid", "saida", "gwp_basis", "parametro"], sort=False
    )["ST"].diff().abs()
    return result

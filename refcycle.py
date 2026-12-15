"""refcycle: ciclo de compressão de vapor simples com CoolProp.

Diferenças em relação ao notebook original:
  * nenhum estado global: todos os parâmetros vivem em ``Params`` / ``EnvParams``;
  * duas convenções de perda de pressão: ``"pa"`` (queda fixa em Pa, como no TCC)
    e ``"dtsat"`` (queda equivalente a ΔT de saturação, como em Domanski et al.);
  * R744 otimizado por busca em grade + refinamento (scipy), com flag de borda;
  * temperatura da fonte fria + approach, para comparar R744 e subcríticos
    com a mesma referência;
  * análise de sensibilidade (um parâmetro por vez) e robustez do ranking
    (amostragem Monte Carlo) para todos os fluidos.

Convenções de unidade: SI (Pa, K, J/kg, W). Temperaturas de entrada em °C.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd

T0 = 273.15
BTU_PER_WH = 3.412141633  # EER = COP * 3,412

FLUIDS = ["R22", "R134a", "R410A", "R32", "R290", "R1234yf", "R744"]

# GWP100. AR4 preserva a base histórica do projeto; AR6 usa valores do IPCC/ASHRAE.
GWP_AR4: Dict[str, float] = {
    "R22": 1810, "R134a": 1430, "R410A": 2088, "R32": 675,
    "R290": 3.3, "R1234yf": 4, "R744": 1,
}
GWP_AR6: Dict[str, float] = {
    "R22": 1960, "R134a": 1530, "R410A": 2256, "R32": 771,
    # R290 uses the EU F-gas Regulation Annex VI value calculated from AR6 inputs.
    "R290": 0.02, "R1234yf": 0.501, "R744": 1,
}


def _cp():
    """Importa o CoolProp só quando necessário (permite testar o resto sem ele)."""
    import CoolProp.CoolProp as CP
    return CP


def props(output: str, k1: str, v1: float, k2: str, v2: float, fluid: str) -> float:
    try:
        return _cp().PropsSI(output, k1, v1, k2, v2, fluid)
    except Exception as exc:  # CoolProp levanta ValueError genérico
        raise ValueError(
            f"CoolProp falhou para {fluid}: {output}({k1}={v1}, {k2}={v2}): {exc}"
        ) from exc


# --------------------------------------------------------------------------
# Parâmetros
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Params:
    t_evap_c: float = 7.0
    superheat_k: float = 5.0
    subcooling_k: float = 5.0
    eta_is: float = 0.65
    eta_motor: float = 0.85
    # "pa": queda fixa em Pa (TCC). "dtsat": queda equivalente a ΔT de saturação.
    loss_model: str = "pa"
    dp_evap_pa: float = 25e3
    dp_cond_pa: float = 40e3          # também usada no gas cooler do R744
    dtsat_suction_k: float = 1.0
    dtsat_discharge_k: float = 1.0
    r744_p_min_pa: float = 7.5e6
    r744_p_max_pa: float = 18.0e6

    def __post_init__(self):
        if self.loss_model not in ("pa", "dtsat"):
            raise ValueError("loss_model deve ser 'pa' ou 'dtsat'.")
        if not 0 < self.eta_is <= 1 or not 0 < self.eta_motor <= 1:
            raise ValueError("Eficiências devem estar em (0, 1].")


@dataclass(frozen=True)
class EnvParams:
    capacity_w: float = 1000.0
    hours_per_year: float = 1000.0
    lifetime_years: float = 10.0
    annual_leakage: float = 0.10
    charge_kg: float = 1.0
    grid_kgco2_per_kwh: float = 0.0461  # MCTI/SIN 2025, kg CO2/kWh
    gwp: Optional[Dict[str, float]] = None            # None -> GWP_AR4
    charge_by_fluid: Optional[Dict[str, float]] = None  # None -> charge_kg p/ todos

    def gwp_of(self, fluid: str) -> float:
        return (self.gwp or GWP_AR4)[fluid]

    def charge_of(self, fluid: str) -> float:
        if self.charge_by_fluid and fluid in self.charge_by_fluid:
            return self.charge_by_fluid[fluid]
        return self.charge_kg


@dataclass(frozen=True)
class CycleResult:
    fluid: str
    t_reject_c: float
    cop: float                 # COP do ciclo (sem motor)
    cop_elec: float            # COP * eta_motor
    q_evap: float              # J/kg
    w_comp: float              # J/kg (eixo)
    p_suction: float
    p_high: float
    t1_c: float
    t2_c: float
    t3_c: float
    pressure_ratio: float
    vcc: float                 # capacidade volumétrica, J/m3 (q_evap * rho1)
    h1: float
    h2: float
    h3: float
    optimum_at_boundary: Optional[bool] = None   # só R744

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
# Estados do ciclo
# --------------------------------------------------------------------------
def _suction_state(fluid: str, p: Params):
    """Retorna (p_suction, t1_K, h1, s1) conforme a convenção de perdas."""
    te = p.t_evap_c + T0
    if p.loss_model == "pa":
        p_evap_in = props("P", "T", te, "Q", 1, fluid)
        p_s = p_evap_in - p.dp_evap_pa
        if p_s <= 0:
            raise ValueError("Pressão de sucção não positiva.")
        t1 = props("T", "P", p_s, "Q", 1, fluid) + p.superheat_k
        # SH = 0 cai exatamente na saturação, onde (P,T) é ambíguo: usa-se (P,Q).
        h1 = (props("H", "P", p_s, "Q", 1, fluid) if p.superheat_k <= 0
              else props("H", "P", p_s, "T", t1, fluid))
    else:  # dtsat: h constante na linha de sucção, p_s = psat(Te - dT)
        p_out = props("P", "T", te, "Q", 1, fluid)
        h1 = (props("H", "P", p_out, "Q", 1, fluid) if p.superheat_k <= 0
              else props("H", "P", p_out, "T", te + p.superheat_k, fluid))
        p_s = props("P", "T", te - p.dtsat_suction_k, "Q", 1, fluid)
        t1 = props("T", "P", p_s, "H", h1, fluid)
    s1 = props("S", "P", p_s, "H", h1, fluid)
    return p_s, t1, h1, s1


def simulate_subcritical(fluid: str, t_reject_c: float, p: Params = Params()) -> CycleResult:
    """Ciclo subcrítico. ``t_reject_c`` = temperatura de condensação (saturação)."""
    tc = t_reject_c + T0
    if tc >= _cp().PropsSI("Tcrit", fluid):
        raise ValueError(f"{fluid}: T de rejeição >= T crítica; use o modelo transcrítico.")
    p_s, t1, h1, s1 = _suction_state(fluid, p)
    p_cond_out = props("P", "T", tc, "Q", 0, fluid)
    if p.loss_model == "pa":
        p_high = p_cond_out + p.dp_cond_pa
    else:
        p_high = props("P", "T", tc + p.dtsat_discharge_k, "Q", 0, fluid)
    t3 = tc - p.subcooling_k
    h3 = (props("H", "P", p_cond_out, "Q", 0, fluid) if p.subcooling_k <= 0
          else props("H", "P", p_cond_out, "T", t3, fluid))

    h2s = props("H", "P", p_high, "S", s1, fluid)
    h2 = h1 + (h2s - h1) / p.eta_is
    q_evap, w = h1 - h3, h2 - h1
    if q_evap <= 0 or w <= 0:
        raise ValueError(f"{fluid}: q_evap={q_evap:.1f}, w={w:.1f} J/kg não positivos.")
    cop = q_evap / w
    rho1 = props("D", "P", p_s, "H", h1, fluid)
    return CycleResult(
        fluid=fluid, t_reject_c=t_reject_c, cop=cop, cop_elec=cop * p.eta_motor,
        q_evap=q_evap, w_comp=w, p_suction=p_s, p_high=p_high,
        t1_c=t1 - T0, t2_c=props("T", "P", p_high, "H", h2, fluid) - T0, t3_c=t3 - T0,
        pressure_ratio=p_high / p_s, vcc=q_evap * rho1, h1=h1, h2=h2, h3=h3,
    )


def simulate_r744(t_gc_out_c: float, p: Params = Params(), n_grid: int = 81) -> CycleResult:
    """CO2 transcrítico. ``t_gc_out_c`` = temperatura de saída do gas cooler.

    A pressão alta ótima é buscada numa grade grossa e refinada com
    ``scipy.optimize.minimize_scalar`` (limitado). ``optimum_at_boundary``
    avisa se o máximo ficou colado numa extremidade da faixa.
    """
    from scipy.optimize import minimize_scalar

    fluid = "R744"
    t_gc = t_gc_out_c + T0
    if t_gc <= _cp().PropsSI("Tcrit", fluid):
        raise ValueError("R744: saída do gas cooler abaixo de Tcrit; ciclo seria subcrítico.")
    p_s, t1, h1, s1 = _suction_state(fluid, p)

    def state(p_high: float):
        h2s = props("H", "P", p_high, "S", s1, fluid)
        h2 = h1 + (h2s - h1) / p.eta_is
        h3 = props("H", "P", p_high - p.dp_cond_pa, "T", t_gc, fluid)
        q, w = h1 - h3, h2 - h1
        if q <= 0 or w <= 0:
            raise ValueError("estado inviável")
        return q / w, h2, h3, q, w

    def cop_of(p_high: float) -> float:
        try:
            return state(p_high)[0]
        except ValueError:
            return -np.inf

    grid = np.linspace(p.r744_p_min_pa, p.r744_p_max_pa, n_grid)
    cops = np.array([cop_of(x) for x in grid])
    if not np.isfinite(cops).any():
        raise ValueError("R744: nenhuma pressão viável na faixa.")
    i = int(np.argmax(cops))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, n_grid - 1)]
    best_p, best_cop = grid[i], cops[i]
    if hi > lo:
        res = minimize_scalar(lambda x: -cop_of(x), bounds=(lo, hi),
                              method="bounded", options={"xatol": 1.0})
        if -res.fun > best_cop:
            best_p, best_cop = float(res.x), float(-res.fun)
    cop, h2, h3, q, w = state(best_p)
    tol = 0.05e6
    boundary = bool(best_p <= p.r744_p_min_pa + tol or best_p >= p.r744_p_max_pa - tol)
    rho1 = props("D", "P", p_s, "H", h1, fluid)
    return CycleResult(
        fluid=fluid, t_reject_c=t_gc_out_c, cop=cop, cop_elec=cop * p.eta_motor,
        q_evap=q, w_comp=w, p_suction=p_s, p_high=best_p,
        t1_c=t1 - T0, t2_c=props("T", "P", best_p, "H", h2, fluid) - T0, t3_c=t_gc_out_c,
        pressure_ratio=best_p / p_s, vcc=q * rho1, h1=h1, h2=h2, h3=h3,
        optimum_at_boundary=boundary,
    )


def simulate(fluid: str, t_sink_c: float, p: Params = Params(),
             approach_cond_k: float = 0.0, approach_gc_k: float = 0.0) -> CycleResult:
    """Simula qualquer fluido a partir da temperatura da fonte fria.

    Subcríticos: T_cond = t_sink + approach_cond_k.
    R744:        T_saída_gas_cooler = t_sink + approach_gc_k.
    Com approaches iguais a 0 reproduz a convenção do TCC.
    """
    if fluid == "R744":
        return simulate_r744(t_sink_c + approach_gc_k, p)
    return simulate_subcritical(fluid, t_sink_c + approach_cond_k, p)


# --------------------------------------------------------------------------
# Métricas
# --------------------------------------------------------------------------
def eta_ii(cop: float, t_evap_c: float, t_reject_c: float) -> float:
    """COP / COP_Carnot com temperaturas de evaporação e rejeição (aproximado)."""
    dt = t_reject_c - t_evap_c
    if dt <= 0:
        raise ValueError("t_reject deve ser maior que t_evap.")
    return cop / ((t_evap_c + T0) / dt)


def tewi(result: CycleResult, p: Params = Params(), env: EnvParams = EnvParams()) -> dict:
    """TEWI para capacidade fixa (env.capacity_w). Sem perda no descarte."""
    m_dot = env.capacity_w / result.q_evap
    p_el = m_dot * result.w_comp / p.eta_motor
    e_year = p_el * env.hours_per_year / 1000.0
    indirect = e_year * env.grid_kgco2_per_kwh * env.lifetime_years
    direct = (env.charge_of(result.fluid) * env.annual_leakage
              * env.lifetime_years * env.gwp_of(result.fluid))
    return {"p_el_w": p_el, "e_annual_kwh": e_year, "tewi_direct": direct,
            "tewi_indirect": indirect, "tewi": direct + indirect}


def run_grid(fluids: Iterable[str], t_sinks: Iterable[float], p: Params = Params(),
             env: EnvParams = EnvParams(), **sim_kwargs) -> pd.DataFrame:
    """Tabela fluido x temperatura. Falhas viram linhas com coluna ``erro``."""
    rows = []
    for f in fluids:
        for t in t_sinks:
            try:
                r = simulate(f, t, p, **sim_kwargs)
                row = r.as_dict()
                row.update(tewi(r, p, env))
                row["eer_btu_wh"] = r.cop_elec * BTU_PER_WH
                row["eta_ii"] = eta_ii(r.cop, p.t_evap_c, t)
                row["t_sink_c"] = t
                row["erro"] = ""
            except ValueError as exc:
                row = {"fluid": f, "t_sink_c": t, "erro": str(exc)}
            rows.append(row)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Sensibilidade e robustez do ranking
# --------------------------------------------------------------------------
# Faixas ILUSTRATIVAS (as do notebook original): justifique cada uma com fonte.
DEFAULT_RANGES: Dict[str, tuple] = {
    "eta_is": (0.60, 0.80),
    "eta_motor": (0.75, 0.95),
    "superheat_k": (3.0, 7.0),
    "subcooling_k": (3.0, 7.0),
    "dp_evap_pa": (0.0, 50e3),
    "dp_cond_pa": (0.0, 80e3),
}
DEFAULT_ENV_RANGES: Dict[str, tuple] = {
    "annual_leakage": (0.02, 0.20),
    "grid_kgco2_per_kwh": (0.03, 0.60),
}


def one_at_a_time(fluids: Iterable[str], t_sink_c: float, base: Params = Params(),
                  env: EnvParams = EnvParams(), ranges: Dict[str, tuple] = DEFAULT_RANGES,
                  n: int = 5) -> pd.DataFrame:
    """Varia um parâmetro por vez, para todos os fluidos."""
    rows = []
    for name, (lo, hi) in ranges.items():
        for v in np.linspace(lo, hi, n):
            q = replace(base, **{name: float(v)})
            for f in fluids:
                try:
                    r = simulate(f, t_sink_c, q)
                    rows.append({"parametro": name, "valor": float(v), "fluid": f,
                                 "cop": r.cop, "cop_elec": r.cop_elec,
                                 "tewi": tewi(r, q, env)["tewi"]})
                except ValueError:
                    pass
    return pd.DataFrame(rows)


def ranking_robustness(fluids: Iterable[str], t_sink_c: float, base: Params = Params(),
                       env: EnvParams = EnvParams(),
                       ranges: Dict[str, tuple] = DEFAULT_RANGES,
                       env_ranges: Dict[str, tuple] = DEFAULT_ENV_RANGES,
                       n_samples: int = 200, seed: int = 42) -> pd.DataFrame:
    """Amostra parâmetros uniformemente e conta com que frequência cada fluido
    é o melhor em COP e em TEWI (e o ranking médio)."""
    fluids = list(fluids)
    rng = np.random.default_rng(seed)
    cop_rank, tewi_rank, best_cop, best_tewi = ({f: [] for f in fluids} for _ in range(4))
    for _ in range(n_samples):
        q = replace(base, **{k: float(rng.uniform(*v)) for k, v in ranges.items()})
        e = replace(env, **{k: float(rng.uniform(*v)) for k, v in env_ranges.items()})
        cops, tewis = {}, {}
        for f in fluids:
            try:
                r = simulate(f, t_sink_c, q)
            except ValueError:
                continue
            cops[f], tewis[f] = r.cop, tewi(r, q, e)["tewi"]
        if len(cops) < 2:
            continue
        by_cop = sorted(cops, key=cops.get, reverse=True)
        by_tewi = sorted(tewis, key=tewis.get)
        for i, f in enumerate(by_cop):
            cop_rank[f].append(i + 1)
        for i, f in enumerate(by_tewi):
            tewi_rank[f].append(i + 1)
        best_cop[by_cop[0]].append(1)
        best_tewi[by_tewi[0]].append(1)
    n_done = max(max((len(v) for v in cop_rank.values()), default=0), 1)
    return pd.DataFrame([{
        "fluid": f,
        "frac_melhor_cop": len(best_cop[f]) / n_done,
        "frac_melhor_tewi": len(best_tewi[f]) / n_done,
        "rank_medio_cop": float(np.mean(cop_rank[f])) if cop_rank[f] else np.nan,
        "rank_medio_tewi": float(np.mean(tewi_rank[f])) if tewi_rank[f] else np.nan,
    } for f in fluids])


def ranking_eta_band(fluids: Iterable[str], t_sink_c: float,
                     base: Params = Params(), env: EnvParams = EnvParams(),
                     eta_bounds: tuple[float, float] = (0.60, 0.80),
                     loss_model: str = "pa", n_samples: int = 200,
                     seed: int = 42, **sim_kwargs) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Explora o ranking variando somente eta_is, sob uma convenção de perdas.

    A frequência de vitória e as comparações par-a-par são condicionais a uma
    amostragem uniforme em eta_bounds. Elas não são probabilidades calibradas
    da realidade. As convenções de perda são cenários separados.
    Retorna resumo por fluido e matriz de frequência COP(row) > COP(column).
    """
    fluids = list(fluids)
    lo, hi = map(float, eta_bounds)
    if not fluids:
        raise ValueError("Selecione pelo menos um refrigerante.")
    if not (0 < lo < hi <= 1):
        raise ValueError("A faixa de eta_is deve satisfazer 0 < mínimo < máximo <= 1.")
    if loss_model not in ("pa", "dtsat"):
        raise ValueError("loss_model deve ser 'pa' ou 'dtsat'.")
    if n_samples < 2:
        raise ValueError("Use pelo menos duas amostras de eta_is.")

    rng = np.random.default_rng(seed)
    eta_samples = rng.uniform(lo, hi, n_samples)
    outcomes = {f: [] for f in fluids}
    rank_values = {f: [] for f in fluids}
    best_counts = {f: 0 for f in fluids}
    best_tewi_counts = {f: 0 for f in fluids}
    pair_wins = {(a, b): 0.0 for a in fluids for b in fluids}
    pair_counts = {(a, b): 0 for a in fluids for b in fluids}

    for eta in eta_samples:
        params = replace(base, eta_is=float(eta), loss_model=loss_model)
        current = {}
        for fluid in fluids:
            try:
                result = simulate(fluid, t_sink_c, params, **sim_kwargs)
                emissions = tewi(result, params, env)
                current[fluid] = {
                    "cop": result.cop,
                    "tewi": emissions["tewi"],
                }
                outcomes[fluid].append(current[fluid])
            except ValueError:
                continue
        if len(current) < 2:
            continue
        ordered = sorted(current, key=lambda f: current[f]["cop"], reverse=True)
        ordered_tewi = sorted(current, key=lambda f: current[f]["tewi"])
        best_counts[ordered[0]] += 1
        best_tewi_counts[ordered_tewi[0]] += 1
        for rank, fluid in enumerate(ordered, start=1):
            rank_values[fluid].append(rank)
        for a in current:
            for b in current:
                pair_counts[(a, b)] += 1
                if current[a]["cop"] > current[b]["cop"]:
                    pair_wins[(a, b)] += 1.0
                elif current[a]["cop"] == current[b]["cop"]:
                    pair_wins[(a, b)] += 0.5

    n_valid = max(max((len(v) for v in rank_values.values()), default=0), 1)
    summary = []
    for fluid in fluids:
        values = outcomes[fluid]
        if not values:
            summary.append({"fluid": fluid, "n_valid": 0})
            continue
        cops = np.array([x["cop"] for x in values])
        tewis = np.array([x["tewi"] for x in values])
        summary.append({
            "fluid": fluid,
            "n_valid": len(values),
            "cop_mean": float(np.mean(cops)),
            "cop_min": float(np.min(cops)),
            "cop_max": float(np.max(cops)),
            "cop_p05": float(np.quantile(cops, 0.05)),
            "cop_p95": float(np.quantile(cops, 0.95)),
            "frac_best_cop": best_counts[fluid] / n_valid,
            "frac_best_tewi": best_tewi_counts[fluid] / n_valid,
            "rank_mean_cop": float(np.mean(rank_values[fluid])) if rank_values[fluid] else np.nan,
            "tewi_mean": float(np.mean(tewis)),
            "tewi_p05": float(np.quantile(tewis, 0.05)),
            "tewi_p95": float(np.quantile(tewis, 0.95)),
        })
    pairwise = pd.DataFrame(
        [[
            np.nan if a == b else
            (100.0 * pair_wins[(a, b)] / pair_counts[(a, b)]
             if pair_counts[(a, b)] else np.nan)
            for b in fluids
        ] for a in fluids],
        index=fluids, columns=fluids,
    )
    pairwise.index.name = "COP do fluido supera →"
    pairwise.columns.name = "Fluido comparado"
    return pd.DataFrame(summary), pairwise

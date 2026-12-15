import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytest.importorskip("CoolProp")

import refcycle as rc  # noqa: E402
import validation as val  # noqa: E402

SUBCRITICAL = ["R22", "R134a", "R410A", "R32", "R290", "R1234yf"]


def test_regression_against_tcc_notebook():
    """Valores do notebook original (condições do TCC)."""
    assert rc.simulate("R134a", 45).cop == pytest.approx(3.6926, abs=5e-4)
    assert rc.simulate("R22", 45).cop == pytest.approx(3.7714, abs=5e-4)
    assert rc.simulate("R744", 35).cop == pytest.approx(2.887, abs=5e-3)


@pytest.mark.parametrize("fluid", SUBCRITICAL)
def test_ideal_cycle_matches_independent_calculation(fluid):
    """SH=SC=0, eta=1, sem perdas: compara com cálculo direto nos estados saturados."""
    import CoolProp.CoolProp as CP
    p = rc.Params(superheat_k=0, subcooling_k=0, eta_is=1.0, eta_motor=1.0,
                  dp_evap_pa=0, dp_cond_pa=0)
    te, tc = 7 + 273.15, 40 + 273.15
    h1 = CP.PropsSI("H", "T", te, "Q", 1, fluid)
    s1 = CP.PropsSI("S", "T", te, "Q", 1, fluid)
    h3 = CP.PropsSI("H", "T", tc, "Q", 0, fluid)
    h2 = CP.PropsSI("H", "P", CP.PropsSI("P", "T", tc, "Q", 0, fluid), "S", s1, fluid)
    expected = (h1 - h3) / (h2 - h1)
    assert rc.simulate_subcritical(fluid, 40, p).cop == pytest.approx(expected, rel=1e-4)


@pytest.mark.parametrize("fluid", rc.FLUIDS)
def test_cop_decreases_with_heat_sink_temperature(fluid):
    temps = [35, 40, 45, 50] if fluid != "R744" else [35, 40, 45]
    cops = [rc.simulate(fluid, t).cop for t in temps]
    assert all(a > b for a, b in zip(cops, cops[1:]))


def test_electrical_cop_uses_motor_efficiency():
    r = rc.simulate("R134a", 40, rc.Params(eta_motor=0.9))
    assert r.cop_elec == pytest.approx(0.9 * r.cop)


def test_more_losses_reduce_cop():
    base = rc.simulate("R410A", 45).cop
    worse = rc.simulate("R410A", 45, rc.Params(dp_evap_pa=50e3, dp_cond_pa=80e3)).cop
    assert worse < base


def test_tewi_hand_calculation():
    fake = rc.CycleResult(
        fluid="R134a", t_reject_c=45, cop=5.0, cop_elec=4.25, q_evap=150e3,
        w_comp=30e3, p_suction=3e5, p_high=1e6, t1_c=0, t2_c=0, t3_c=0,
        pressure_ratio=3.3, vcc=0, h1=0, h2=0, h3=0)
    out = rc.tewi(fake, rc.Params(eta_motor=0.85),
                  rc.EnvParams(grid_kgco2_per_kwh=0.055))
    # m = 1000/150e3; P = m*30e3/0.85 = 235.29 W; E = 235.29 kWh/ano
    assert out["p_el_w"] == pytest.approx(235.294, rel=1e-4)
    assert out["tewi_direct"] == pytest.approx(1.0 * 0.10 * 10 * 1430)
    assert out["tewi_indirect"] == pytest.approx(235.294 * 0.055 * 10, rel=1e-4)


def test_r744_optimum_is_interior_and_refined():
    r = rc.simulate_r744(35)
    assert r.optimum_at_boundary is False
    p = rc.Params(r744_p_min_pa=r.p_high - 0.5e6, r744_p_max_pa=r.p_high + 0.5e6)
    assert rc.simulate_r744(35, p).cop == pytest.approx(r.cop, rel=1e-4)


def test_r744_rejects_subcritical_outlet():
    with pytest.raises(ValueError):
        rc.simulate_r744(25)


def test_motor_efficiency_explains_most_of_domanski_gap():
    cycle = val.reproduce_domanski("cycle").erro_pct.abs().mean()
    elec = val.reproduce_domanski("electrical").erro_pct.abs().mean()
    assert elec < cycle / 3
    assert elec < 8.0   # resíduo conhecido (~5%): ver README


def test_makhnatch_all_36_reference_points_are_included():
    d = val.compare_points(val.MAKHNATCH_2017)
    assert len(d) == 36
    assert d.erro_pct.abs().mean() < 20


def test_cabello_mass_flow_unit_is_not_g_per_s():
    """capacidade/vazão em g/s daria ~45-50 kJ/kg, impossível para R134a."""
    c = val.CABELLO_2015
    as_gs = val.implied_q_evap_kj_kg(c, "mass_flow_as_transcribed", "g/s")
    as_kgh = val.implied_q_evap_kj_kg(c, "mass_flow_as_transcribed", "kg/h")
    assert (as_gs < 100).all()
    assert ((as_kgh > 140) & (as_kgh < 200)).all()


def test_ranking_robustness_runs_and_sums_to_one():
    df = rc.ranking_robustness(["R134a", "R290", "R32"], 40, n_samples=15, seed=1)
    assert df["frac_melhor_cop"].sum() == pytest.approx(1.0)
    assert df["frac_melhor_tewi"].sum() == pytest.approx(1.0)


def test_sobol_eta_is_dominates_cop():
    sens = pytest.importorskip("SALib")
    import sensitivity
    df = sensitivity.sobol_indices("R134a", 45.0, n=32, seed=1)
    st = df[df.saida == "cop"].set_index("parametro")["ST"]
    assert st.idxmax() == "eta_is"
    tw = df[df.saida == "tewi"].set_index("parametro")["ST"]
    assert tw.idxmax() == "annual_leakage"   # R134a: parcela direta domina

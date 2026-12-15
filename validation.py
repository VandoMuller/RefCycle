"""Comparações com a literatura para o modelo refcycle.

Os CSVs experimentais são carregados de forma reproduzível da pasta do projeto.
As limitações e a interpretação de cada comparação estão registradas em README.md.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from refcycle import Params, simulate_subcritical

# --------------------------------------------------------------------------
# Domanski, Yashar e Kim (2005): Tabela 4 confirma eta_is=0,65, eta_motor=0,85,
# SH=SC=5 K e perdas de linha equivalentes a 1 K de ΔTsat.
# --------------------------------------------------------------------------
DOMANSKI_2005_COP = {
    38: {"R22": 3.898, "R134a": 3.993, "R410A": 3.703, "R32": 3.701, "R290": 3.929},
    45: {"R22": 3.063, "R134a": 3.133, "R410A": 2.869, "R32": 2.878, "R290": 3.074},
}


def reproduce_domanski(basis: str = "electrical", dtsat_suction_k: float = 1.0,
                       dtsat_discharge_k: float = 1.0) -> pd.DataFrame:
    """Reconstrói Domanski. ``basis``: 'electrical' (COP_ciclo * eta_motor) ou 'cycle'.

    Use 'electrical' se, conferindo o artigo, o COP publicado incluir o motor
    (eta_motor = 0,85 na Tabela 4). A convenção das perdas de 1 K de ΔTsat foi
    conferida na Tabela 4. Não ajuste parâmetros para fechar o resíduo.
    """
    if basis not in ("electrical", "cycle"):
        raise ValueError("basis deve ser 'electrical' ou 'cycle'.")
    p = Params(t_evap_c=7.0, superheat_k=5.0, subcooling_k=5.0, eta_is=0.65,
               eta_motor=0.85, loss_model="dtsat",
               dtsat_suction_k=dtsat_suction_k, dtsat_discharge_k=dtsat_discharge_k)
    rows = []
    for t_cond, table in DOMANSKI_2005_COP.items():
        for fluid, cop_pub in table.items():
            r = simulate_subcritical(fluid, float(t_cond), p)
            cop_model = r.cop_elec if basis == "electrical" else r.cop
            rows.append({"t_cond_c": t_cond, "fluid": fluid, "cop_publicado": cop_pub,
                         "cop_modelo": cop_model,
                         "erro_pct": 100.0 * (cop_model / cop_pub - 1.0)})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Dados experimentais completos, copiados para o repositório com os CSVs-fonte.
# eta_g do CSV Makhnatch fica preservada como coluna bruta não atribuída ao artigo.
# --------------------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parent
MAKHNATCH_2017 = pd.read_csv(DATA_DIR / "makhnatch_2017_r134a.csv")
MAKHNATCH_2017["eta_g_csv_unverified"] = MAKHNATCH_2017.pop("eta_g")
MAKHNATCH_2017["pr_pub"] = MAKHNATCH_2017.pop("PR")
MAKHNATCH_2017["ensaio"] = np.arange(1, len(MAKHNATCH_2017) + 1)
if len(MAKHNATCH_2017) != 36:
    raise ValueError("O CSV de Makhnatch deve conter os 36 ensaios usados na auditoria.")

# --------------------------------------------------------------------------
# Estado de cada conjunto de dados (atualizar conforme a conferência nos artigos).
VALIDATION_STATUS = {
    "domanski_2005": (
        "Tabela 4 confirma ηis=0,65, ηmotor=0,85 e perdas de 1 K ΔTsat; "
        "erro médio absoluto do COP elétrico: 4,79% (3,53–7,10%)."
    ),
    "makhnatch_2017": (
        "36 ensaios. COP capacidade/potência reproduz o publicado com MAPE 0,092%; "
        "temperatura de sucção reconstruída, então ηis é estimada. eta_g do CSV não "
        "é tratada como valor publicado nem como validação independente."
    ),
    "cabello_2015": (
        "9 ensaios R134a sem IHX; pressões e temperaturas de sucção/descarga medidas. "
        "ηglobal calculada: 20,64–40,54% (média 33,67%); 1 ponto abaixo da faixa "
        "23–43% reportada. A comparação de COP com o modelo-base não é calibração "
        "do compressor real."
    ),
}

# --------------------------------------------------------------------------
# Cabello et al. (2015): conjunto completo de nove ensaios R134a sem IHX.
# O CSV registra vazão em kg/h. O alias preserva compatibilidade com relatórios
# e verificações anteriores; use a unidade kg/h nos cálculos físicos.
# --------------------------------------------------------------------------
CABELLO_2015 = pd.read_csv(DATA_DIR / "cabello_2015_r134a_sem_ihx.csv")
CABELLO_2015["mass_flow_as_transcribed"] = CABELLO_2015["mass_flow_kg_h"]
CABELLO_2015["ensaio"] = np.arange(1, len(CABELLO_2015) + 1)
if len(CABELLO_2015) != 9:
    raise ValueError("O CSV de Cabello deve conter os nove ensaios R134a sem IHX.")


def implied_q_evap_kj_kg(df: pd.DataFrame, mass_flow_col: str, unit: str) -> pd.Series:
    """Efeito frigorífico implícito (capacidade / vazão) para uma unidade suposta.

    ``unit``: 'g/s' ou 'kg/h'. Para R134a em 5-12 °C de evaporação, valores
    plausíveis ficam em ~150-190 kJ/kg (o calor latente a 10 °C é ~190 kJ/kg).
    """
    factor = {"g/s": 1e-3, "kg/h": 1.0 / 3600.0}[unit]
    return df["capacity_w"] / (df[mass_flow_col] * factor) / 1e3


# --------------------------------------------------------------------------
# Comparação diagnóstica ponto a ponto (não ajusta o modelo)
# --------------------------------------------------------------------------
def _point_params(row: pd.Series, base: Params) -> Params:
    return replace(base, t_evap_c=float(row["t_evap_c"]),
                   superheat_k=float(row["superheat_k"]),
                   subcooling_k=float(row["subcooling_k"]))


def compare_points(df: pd.DataFrame, fluid: str = "R134a",
                   base: Params = Params()) -> pd.DataFrame:
    """Compara COP elétrico do modelo-base com capacidade/potência experimental.

    A comparação é entre o ciclo idealizado do RefCycle e ensaios com compressor
    hermético real; não deve ser interpretada como calibração direta de eta_is.
    """
    out = df.copy()
    cop_meas = df["capacity_w"] / df["power_w"]
    model, pr = [], []
    for _, row in df.iterrows():
        r = simulate_subcritical(fluid, float(row["t_cond_c"]), _point_params(row, base))
        model.append(r.cop_elec)
        pr.append(r.pressure_ratio)
    out["cop_medido"] = cop_meas
    out["cop_modelo_elec"] = model
    out["pressure_ratio"] = pr
    out["erro_pct"] = 100.0 * (out["cop_modelo_elec"] / out["cop_medido"] - 1.0)
    return out



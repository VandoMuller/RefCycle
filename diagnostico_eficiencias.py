import pandas as pd
import numpy as np
from CoolProp.CoolProp import PropsSI
from pathlib import Path

FLUID = 'R134a'
BASE = Path(__file__).resolve().parent
FILES = {
    'Makhnatch_2017': BASE / 'makhnatch_2017_r134a.csv',
    'Cabello_2015': BASE / 'cabello_2015_r134a_sem_ihx.csv',
}


def state(P, T):
    """Return enthalpy [J/kg] and entropy [J/kg/K] at P [Pa], T [K]."""
    h = PropsSI('H', 'P', float(P), 'T', float(T), FLUID)
    s = PropsSI('S', 'P', float(P), 'T', float(T), FLUID)
    return h, s


def calculate_row(Ps, Pd, Tsuc, Tdisc, mdot_kg_s, power_w):
    h1, s1 = state(Ps, Tsuc)
    h2s = PropsSI('H', 'P', float(Pd), 'S', float(s1), FLUID)
    h2a, _ = state(Pd, Tdisc)
    work_is = h2s - h1
    work_actual = h2a - h1
    eta_is = work_is / work_actual if work_actual > 0 else np.nan
    eta_global = mdot_kg_s * work_is / power_w if power_w > 0 else np.nan
    return eta_is, eta_global, h1, h2s, h2a


def makhnatch():
    path = FILES['Makhnatch_2017']
    df = pd.read_csv(path)
    out = []
    for i, r in df.iterrows():
        # Reconstruct evaporating and condensing pressures from the article's
        # saturation temperatures. The reported PR is retained as a cross-check.
        Ps = PropsSI('P', 'T', r.t_evap_c + 273.15, 'Q', 1, FLUID)
        Pd = PropsSI('P', 'T', r.t_cond_c + 273.15, 'Q', 0, FLUID)
        Tsuc = r.t_evap_c + r.superheat_k + 273.15
        Tdisc = r.t_disc_c + 273.15
        mdot = r.mass_flow_g_s / 1000.0
        eta_is, eta_global_calc, h1, h2s, h2a = calculate_row(
            Ps, Pd, Tsuc, Tdisc, mdot, r.power_w
        )
        out.append({
            'ensaio': i + 1,
            't_evap_C': r.t_evap_c,
            't_cond_C': r.t_cond_c,
            'PR_publicado': r.PR,
            'PR_reconstruido': Pd / Ps,
            'T_suc_reconstruida_C': Tsuc - 273.15,
            'T_descarga_medida_C': r.t_disc_c,
            'eta_is_calculada': eta_is,
            'status_eta_is': 'estimada: temperatura de sucção reconstruída',
            'eta_global_eletrica_calculada': eta_global_calc,
            'status_eta_global': 'calculada a partir de vazão, estados e potência elétrica',
            'eta_g_csv_nao_atribuida': r.eta_g,
            'COP_publicado': r.cop_pub,
            'COP_capacidade_potencia': r.capacity_w/r.power_w,
            'h1_kJ_kg': h1/1000,
            'h2s_kJ_kg': h2s/1000,
            'h2a_kJ_kg': h2a/1000,
            'P_suc_bar': Ps/1e5,
            'P_desc_bar': Pd/1e5,
        })
    return pd.DataFrame(out)


def cabello():
    path = FILES['Cabello_2015']
    df = pd.read_csv(path)
    out = []
    for i, r in df.iterrows():
        Ps = r.p_evap_mpa * 1e6
        Pd = r.p_cond_mpa * 1e6
        # Use measured suction temperature and measured discharge temperature.
        Tsuc = r.t_suc_c + 273.15
        Tdisc = r.t_disc_c + 273.15
        mdot = r.mass_flow_kg_h / 3600.0
        eta_is, eta_global_calc, h1, h2s, h2a = calculate_row(
            Ps, Pd, Tsuc, Tdisc, mdot, r.power_w
        )
        out.append({
            'ensaio': i + 1,
            't_evap_C': r.t_evap_c,
            't_cond_C': r.t_cond_c,
            'P_suc_MPa': r.p_evap_mpa,
            'P_desc_MPa': r.p_cond_mpa,
            'PR_calculado': Pd/Ps,
            'T_suc_medida_C': r.t_suc_c,
            'T_descarga_medida_C': r.t_disc_c,
            'eta_is_calculada': eta_is,
            'status_eta_is': 'calculada com temperatura de sucção medida',
            'eta_global_eletrica_calculada': eta_global_calc,
            'status_eta_global': 'calculada a partir de vazão, estados e potência elétrica',
            'COP_publicado': r.cop_pub,
            'COP_capacidade_potencia': r.capacity_w/r.power_w,
            'h1_kJ_kg': h1/1000,
            'h2s_kJ_kg': h2s/1000,
            'h2a_kJ_kg': h2a/1000,
        })
    return pd.DataFrame(out)


def summary(df, name):
    print(f'\n=== {name} ===')
    for col in ['eta_is_calculada', 'eta_global_eletrica_calculada']:
        vals = df[col].dropna()
        print(f'{col}: n={len(vals)}, média={vals.mean():.4f}, mínimo={vals.min():.4f}, máximo={vals.max():.4f}')
    if 'eta_g_csv_nao_atribuida' in df:
        print('eta_g existe no CSV bruto, mas não é tratada como eficiência publicada pelos autores.')
        print(f"PR: erro relativo médio entre reconstruído e coluna do CSV = {((df.PR_reconstruido-df.PR_publicado).abs()/df.PR_publicado).mean()*100:.3f}%")
        print('Eficiência isentrópica média por temperatura de condensação:')
        print((df.assign(eta_pct=100*df.eta_is_calculada)
                 .groupby(df.t_cond_C.round())['eta_pct'].mean().round(2).to_string()))
    cop_mape = ((df.COP_capacidade_potencia-df.COP_publicado).abs()/df.COP_publicado).mean()*100
    print(f"COP: erro percentual absoluto médio capacidade/potência vs publicado = {cop_mape:.3f}%")


def main():
    for key, path in FILES.items():
        if not path.exists():
            raise FileNotFoundError(f'Arquivo não encontrado: {path}')
    m = makhnatch()
    c = cabello()
    m.to_csv(BASE/'diagnostico_makhnatch.csv', index=False, decimal='.', sep=';')
    c.to_csv(BASE/'diagnostico_cabello.csv', index=False, decimal='.', sep=';')
    summary(m, 'MAKHNATCH 2017 — 36 ensaios')
    summary(c, 'CABELLO 2015 — 9 ensaios')
    print('\nArquivos gerados:')
    print(BASE/'diagnostico_makhnatch.csv')
    print(BASE/'diagnostico_cabello.csv')
    print('\nATENÇÃO: Makhnatch usa pressões reconstruídas pelas temperaturas de saturação; PR publicado é usado como verificação.')
    print('A eficiência global calculada pressupõe que power_w seja a potência elétrica total compatível com a vazão mássica medida.')
    print('eta_is em Makhnatch é estimada porque a temperatura de sucção foi reconstruída.')
    print('Interprete as eficiências globais considerando a fronteira de medição de potência e vazão do conjunto motor-compressor.')

if __name__ == '__main__':
    main()

"""Comparador de refrigerantes (Streamlit) em cima do módulo refcycle.

Rodar: streamlit run app.py
"""
from pathlib import Path
from io import BytesIO
from dataclasses import replace
import json

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from matplotlib.backends.backend_pdf import PdfPages

import refcycle as rc
import validation as val
from version import __version__

st.set_page_config(page_title="Comparador de refrigerantes", layout="wide")
st.title("Comparador de refrigerantes: desempenho, TEWI e custo")
st.caption(f"RefCycle v{__version__} · modelo exploratório para comparação de ciclos simples")
st.caption(
    "Ciclo de compressão de vapor simples (CoolProp). Os resultados dependem das "
    "hipóteses da barra lateral; veja a aba Limitações antes de usar os números."
)


PDF_HEADER_LABELS = {
    "Cenário de perda": "Cenário",
    "Amostras válidas": "N válidas",
    "COP elétrico": "COP elét.",
    "COP ciclo": "COP ciclo",
    "Razão de pressão": "Razão pressão",
    "T descarga (°C)": "T desc. (°C)",
    "Cap. volumétrica (kJ/m³)": "Cap. vol. (kJ/m³)",
    "Potência elétrica (W)": "Pot. elétrica (W)",
    "Consumo (kWh/ano)": "Consumo anual (kWh)",
    "Custo (R$/ano)": "Custo anual (R$)",
    "COP mínimo": "COP mín.",
    "COP máximo": "COP máx.",
    "Líder em COP (% das amostras)": "Líder COP (%)",
    "TEWI médio": "TEWI méd.",
    "TEWI P5": "TEWI P5",
    "TEWI P95": "TEWI P95",
    "Líder em TEWI (% das amostras)": "Líder TEWI (%)",
}


def add_pdf_table(ax, frame, bbox):
    """Desenha tabela PDF com cabeçalhos curtos e larguras proporcionais."""
    headers = [PDF_HEADER_LABELS.get(str(column), str(column)) for column in frame.columns]
    cells = []
    for row in frame.itertuples(index=False, name=None):
        cells.append([
            "" if pd.isna(value) else f"{value:.3f}" if isinstance(value, (int, float)) else str(value)
            for value in row
        ])
    weights = []
    for column_index, header in enumerate(headers):
        longest = max([len(header)] + [len(row[column_index]) for row in cells])
        weights.append(max(7, min(longest, 28)))
    total_weight = sum(weights)
    table = ax.table(
        cellText=cells, colLabels=headers,
        colWidths=[weight / total_weight for weight in weights],
        cellLoc="center", colLoc="center", bbox=bbox,
    )
    table.auto_set_font_size(False)
    table.set_fontsize(max(6, min(8, 80 / max(1, len(frame.columns)))))
    for (row_index, _), cell in table.get_celld().items():
        if row_index == 0:
            cell.set_text_props(weight="bold", color="white")
            cell.set_facecolor("#34495e")
        elif row_index % 2 == 0:
            cell.set_facecolor("#edf2f7")
    return table


@st.cache_data(max_entries=8, show_spinner=False)
def build_analysis_pdf(title, tables, notes=(), charts=()):
    """Gera um relatório PDF com tabelas e gráficos de uma aba do app."""
    buffer = BytesIO()
    with PdfPages(buffer) as pdf:
        for section_title, frame in tables:
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            ax.axis("off")
            ax.text(0.02, 0.97, title, fontsize=18, fontweight="bold",
                    va="top", transform=ax.transAxes)
            ax.text(0.02, 0.89, section_title, fontsize=12, fontweight="bold",
                    va="top", transform=ax.transAxes)
            if notes:
                ax.text(0.02, 0.82, "\n".join(notes), fontsize=8, va="top",
                        linespacing=1.4, wrap=True, transform=ax.transAxes)
            add_pdf_table(ax, frame, bbox=[0.02, 0.04, 0.96, 0.67])
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)

        for chart_title, frame, chart_kind in charts:
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            if chart_kind == "line":
                for series_name in frame.columns:
                    ax.plot(frame.index, frame[series_name], marker="o", label=str(series_name))
                ax.set_xlabel("Temperatura de rejeição (°C)")
                ax.set_ylabel("COP elétrico")
                ax.legend(title="Fluido", ncol=2)
            elif chart_kind == "stacked_bar":
                frame.plot.bar(stacked=True, ax=ax)
                ax.set_xlabel("Fluido")
                ax.set_ylabel("kgCO₂ equivalente")
                ax.legend(title="Componente")
            ax.set_title(chart_title, fontsize=15, fontweight="bold")
            ax.grid(axis="y", alpha=0.25)
            fig.tight_layout()
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)
    return buffer.getvalue()


def build_ranking_pdf(summary, pairwise_results, config):
    """Monta um relatório PDF com resumo, configurações e matrizes par a par."""
    buffer = BytesIO()
    cop_columns = [
        "Cenário de perda", "Fluido", "Amostras válidas", "COP médio", "COP mínimo",
        "COP P5", "COP P95", "COP máximo", "Líder em COP (% das amostras)",
    ]
    tewi_columns = [
        "Cenário de perda", "Fluido", "Amostras válidas", "TEWI médio", "TEWI P5",
        "TEWI P95", "Líder em TEWI (% das amostras)",
    ]
    settings = (
        f"ηis explorada: {config['ηis mínimo']:.2f}–{config['ηis máximo']:.2f}  |  "
        f"Amostras: {config['Número de amostras']}  |  Rejeição: {config['Temperatura de rejeição (°C)']} °C  |  "
        f"Evaporação: {config['Temperatura de evaporação (°C)']} °C\n"
        f"SH/SC: {config['Superaquecimento (K)']} / {config['Sub-resfriamento (K)']} K  |  "
        f"η motor: {config['η motor']:.2f}  |  Fluido(s): {config['Fluidos selecionados']}\n"
        f"Approach cond./R744: {config['Approach condensador (K)']} / {config['Approach gas cooler R744 (K)']} K  |  "
        f"Perdas: evaporador {config['Perda evaporador (kPa)']} kPa, lado alto {config['Perda lado alto (kPa)']} kPa\n"
        f"TEWI: carga {config['Carga de refrigerante (kg)']}, vazamento {config['Vazamento anual (%)']:.1f}%/ano, "
        f"GWP100 {config['Base GWP100']}, "
        f"capacidade {config['Capacidade (W)']} W, operação {config['Horas por dia']} h/dia × "
        f"{config['Dias por ano']} dias/ano = {config['Total de horas anuais']} h/ano, "
        f"vida {config['Vida útil (anos)']} anos, "
        f"rede {config['Fator de emissão da rede (kgCO2/kWh)']} kgCO₂/kWh"
    )

    with PdfPages(buffer) as pdf:
        fig, ax = plt.subplots(figsize=(11.69, 8.27))
        ax.axis("off")
        ax.text(0.02, 0.97, "Sensibilidade do ranking — resultados de COP", fontsize=17,
                fontweight="bold", va="top", transform=ax.transAxes)
        ax.text(0.02, 0.89, settings, fontsize=7, va="top", linespacing=1.3,
                transform=ax.transAxes)
        ax.text(
            0.02, 0.61,
            "A faixa de ηis é exploratória. As frequências são condicionais a amostras uniformes nessa faixa, "
            "não probabilidades calibradas. COP mínimo e máximo são os extremos observados nas amostras.",
            fontsize=7, va="top", wrap=True, transform=ax.transAxes,
        )
        cop_table = summary[cop_columns].copy()
        cop_table["Cenário de perda"] = cop_table["Cenário de perda"].replace({
            "Queda fixa em kPa (TCC)": "Queda fixa (TCC)",
            "1 K de ΔTsat (Domanski)": "1 K ΔTsat (Domanski)",
        })
        add_pdf_table(ax, cop_table, bbox=[0.02, 0.04, 0.96, 0.50])
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(11.69, 8.27))
        ax.axis("off")
        ax.text(0.02, 0.97, "Sensibilidade do ranking — resultados de TEWI", fontsize=17,
                fontweight="bold", va="top", transform=ax.transAxes)
        ax.text(
            0.02, 0.88,
            f"Mesma faixa exploratória de ηis: {config['ηis mínimo']:.2f}–{config['ηis máximo']:.2f}; "
            f"{config['Número de amostras']} amostras por cenário. Os percentuais são condicionais à amostragem uniforme.",
            fontsize=8, va="top", wrap=True, transform=ax.transAxes,
        )
        tewi_table = summary[tewi_columns].copy()
        tewi_table["Cenário de perda"] = tewi_table["Cenário de perda"].replace({
            "Queda fixa em kPa (TCC)": "Queda fixa (TCC)",
            "1 K de ΔTsat (Domanski)": "1 K ΔTsat (Domanski)",
        })
        add_pdf_table(ax, tewi_table, bbox=[0.02, 0.04, 0.96, 0.75])
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        for label, pairwise in pairwise_results.items():
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            matrix = pairwise.to_numpy(dtype=float)
            image = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=100)
            ax.set_xticks(range(len(pairwise.columns)), labels=pairwise.columns, rotation=35, ha="right")
            ax.set_yticks(range(len(pairwise.index)), labels=pairwise.index)
            ax.set_xlabel("Fluido da coluna")
            ax.set_ylabel("Fluido da linha")
            ax.set_title(f"COP: comparação par a par — {label}", pad=18, fontweight="bold")
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    value = matrix[i, j]
                    ax.text(j, i, "—" if pd.isna(value) else f"{value:.1f}%",
                            ha="center", va="center", fontsize=9,
                            color="white" if not pd.isna(value) and value >= 55 else "#222222")
            fig.colorbar(image, ax=ax, label="Amostras válidas em que a linha supera a coluna (%)")
            fig.text(
                0.5, 0.03,
                "Percentuais condicionais à faixa de ηis escolhida; 100% indica que a linha superou a coluna "
                "em todas as amostras válidas para o par.",
                ha="center", fontsize=9,
            )
            fig.tight_layout(rect=[0.03, 0.07, 0.97, 0.94])
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)

    return buffer.getvalue()

# ---------------------------------------------------------------- entradas
with st.sidebar:
    st.header("Fluidos")
    fluids = st.multiselect("Refrigerantes", rc.FLUIDS, default=rc.FLUIDS)
    st.header("Ciclo")
    t_evap = st.slider("Temperatura de evaporação (°C)", -15.0, 15.0, 7.0, 0.5)
    sh = st.slider("Superaquecimento (K)", 0.0, 12.0, 5.0, 0.5)
    sc = st.slider("Sub-resfriamento (K)", 0.0, 12.0, 5.0, 0.5)
    eta_is = st.slider("Eficiência isentrópica do compressor", 0.40, 0.90, 0.65, 0.01)
    eta_motor = st.slider("Eficiência do motor", 0.70, 0.98, 0.85, 0.01)
    loss_choice = st.selectbox(
        "Convenção de perda de pressão",
        ["Queda fixa em kPa (modelo do TCC)", "1 K de ΔTsat (Domanski)"],
        help="Escolha um cenário; as convenções são comparadas separadamente na análise de ranking.",
    )
    loss_model = "pa" if loss_choice.startswith("Queda fixa") else "dtsat"
    if loss_model == "pa":
        dp_evap = st.slider("Queda de pressão no evaporador (kPa)", 0, 60, 25)
        dp_cond = st.slider("Queda de pressão no condensador/gas cooler (kPa)", 0, 100, 40)
    else:
        dp_evap = 25
        dp_cond = st.slider("Queda no lado alto do gas cooler R744 (kPa)", 0, 100, 40)
        st.caption("Para os demais fluidos, o cenário selecionado usa 1 K de ΔTsat nas linhas.")
    st.header("Fonte fria")
    t_sink = st.slider("Temperatura de rejeição (°C)", 33, 55, 45)
    app_cond = st.slider("Approach do condensador (K)", 0.0, 10.0, 0.0, 0.5)
    app_gc = st.slider("Approach do gas cooler R744 (K)", 0.0, 10.0, 0.0, 0.5)
    st.header("TEWI e custo")
    capacity = st.number_input("Capacidade frigorífica (W)", 100.0, 100000.0, 1000.0, 100.0)
    hours_per_day = st.number_input("Horas de funcionamento por dia", 0.5, 24.0, 4.0, 0.5)
    days_per_year = st.number_input("Dias de funcionamento por ano", 1, 365, 250, 1)
    hours = hours_per_day * days_per_year
    st.caption(f"Total calculado: {hours:,.0f} horas por ano")
    life = st.number_input("Vida útil (anos)", 1, 30, 10)
    leak = st.slider("Vazamento anual (% da carga)", 0.0, 30.0, 10.0, 0.5) / 100
    gwp_basis = st.selectbox(
        "Base de GWP (100 anos)", ["AR4", "AR6"], index=0,
        help="AR4 preserva a série histórica; AR6 usa valores atuais. No AR4, R290 usa 3,3 e R1234yf usa o valor legado 4, que o IPCC AR4 não lista explicitamente.",
    )
    gwp_values = rc.GWP_AR4 if gwp_basis == "AR4" else rc.GWP_AR6
    charge_mode = st.selectbox("Carga de refrigerante", ["Igual para todos", "Definir por fluido"])
    charge_by_fluid = None
    if charge_mode == "Igual para todos":
        charge = st.number_input("Carga igual para todos (kg)", 0.05, 50.0, 1.0, 0.05)
        charge_description = f"igual para todos: {charge:g} kg"
    else:
        charge = 1.0
        charge_by_fluid = {}
        for selected_fluid in fluids:
            charge_by_fluid[selected_fluid] = st.number_input(
                f"Carga de {selected_fluid} (kg)", 0.05, 50.0, 1.0, 0.05,
                key=f"charge_kg_{selected_fluid}",
            )
        charge_description = "; ".join(
            f"{fluid}: {value:g} kg" for fluid, value in charge_by_fluid.items()
        ) or "por fluido (selecione refrigerantes)"
        st.caption("Os valores iniciais de 1 kg são apenas referência; use dados do sistema ou de uma fonte técnica.")
    grid = st.number_input(
        "Fator de emissão da rede (kgCO₂/kWh)", 0.0, 1.5, 0.0461, 0.001,
        format="%.4f",
        help="Valor inicial: fator médio anual do SIN publicado pelo MCTI para 2025. Ajuste para a região, o período e o método adequados ao seu estudo.",
    )
    st.caption("Referência inicial: 2025, MCTI/SIN. O valor é editável e não é atualizado automaticamente.")
    tariff = st.number_input("Tarifa de energia (R$/kWh)", 0.0, 5.0, 0.76, 0.01)

if not fluids:
    st.warning("Escolha ao menos um fluido.")
    st.stop()

params = rc.Params(t_evap_c=t_evap, superheat_k=sh, subcooling_k=sc, eta_is=eta_is,
                   eta_motor=eta_motor, loss_model=loss_model,
                   dp_evap_pa=dp_evap * 1e3, dp_cond_pa=dp_cond * 1e3)
env = rc.EnvParams(capacity_w=capacity, hours_per_year=hours, lifetime_years=life,
                   annual_leakage=leak, charge_kg=charge, charge_by_fluid=charge_by_fluid,
                   grid_kgco2_per_kwh=grid, gwp=gwp_values)


@st.cache_data(show_spinner="Calculando ciclos...")
def compute(fluids, temps, params, env, app_cond, app_gc):
    return rc.run_grid(fluids, temps, params, env,
                       approach_cond_k=app_cond, approach_gc_k=app_gc)


temps = tuple(range(33, 56, 2))
df = compute(tuple(fluids), temps, params, env, app_cond, app_gc)
if "erro" in df and (df["erro"] != "").any():
    bad = df[df["erro"] != ""]
    with st.expander(f"{len(bad)} caso(s) não calculado(s) (ex.: R744 abaixo de Tcrit)"):
        st.dataframe(
            bad[["fluid", "t_sink_c", "erro"]], hide_index=True,
            alt="Casos de cálculo que não puderam ser avaliados e o motivo do erro.",
        )
    df = df[df["erro"] == ""]

now = df[df["t_sink_c"] == min(temps, key=lambda t: abs(t - t_sink))].copy()
now["custo_anual_brl"] = now["e_annual_kwh"] * tariff

tab_cycle, tab_tewi, tab_unc, tab_sobol, tab_lim = st.tabs(
    ["Ciclo e custo", "TEWI", "Sensibilidade do ranking", "Sensibilidade (Sobol)", "Limitações"])

with tab_cycle:
    st.subheader(f"Resultados com fonte fria a ~{int(now['t_sink_c'].iloc[0]) if len(now) else t_sink} °C")
    cols = {"fluid": "Fluido", "cop": "COP ciclo", "cop_elec": "COP elétrico",
            "pressure_ratio": "Razão de pressão", "t2_c": "T descarga (°C)",
            "vcc": "Cap. volumétrica (kJ/m³)", "p_el_w": "Potência elétrica (W)",
            "e_annual_kwh": "Consumo (kWh/ano)", "custo_anual_brl": "Custo (R$/ano)"}
    show = now[list(cols)].rename(columns=cols)
    show["Cap. volumétrica (kJ/m³)"] /= 1e3
    st.dataframe(
        show.round(2), hide_index=True, width="stretch",
        alt="Indicadores de desempenho e custo anual dos refrigerantes selecionados.",
    )
    boundary_rows = now[
        (now["fluid"] == "R744") & now["optimum_at_boundary"].fillna(False).astype(bool)
    ] if "optimum_at_boundary" in now else pd.DataFrame()
    if not boundary_rows.empty:
        p_opt = float(boundary_rows.iloc[0]["p_high"])
        boundary_side = "inferior" if p_opt <= params.r744_p_min_pa + 0.05e6 else "superior"
        st.warning(
            f"A pressão ótima do R744 ficou junto ao limite {boundary_side} da faixa de busca "
            f"({p_opt / 1e6:.2f} MPa). Amplie a faixa e recalcule para confirmar o ótimo."
        )
    st.subheader("COP elétrico × temperatura de rejeição")
    cycle_curve = df.pivot(index="t_sink_c", columns="fluid", values="cop_elec")
    st.line_chart(cycle_curve, alt="COP elétrico dos refrigerantes conforme a temperatura de rejeição aumenta.")
    cycle_performance = show[[
        "Fluido", "COP ciclo", "COP elétrico", "Razão de pressão", "T descarga (°C)",
        "Cap. volumétrica (kJ/m³)",
    ]].rename(columns={
        "Razão de pressão": "Razão p", "T descarga (°C)": "T desc. (°C)",
        "Cap. volumétrica (kJ/m³)": "Cap. vol. (kJ/m³)",
    })
    cycle_cost = show[[
        "Fluido", "Potência elétrica (W)", "Consumo (kWh/ano)", "Custo (R$/ano)",
    ]].rename(columns={
        "Potência elétrica (W)": "Potência (W)",
        "Consumo (kWh/ano)": "Consumo anual (kWh)",
        "Custo (R$/ano)": "Custo anual (R$)",
    })
    st.download_button(
        "Baixar ciclo e custo em PDF",
        data=build_analysis_pdf(
            "Ciclo e custo",
            [("Desempenho dos refrigerantes", cycle_performance.round(2).reset_index(drop=True)),
             ("Energia e custo anual", cycle_cost.round(2).reset_index(drop=True))],
            notes=[
                f"Evaporação: {t_evap:g} °C; superaquecimento: {sh:g} K; sub-resfriamento: {sc:g} K.",
                f"ηis: {eta_is:.2f}; η motor: {eta_motor:.2f}; perda: {loss_choice}.",
                f"Rejeição: {t_sink:g} °C; operação: {hours_per_day:g} h/dia × {days_per_year} dias/ano = {hours:g} h/ano.",
                f"Tarifa elétrica: R$ {tariff:.2f}/kWh.",
            ],
            charts=[("COP elétrico × temperatura de rejeição", cycle_curve, "line")],
        ),
        file_name="relatorio_ciclo_custo.pdf", mime="application/pdf", on_click="ignore",
    )
    cycle_export = show.round(6).copy()
    cycle_context = {
        "Versão do modelo": __version__, "Base GWP100": gwp_basis,
        "Temperatura de evaporação (°C)": t_evap,
        "Superaquecimento (K)": sh, "Sub-resfriamento (K)": sc,
        "Temperatura de rejeição usada (°C)": float(now["t_sink_c"].iloc[0]) if len(now) else t_sink,
        "Eficiência isentrópica": eta_is, "Eficiência do motor": eta_motor,
        "Convenção de perda": loss_choice, "Fator da rede (kgCO2/kWh)": grid,
        "Tarifa (R$/kWh)": tariff, "Horas anuais": hours,
    }
    for key, value in cycle_context.items():
        cycle_export[key] = value
    st.download_button(
        "Baixar ciclo e custo em CSV",
        data=cycle_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name="ciclo_custo_refcycle.csv", mime="text/csv", on_click="ignore",
    )
    if st.button("Comparar cenários de perda lado a lado", key="compare_loss_cycle"):
        comparison_frames = []
        with st.spinner("Calculando os dois cenários de perda..."):
            for scenario_label, scenario_model in (
                ("Queda fixa em kPa (TCC)", "pa"),
                ("1 K de ΔTsat (Domanski)", "dtsat"),
            ):
                scenario = rc.run_grid(
                    tuple(fluids), [float(now["t_sink_c"].iloc[0])],
                    replace(params, loss_model=scenario_model), env,
                    approach_cond_k=app_cond, approach_gc_k=app_gc,
                )
                scenario["custo_anual_brl"] = scenario["e_annual_kwh"] * tariff
                scenario.insert(0, "Cenário de perda", scenario_label)
                comparison_frames.append(scenario)
        comparison = pd.concat(comparison_frames, ignore_index=True)
        comparison_view = comparison.rename(columns={
            "fluid": "Fluido", "cop": "COP ciclo", "cop_elec": "COP elétrico",
            "p_el_w": "Potência elétrica (W)", "e_annual_kwh": "Consumo anual (kWh)",
            "custo_anual_brl": "Custo anual (R$)", "tewi": "TEWI total",
            "p_high": "Pressão alta (Pa)", "optimum_at_boundary": "Ótimo R744 no limite",
        })
        comparison_cols = [
            name for name in ("Cenário de perda", "Fluido", "COP ciclo", "COP elétrico",
                              "Potência elétrica (W)", "Consumo anual (kWh)",
                              "Custo anual (R$)", "TEWI total", "Pressão alta (Pa)",
                              "Ótimo R744 no limite", "erro")
            if name in comparison_view.columns
        ]
        comparison_view = comparison_view[comparison_cols]
        st.caption("São dois cenários determinísticos; a diferença entre eles não é uma faixa de incerteza.")
        st.dataframe(
            comparison_view.round(4), hide_index=True, width="stretch",
            alt="Comparação lado a lado de desempenho, energia, custo e TEWI sob as duas convenções de perda de pressão.",
        )
        st.download_button(
            "Baixar comparação de cenários em CSV",
            data=comparison_view.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
            file_name="comparacao_cenarios_perda_refcycle.csv",
            mime="text/csv", on_click="ignore",
        )

with tab_tewi:
    st.subheader(f"TEWI (kgCO₂eq) na vida útil — GWP {gwp_basis}, horizonte de 100 anos")
    t = now.set_index("fluid")[["tewi_direct", "tewi_indirect"]]
    tewi_table = now.set_index("fluid")[["tewi_direct", "tewi_indirect", "tewi"]].copy()
    tewi_table.columns = ["Direto (vazamento)", "Indireto (energia)", "TEWI total"]
    t.columns = ["Direto (vazamento)", "Indireto (energia)"]
    r290_gwp_note = (
        "Para R290, GWP100 0,02 segue o cálculo do Anexo VI do Regulamento (UE) 2024/573, baseado em AR6."
        if gwp_basis == "AR6" else
        "A base AR4 mantém os valores históricos usados no projeto."
    )
    st.bar_chart(t, alt="Emissões diretas por vazamento e indiretas por consumo de energia, por refrigerante.")
    if charge_by_fluid:
        st.caption(f"Cargas usadas: {charge_description}. Os valores devem representar o sistema comparado.")
    else:
        st.caption("A carga está igual para todos; isso pode favorecer fluidos de baixa densidade, como o R290. "
                   "Use ‘Definir por fluido’ se tiver cargas específicas.")
    st.download_button(
        "Baixar TEWI em PDF",
        data=build_analysis_pdf(
            "TEWI",
            [("Emissões diretas, indiretas e totais", tewi_table.reset_index().round(3))],
            notes=[
                f"Rejeição: {t_sink:g} °C; operação: {hours_per_day:g} h/dia × {days_per_year} dias/ano = {hours:g} h/ano.",
                f"Carga(s): {charge_description}; vazamento anual: {100 * leak:g}%; vida útil: {life} anos.",
                f"GWP100: {gwp_basis}; fator de emissão da rede: {grid:g} kgCO₂/kWh.",
                r290_gwp_note,
            ],
            charts=[("TEWI por fluido e componente", t, "stacked_bar")],
        ),
        file_name="relatorio_tewi.pdf", mime="application/pdf", on_click="ignore",
    )
    tewi_export = tewi_table.reset_index().round(6)
    tewi_context = {
        "Versão do modelo": __version__, "Base GWP100": gwp_basis,
        "Carga utilizada": charge_description,
        "Vazamento anual (fração da carga)": leak,
        "Vida útil (anos)": life, "Horas anuais": hours,
        "Fator da rede (kgCO2/kWh)": grid,
        "Temperatura de evaporação (°C)": t_evap,
        "Temperatura de rejeição usada (°C)": float(now["t_sink_c"].iloc[0]) if len(now) else t_sink,
        "COP elétrico considerado": "calculado pelo ciclo; consulte a aba Ciclo e custo",
    }
    for key, value in tewi_context.items():
        tewi_export[key] = value
    st.download_button(
        "Baixar TEWI em CSV",
        data=tewi_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name="tewi_refcycle.csv", mime="text/csv", on_click="ignore",
    )

with tab_unc:
    st.write(
        "Esta análise mostra se a ordem dos fluidos muda quando a eficiência isentrópica "
        "(ηis) varia. Os outros parâmetros ficam fixos, e os dois cenários de perda de pressão "
        "são calculados separadamente."
    )
    st.info(
        "Referência: ηis = 0,65 é o valor pontual usado no caso-base e confirmado na "
        "reprodução de Domanski et al. (2005). Não temos uma faixa experimental que "
        "represente o compressor específico do TCC. Por isso, 0,60–0,80 é uma faixa "
        "exploratória para testar a sensibilidade do ranking, não uma incerteza medida. "
        "Os dados de outros compressores não definem diretamente essa faixa."
    )
    eta_bounds = st.slider(
        "Faixa exploratória de ηis",
        min_value=0.40, max_value=0.90, value=rc.DEFAULT_RANGES["eta_is"],
        step=0.01,
        help="Mude os limites para observar se o ranking muda. Sem dados do compressor do TCC, não interprete as frequências como probabilidades reais.",
    )
    n_samples = st.slider("Amostras de ηis", 50, 500, 200, 50)
    if st.button("Comparar convenções e ranking"):
        scenario_results = []
        pairwise_results = {}
        with st.spinner("Simulando os dois cenários..."):
            for label, model in (
                ("Queda fixa em kPa (TCC)", "pa"),
                ("1 K de ΔTsat (Domanski)", "dtsat"),
            ):
                result, pairwise = rc.ranking_eta_band(
                    fluids, t_sink, params, env, eta_bounds=eta_bounds,
                    loss_model=model, n_samples=n_samples, seed=42,
                    approach_cond_k=app_cond, approach_gc_k=app_gc,
                )
                result.insert(0, "convenção", label)
                scenario_results.append(result)
                pairwise_results[label] = pairwise
        summary = pd.concat(scenario_results, ignore_index=True)
        summary["Líder em COP (% das amostras)"] = 100 * summary["frac_best_cop"]
        summary["Líder em TEWI (% das amostras)"] = 100 * summary["frac_best_tewi"]
        view = summary.rename(columns={
            "fluid": "Fluido", "n_valid": "Amostras válidas",
            "cop_mean": "COP médio", "cop_min": "COP mínimo", "cop_max": "COP máximo",
            "cop_p05": "COP P5", "cop_p95": "COP P95",
            "tewi_mean": "TEWI médio", "tewi_p05": "TEWI P5", "tewi_p95": "TEWI P95",
            "convenção": "Cenário de perda",
        })
        columns = ["Cenário de perda", "Fluido", "Amostras válidas",
                   "COP médio", "COP mínimo", "COP P5", "COP P95", "COP máximo",
                   "Líder em COP (% das amostras)", "TEWI médio", "TEWI P5", "TEWI P95",
                   "Líder em TEWI (% das amostras)"]
        st.dataframe(
            view[columns].round(3), hide_index=True, width="stretch",
            alt="Resumo da sensibilidade do ranking de refrigerantes para os cenários de perda selecionados.",
        )
        st.caption(
            "Exemplo: 100% em ‘Líder em COP’ significa que esse fluido teve o maior COP "
            "em todas as amostras simuladas dentro da faixa escolhida."
        )
        config = {
            "Versão do modelo": __version__,
            "ηis mínimo": eta_bounds[0], "ηis máximo": eta_bounds[1],
            "Número de amostras": n_samples, "Temperatura de rejeição (°C)": t_sink,
            "Temperatura de evaporação (°C)": t_evap,
            "Superaquecimento (K)": sh, "Sub-resfriamento (K)": sc,
            "ηis referência do caso-base": eta_is, "η motor": eta_motor,
            "Approach condensador (K)": app_cond,
            "Approach gas cooler R744 (K)": app_gc,
            "Perda evaporador (kPa)": dp_evap,
            "Perda lado alto (kPa)": dp_cond,
            "Capacidade (W)": capacity, "Horas por dia": hours_per_day,
            "Dias por ano": days_per_year, "Total de horas anuais": hours,
            "Vida útil (anos)": life, "Vazamento anual (%)": 100 * leak,
            "Carga de refrigerante (kg)": charge_description,
            "Base GWP100": gwp_basis,
            "Fator de emissão da rede (kgCO2/kWh)": grid,
            "Semente aleatória": 42,
            "Fluidos selecionados": ", ".join(fluids),
        }
        config.update({
            f"Carga {fluid} (kg)": (charge_by_fluid or {}).get(fluid, charge)
            for fluid in fluids
        })
        summary_export = view[columns].copy()
        for key, value in config.items():
            summary_export[key] = value
        st.download_button(
            "Baixar resultados e configurações (CSV)",
            data=summary_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
            file_name="sensibilidade_ranking_resultados.csv",
            mime="text/csv",
            on_click="ignore",
        )
        pairwise_export_frames = []
        for label, pairwise in pairwise_results.items():
            with st.expander(f"Comparação par a par de COP — {label}"):
                st.caption("Cada célula é a porcentagem das amostras válidas para ambos em que o fluido da linha supera o da coluna em COP.")
                st.dataframe(
                    pairwise.round(1), width="stretch",
                    alt="Percentual de amostras em que o refrigerante da linha supera o da coluna em COP.",
                )
            long_pairwise = pairwise.rename_axis("Fluido da linha").reset_index().melt(
                id_vars="Fluido da linha", var_name="Fluido da coluna",
                value_name="Amostras em que linha supera coluna (%)",
            )
            long_pairwise.insert(0, "Cenário de perda", label)
            for key, value in config.items():
                long_pairwise[key] = value
            pairwise_export_frames.append(long_pairwise)
        pairwise_export = pd.concat(pairwise_export_frames, ignore_index=True)
        st.download_button(
            "Baixar comparações par a par (CSV)",
            data=pairwise_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
            file_name="sensibilidade_ranking_par_a_par.csv",
            mime="text/csv",
            on_click="ignore",
        )
        st.download_button(
            "Baixar relatório em PDF",
            data=build_ranking_pdf(view[columns], pairwise_results, config),
            file_name="relatorio_sensibilidade_ranking.pdf",
            mime="application/pdf",
            on_click="ignore",
        )
    st.caption(
        "As frequências e percentuais são condicionais a uma amostragem uniforme no intervalo de ηis; "
        "não são probabilidades calibradas da realidade. As duas convenções permanecem cenários separados. "
        "No R744, a perda de alta pressão segue fixa em kPa porque não há condensação com ΔTsat."
    )

with tab_sobol:
    convergence_path = Path(__file__).with_name("sobol_convergence_45C.csv")
    if convergence_path.exists():
        sob = pd.read_csv(convergence_path)
        metadata_path = Path(__file__).with_name("sobol_metadata_45C.json")
        sobol_metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else None
        if "gwp_basis" not in sob.columns:
            sob["gwp_basis"] = "AR4"
        sob = sob[sob["gwp_basis"] == gwp_basis].copy()
        st.write("Índices calculados para o cenário de fonte fria a 45 °C.")
        if sobol_metadata:
            st.caption(
                f"Base GWP {gwp_basis} · RefCycle {sobol_metadata['model_version']} · "
                f"gerado em {sobol_metadata['generated_at_utc']} · "
                f"Python {sobol_metadata['runtime']['python_version']} / SALib {sobol_metadata['runtime']['packages']['SALib']}. "
                "COP não depende de GWP e tem índices iguais nas duas bases."
            )
        else:
            st.warning("Falta o arquivo de proveniência sobol_metadata_45C.json para identificar a versão destes índices.")
        st.info(
            "N é o tamanho-base do método Sobol. Como há 8 parâmetros e não calculamos "
            "interações de segunda ordem explicitamente, cada N exige N × 10 simulações "
            "por fluido. Os intervalos ± são estimativas bootstrap de 95% do SALib; "
            "representam incerteza numérica dos índices, não incerteza física dos parâmetros."
        )
        sobol_fluid = st.selectbox("Fluido para detalhar", rc.FLUIDS, key="sobol_fluid")
        sobol_output_label = st.selectbox("Resultado analisado", ["COP", "TEWI"], key="sobol_output")
        sobol_output = "cop" if sobol_output_label == "COP" else "tewi"
        available_n = sorted(sob["N"].unique().astype(int))
        selected_n = st.selectbox("N para mostrar S1 e ST", available_n, index=len(available_n) - 1)
        param_labels = {
            "eta_is": "ηis", "eta_motor": "η motor", "superheat_k": "Superaquecimento",
            "subcooling_k": "Sub-resfriamento", "dp_evap_pa": "Perda no evaporador",
            "dp_cond_pa": "Perda no condensador", "annual_leakage": "Vazamento anual",
            "grid_kgco2_per_kwh": "Fator de emissão da rede",
        }
        detail = sob[
            (sob["fluid"] == sobol_fluid) &
            (sob["saida"] == sobol_output) &
            (sob["N"] == selected_n)
        ].copy()
        detail["Parâmetro"] = detail["parametro"].map(param_labels).fillna(detail["parametro"])
        st.subheader(f"S1 e ST com N = {selected_n}")
        st.caption("S1 mede o efeito individual. ST inclui o efeito individual e as interações desse parâmetro com os demais.")
        sobol_detail_view = detail[["Parâmetro", "S1", "S1_conf", "ST", "ST_conf"]].rename(columns={
            "S1": "S1", "S1_conf": "± 95% S1", "ST": "ST", "ST_conf": "± 95% ST",
        }).round(3)
        st.dataframe(
            sobol_detail_view,
            hide_index=True, width="stretch",
            alt="Índices Sobol S1 e ST, com incertezas bootstrap de 95%, para o fluido e N selecionados.",
        )

        convergence = sob[
            (sob["fluid"] == sobol_fluid) & (sob["saida"] == sobol_output)
        ].copy()
        st.subheader("Estabilidade de ST ao aumentar N")
        st.caption("ΔST mostra a mudança absoluta em relação ao tamanho de amostra anterior.")
        st_by_n = convergence.pivot(index="parametro", columns="N", values="ST")
        delta_by_n = convergence.pivot(index="parametro", columns="N", values="delta_ST")
        convergence_view = pd.DataFrame(index=st_by_n.index)
        convergence_view["Parâmetro"] = [param_labels.get(name, name) for name in st_by_n.index]
        for n_value in available_n:
            convergence_view[f"ST N={n_value}"] = st_by_n[n_value]
        for previous_n, next_n in zip(available_n, available_n[1:]):
            convergence_view[f"ΔST {previous_n}→{next_n}"] = delta_by_n[next_n]
        sobol_convergence_view = convergence_view.reset_index(drop=True).round(3)
        st.dataframe(
            sobol_convergence_view, hide_index=True, width="stretch",
            alt="Índices ST por parâmetro em diferentes tamanhos de amostra e mudanças entre tamanhos consecutivos.",
        )
        st.caption(
            "ST e S1 próximos indicam pouca interação agregada daquele parâmetro; uma diferença maior "
            "sugere interações com outros parâmetros. Para apontar quais pares interagem, seria preciso "
            "calcular índices S2 de segunda ordem."
        )
        sobol_export = sob.copy()
        sobol_export["Versão do modelo"] = __version__
        if sobol_metadata:
            sobol_export["Gerado em UTC"] = sobol_metadata["generated_at_utc"]
            sobol_export["SHA256 sensitivity.py"] = sobol_metadata["source_sha256"]["sensitivity.py"]
        st.download_button(
            "Baixar dados Sobol em CSV",
            data=sobol_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
            file_name=f"sobol_{gwp_basis.lower()}_refcycle.csv",
            mime="text/csv", on_click="ignore",
        )
        st.download_button(
            "Baixar sensibilidade Sobol em PDF",
            data=build_analysis_pdf(
                "Sensibilidade Sobol",
                [(f"S1 e ST — {sobol_fluid}, {sobol_output_label}, N={selected_n}", sobol_detail_view),
                 (f"Estabilidade de ST — {sobol_fluid}, {sobol_output_label}", sobol_convergence_view)],
                notes=[
                    f"RefCycle {__version__}. Cenário de fonte fria a 45 °C. Base GWP100: {gwp_basis}. As faixas de entrada são as configuradas em refcycle.py.",
                    "± indica meia largura bootstrap de 95% do índice; é incerteza numérica, não incerteza física dos parâmetros.",
                    "ST−S1 indica interação agregada do parâmetro; para identificar pares específicos, é necessário calcular S2.",
                ],
            ),
            file_name=f"relatorio_sobol_{sobol_fluid}_{sobol_output}.pdf",
            mime="application/pdf", on_click="ignore",
        )
    else:
        st.info("Arquivo sobol_convergence_45C.csv não encontrado. Gere os dados pelo script de análise Sobol.")

with tab_lim:
    st.markdown(f"""
**Modelo:** ciclo simples, sem trocador interno, compressor com eficiência isentrópica
constante, cenário de perda **{loss_choice}**, R744 com pressão alta otimizada.

**Validação** (estado atual):
- Domanski et al. (2005): {val.VALIDATION_STATUS['domanski_2005']}.
- Makhnatch et al. (2017): {val.VALIDATION_STATUS['makhnatch_2017']}.
- Cabello et al. (2015): {val.VALIDATION_STATUS['cabello_2015']}.

**Hipóteses do TEWI:** horizonte de 100 anos; padrão AR4; carga inicial igual a 1 kg para todos;
vazamento anual inicial de 10%; vida útil de 10 anos; fator inicial da rede de 0,0461 kgCO₂/kWh
(média anual MCTI/SIN de 2025). Todos esses valores podem ser editados. A carga pode ser definida
por refrigerante. O GWP AR4 de R1234yf (4) é um valor legado listado pelo ASHRAE, não um valor
explicitamente tabelado no AR4 do IPCC. O cálculo exclui perdas na instalação e no descarte.

**Não é** uma ferramenta de projeto: não considera trocadores reais, deslizamento
de temperatura de misturas, segurança (inflamabilidade) nem custo do equipamento.
""")

    with st.expander("Equações e unidades"):
        st.markdown(r"""
**COP do ciclo:** `COP = q_evap / w_comp` (adimensional), com `q_evap` e `w_comp` em J/kg.

**COP elétrico:** `COP_el = COP × η_motor` (adimensional).

**Potência elétrica:** `P_el = (Q̇_cap / q_evap) × (w_comp / η_motor)` (W), com capacidade `Q̇_cap` em W.

**Energia anual:** `E_anual = P_el × horas_ano / 1000` (kWh/ano).

**TEWI:** `TEWI = m × L × n × GWP100 + E_anual × β × n` (kg CO₂ equivalente), onde `m` é a carga (kg), `L` o vazamento anual como fração, `n` a vida útil (anos) e `β` o fator da rede (kg CO₂/kWh). O modelo não inclui a parcela de fim de vida.

**Unidades mostradas:** temperatura °C; pressão kPa ou MPa; capacidade volumétrica kJ/m³; energia kWh; custo R$; TEWI kg CO₂eq. Razão de pressão e COP são adimensionais.
""")
    with st.expander("Referências bibliográficas e fontes de dados"):
        st.markdown("""
- Domanski, P. A., Yashar, D. e Kim, M. (2005). [Performance of a finned-tube evaporator optimized for different refrigerants and its effect on system efficiency](https://doi.org/10.1016/j.ijrefrig.2005.02.003).
- Makhnatch, P., Mota-Babiloni, A. e Khodabandeh, R. (2017). [Experimental study of R450A drop-in performance in an R134a small capacity refrigeration unit](https://doi.org/10.1016/j.ijrefrig.2017.08.010). São usados os 36 pontos de referência do R134a.
- Cabello, R. et al. (2015). [Experimental comparison between R152a and R134a working in a refrigeration facility equipped with a hermetic compressor](https://doi.org/10.1016/j.ijrefrig.2015.06.021). O arquivo distribuído contém os nove pontos R134a sem IHX da Tabela 3.
- GWP100: [IPCC AR4, capítulo 2](https://archive.ipcc.ch/publications_and_data/ar4/wg1/en/ch2s2-10-2.html) e [ASHRAE Handbook, capítulo 1](https://handbook.ashrae.org/handbooks/R26/IP/r26_ch01/R26_ch01_ip.aspx). R290 AR6 0,02: [Regulamento (UE) 2024/573, Anexo VI](https://climate.ec.europa.eu/areas-action/fluorinated-greenhouse-gases/climate-friendly-alternatives-f-gases/refrigeration_en).
- Equação TEWI: [AIRAH, Best Practice Guideline](https://airah.org.au/Common/Uploaded%20files/Archive/Resources/Best_Practice_Guideline/Best_Practice_Tewi_June2012.pdf). Fator médio do SIN: [MCTI/SIRENE](https://www.gov.br/mcti/pt-br/acompanhe-o-mcti/sirene/dados-e-ferramentas/fatores-de-emissao).

Os CSVs experimentais são transcrições atribuídas às publicações acima; a licença MIT cobre o código do RefCycle, não substitui as condições de reutilização dos dados dos artigos.
""")

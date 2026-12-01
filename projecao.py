"""Relatório: Projeção chegadas LH (visão do SOC que RECEBE)."""
import altair as alt
import pandas as pd
import streamlit as st

import common as cm
import ui
from ui import fmt_int, fmt_pct


@st.cache_data(ttl=1200, show_spinner="Lendo monitoring...")
def load_monitoring():
    df = cm.prepare(cm.load_monitoring(ui.client()))
    return df, pd.Timestamp.now(tz="America/Sao_Paulo")


@st.cache_data(ttl=3600, show_spinner="Lendo parâmetros (SPR / transit time)...")
def load_params():
    try:
        return cm.read_params(ui.client())
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=1200, show_spinner="Calculando projeção...")
def build(df, params):
    return cm.project(df, params)


def render():
    ui.hero("Projeção chegadas LH", "Carros e pacotes por hora e por cutoff — Central de Dados")

    df_base, loaded_at = load_monitoring()
    params = load_params()
    fallback = params.empty
    if fallback:
        params = cm.compute_params(df_base)  # 1ª execução, antes do job semanal rodar
    proj = build(df_base, params)

    tab_rec, tab_exp = st.tabs(["Recebimento (SOC que recebe)", "Expedição (em breve)"])

    with tab_exp:
        st.info("Visão do SOC que expede os carros: próxima etapa.")

    with tab_rec:
        if proj.empty:
            st.warning("Nenhum carro com horário de chegada projetado. Confira o monitoring.")
            return

        # ---- Filtros ---------------------------------------------------------
        destinos = sorted(proj["DESTINO_1"].dropna().unique())
        origens = sorted(proj["ORIGEM"].dropna().unique())
        agora = ui.now_sp()
        today_cutoff = (agora - pd.Timedelta(hours=cm.CUTOFF_HOUR)).date()
        cutoffs = sorted(proj["cutoff"].unique())
        default_idx = cutoffs.index(today_cutoff) if today_cutoff in cutoffs else len(cutoffs) - 1

        with st.container(border=True):
            st.markdown(ui.section("Filtros"), unsafe_allow_html=True)
            c = st.columns([2.2, 2, 1.4, 1.8, 1.5, 1.1])
            destino_sel = c[0].multiselect("Destino (SOC que recebe)", destinos, default=destinos[:1], key="f_destino")
            origem_sel = c[1].multiselect("Origem", origens, placeholder="Todas", key="f_origem")
            turno_sel = c[2].multiselect("Turno", ["T1", "T2", "T3"], placeholder="Todos", key="f_turno")
            status_sel = c[3].multiselect("Status", ["Carregado", "Aberto"], default=["Carregado", "Aberto"], key="f_status")
            cutoff_sel = c[4].selectbox(
                "Data cutoff", cutoffs, index=max(default_idx, 0),
                format_func=lambda d: d.strftime("%Y-%m-%d"), key="f_cutoff",
            )
            with c[5]:
                st.markdown('<div style="height:1.75rem"></div>', unsafe_allow_html=True)
                if st.button("Atualizar", type="primary", icon=":material/refresh:", key="f_refresh"):
                    st.cache_data.clear()
                    st.rerun()

            info = f"Monitoring lido em {loaded_at:%d/%m %H:%M} (cache de 20 min)"
            if fallback:
                info += " · Planilha db_index_monitoring vazia: parâmetros calculados na hora. Rode o job semanal."
            else:
                info += f" · Parâmetros atualizados em {params['atualizado_em'].dropna().iloc[0]}"
            st.caption(info)

        base = proj
        if destino_sel:
            base = base[base["DESTINO_1"].isin(destino_sel)]
        if origem_sel:
            base = base[base["ORIGEM"].isin(origem_sel)]
        if turno_sel:
            base = base[base["turno"].isin(turno_sel)]
        d = base[(base["cutoff"] == cutoff_sel) & (base["status"].isin(status_sel))]

        titulo = ", ".join(destino_sel) if destino_sel else "Todos os destinos"

        # ---- Resumo D-1 / D / D+1 --------------------------------------------
        dias = [cutoff_sel + pd.Timedelta(days=i) for i in (-1, 0, 1)]
        rows_p, rows_c = [], []
        for dia in dias:
            x = base[base["cutoff"] == dia]
            rows_p.append({
                "Cutoff": dia.strftime("%Y-%m-%d"),
                "Total previsto": fmt_int(x["pacotes"].sum()),
                "Carregado": fmt_int(x.loc[x["carregado"], "pacotes"].sum()),
                "Aberto": fmt_int(x.loc[~x["carregado"], "pacotes"].sum()),
            })
            rows_c.append({
                "Cutoff": dia.strftime("%Y-%m-%d"),
                "Carros previstos": fmt_int(len(x)),
                "Carregado": fmt_int(x["carregado"].sum()),
                "Aberto": fmt_int((~x["carregado"]).sum()),
            })

        with st.container(border=True):
            st.markdown(ui.section(f"{titulo} · INBOUND", f"Cutoff {cutoff_sel:%Y-%m-%d}"), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            with c1:
                st.markdown('<div class="sub">Pacotes</div>', unsafe_allow_html=True)
                st.markdown(ui.html_table(pd.DataFrame(rows_p), hl={"Total previsto"}, rowhead=True), unsafe_allow_html=True)
            with c2:
                st.markdown('<div class="sub">Carros</div>', unsafe_allow_html=True)
                st.markdown(ui.html_table(pd.DataFrame(rows_c), hl={"Carros previstos"}, rowhead=True), unsafe_allow_html=True)

        # ---- Hora a hora -------------------------------------------------------
        h = (
            d.groupby("hora")
            .agg(pacotes=("pacotes", "sum"), carros=("pacotes", "size"))
            .reindex(cm.HOURS_ORDER, fill_value=0)
        )
        total_pac = h["pacotes"].sum()
        tabela = pd.DataFrame(
            {
                "Pacotes": [fmt_int(v) for v in h["pacotes"]],
                "Share": [fmt_pct(v / total_pac) if total_pac else "0,00%" for v in h["pacotes"]],
                "Carros": [fmt_int(v) for v in h["carros"]],
            },
            index=[str(i) for i in h.index],
        ).T
        tabela = tabela.reset_index().rename(columns={"index": "Hora"})
        peak_col = str(int(h["pacotes"].idxmax())) if total_pac else None

        with st.container(border=True):
            st.markdown(
                ui.section("Hora a hora (chegada projetada)", f"{fmt_int(total_pac)} pacotes · {fmt_int(h['carros'].sum())} carros"),
                unsafe_allow_html=True,
            )
            st.markdown(ui.html_table(tabela, hl={"Hora"}, rowhead=True, peak_col=peak_col), unsafe_allow_html=True)

            chart_df = h.reset_index()
            chart_df["hora"] = chart_df["hora"].astype(str)
            chart = (
                alt.Chart(chart_df)
                .mark_bar(color="#D9582B", cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("hora:N", sort=[str(i) for i in cm.HOURS_ORDER], title="Hora", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("pacotes:Q", title="Pacotes"),
                    tooltip=["hora", "pacotes", "carros"],
                )
                .properties(height=250)
                .configure_view(strokeWidth=0)
                .configure_axis(labelColor="#6F7A8E", titleColor="#6F7A8E", gridColor="#E3E7EE", domainColor="#DDE2EA")
            )
            st.altair_chart(chart, width="stretch")

        # ---- Resumo por turno --------------------------------------------------
        t = (
            d.groupby("turno")
            .agg(qtde=("pacotes", "size"), pacotes=("pacotes", "sum"))
            .reindex(["T1", "T2", "T3"], fill_value=0)
        )
        t_view = pd.DataFrame({
            "Turno": t.index,
            "QTDE": [fmt_int(v) for v in t["qtde"]],
            "Pacotes": [fmt_int(v) for v in t["pacotes"]],
        })
        with st.container(border=True):
            st.markdown(ui.section("Por turno de chegada"), unsafe_allow_html=True)
            tc, _ = st.columns([1, 2])
            with tc:
                st.markdown(ui.html_table(t_view, hl={"Turno"}, rowhead=True), unsafe_allow_html=True)

        # ---- Detalhe -----------------------------------------------------------
        with st.expander("Detalhe dos carros"):
            cols = [
                "Solicitacao", "LH_TRIP", "ORIGEM", "DESTINO_1", "status", "pacotes", "origem_pacotes",
                "chegada", "fonte_chegada", "turno", "cutoff",
            ]
            det = d[cols].sort_values("chegada")
            st.dataframe(det, hide_index=True, width="stretch")
            st.download_button(
                "Baixar CSV", det.to_csv(index=False).encode("utf-8-sig"),
                "projecao_chegadas.csv", "text/csv", type="primary", icon=":material/download:",
            )

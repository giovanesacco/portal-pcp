"""Relatório: Monitoring LH (recebimento e expedição)."""
import altair as alt
import pandas as pd
import streamlit as st

import common as cm
import ui
from ui import fmt_int, fmt_pct

# Configuração de cada visão: a lógica é a mesma, invertida.
MODOS = {
    "rec": dict(
        p="r",
        principal="DESTINO_1", principal_lbl="Destino (SOC que recebe)",
        outro="ORIGEM", outro_lbl="Origem",
        tcol="chegada", fonte="fonte_chegada", sufixo="INBOUND",
        hora_titulo="Hora a hora (chegada projetada)", turno_titulo="Por turno de chegada",
        turno_lbl="Turno de chegada",
    ),
    "exp": dict(
        p="e",
        principal="ORIGEM", principal_lbl="Origem (SOC que expede)",
        outro="DESTINO_1", outro_lbl="Destino",
        tcol="saida", fonte="fonte_saida", sufixo="OUTBOUND",
        hora_titulo="Hora a hora (saída: CPT realizado ou planejado)", turno_titulo="Por turno de saída",
        turno_lbl="Turno de saída",
    ),
}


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


@st.cache_data(ttl=1200, show_spinner="Calculando projeção de chegadas...")
def build_rec(df, params):
    return cm.project(df, params)


@st.cache_data(ttl=1200, show_spinner="Calculando projeção de saídas...")
def build_exp(df, params):
    return cm.project_exp(df, params)


def render():
    ui.hero("Monitoring LH", "Carros e pacotes por hora e por cutoff — Central de Dados")

    df_base, loaded_at = load_monitoring()
    params = load_params()
    fallback = params.empty
    if fallback:
        params = cm.compute_params(df_base)  # 1ª execução, antes do job semanal rodar

    tab_rec, tab_exp = st.tabs(["Recebimento (SOC que recebe)", "Expedição (SOC que expede)"])
    with tab_rec:
        _view(build_rec(df_base, params), MODOS["rec"], loaded_at, params, fallback)
    with tab_exp:
        _view(build_exp(df_base, params), MODOS["exp"], loaded_at, params, fallback)


def _view(proj, m, loaded_at, params, fallback):
    p, tcol = m["p"], m["tcol"]

    if proj.empty:
        st.warning("Nenhum carro com horário definido. Confira o monitoring.")
        return

    # ---- Filtros ---------------------------------------------------------------
    principais = sorted(proj[m["principal"]].dropna().unique())
    outros = sorted(proj[m["outro"]].dropna().unique())
    agora = ui.now_sp()
    today_cutoff = (agora - pd.Timedelta(hours=cm.CUTOFF_HOUR)).date()
    cutoffs = sorted(proj["cutoff"].unique())
    default_idx = cutoffs.index(today_cutoff) if today_cutoff in cutoffs else len(cutoffs) - 1

    with st.container(border=True):
        st.markdown(ui.section("Filtros"), unsafe_allow_html=True)
        c = st.columns([2.2, 2, 1.4, 1.8, 1.5, 1.1])
        sel_principal = c[0].multiselect(m["principal_lbl"], principais, default=principais[:1], key=f"{p}_principal")
        sel_outro = c[1].multiselect(m["outro_lbl"], outros, placeholder="Todos", key=f"{p}_outro")
        sel_turno = c[2].multiselect("Turno", ["T1", "T2", "T3"], placeholder="Todos", key=f"{p}_turno")
        sel_status = c[3].multiselect("Status", ["Carregado", "Aberto"], default=["Carregado", "Aberto"], key=f"{p}_status")
        cutoff_sel = c[4].selectbox(
            "Data cutoff", cutoffs, index=max(default_idx, 0),
            format_func=lambda d: d.strftime("%Y-%m-%d"), key=f"{p}_cutoff",
        )
        with c[5]:
            st.markdown('<div style="height:1.75rem"></div>', unsafe_allow_html=True)
            if st.button("Atualizar", type="primary", icon=":material/refresh:", key=f"{p}_refresh"):
                st.cache_data.clear()
                st.rerun()

        info = f"Monitoring lido em {loaded_at:%d/%m %H:%M} (cache de 20 min)"
        if fallback:
            info += " · Planilha db_index_monitoring vazia: parâmetros calculados na hora. Rode o job semanal."
        else:
            info += f" · Parâmetros atualizados em {params['atualizado_em'].dropna().iloc[0]}"
        st.caption(info)

    base = proj
    if sel_principal:
        base = base[base[m["principal"]].isin(sel_principal)]
    if sel_outro:
        base = base[base[m["outro"]].isin(sel_outro)]
    if sel_turno:
        base = base[base["turno"].isin(sel_turno)]
    d = base[(base["cutoff"] == cutoff_sel) & (base["status"].isin(sel_status))]

    titulo = ", ".join(sel_principal) if sel_principal else "Todos os SOCs"

    # ---- Resumo D-1 / D / D+1 ----------------------------------------------------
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
        st.markdown(ui.section(f"{titulo} · {m['sufixo']}", f"Cutoff {cutoff_sel:%Y-%m-%d}"), unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown('<div class="sub">Pacotes</div>', unsafe_allow_html=True)
            st.markdown(ui.html_table(pd.DataFrame(rows_p), hl={"Total previsto"}, rowhead=True), unsafe_allow_html=True)
        with c2:
            st.markdown('<div class="sub">Carros</div>', unsafe_allow_html=True)
            st.markdown(ui.html_table(pd.DataFrame(rows_c), hl={"Carros previstos"}, rowhead=True), unsafe_allow_html=True)

    # ---- Hora a hora ---------------------------------------------------------------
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
            ui.section(m["hora_titulo"], f"{fmt_int(total_pac)} pacotes · {fmt_int(h['carros'].sum())} carros"),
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

    # ---- Resumo por turno ------------------------------------------------------------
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
        st.markdown(ui.section(m["turno_titulo"]), unsafe_allow_html=True)
        tc, _ = st.columns([1, 2])
        with tc:
            st.markdown(ui.html_table(t_view, hl={"Turno"}, rowhead=True), unsafe_allow_html=True)

    # ---- Detalhe -----------------------------------------------------------------------
    with st.expander("Detalhe dos carros"):
        cols = [
            "Solicitacao", "LH_TRIP", "ORIGEM", "DESTINO_1", "status", "pacotes", "origem_pacotes",
            tcol, m["fonte"], "turno", "cutoff",
        ]
        det = d[cols].sort_values(tcol)
        st.dataframe(det, hide_index=True, width="stretch")
        st.download_button(
            "Baixar CSV", det.to_csv(index=False).encode("utf-8-sig"),
            f"monitoring_lh_{p}.csv", "text/csv", type="primary", icon=":material/download:", key=f"{p}_csv",
        )

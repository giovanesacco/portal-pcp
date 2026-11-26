import altair as alt
import pandas as pd
import streamlit as st

import common as cm

st.set_page_config(page_title="Portal PCP", page_icon="🚚", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.5rem;}
    h1, h2, h3 {color: #17375E;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# DADOS (cache de 20 min = mesmo ciclo de atualização do monitoring)
# ----------------------------------------------------------------------------
@st.cache_resource
def client():
    return cm.get_client(dict(st.secrets["gcp_service_account"]))


@st.cache_data(ttl=1200, show_spinner="Lendo monitoring...")
def load_monitoring():
    df = cm.prepare(cm.load_monitoring(client()))
    return df, pd.Timestamp.now(tz="America/Sao_Paulo")


@st.cache_data(ttl=3600, show_spinner="Lendo parâmetros (SPR / transit time)...")
def load_params():
    try:
        p = cm.read_params(client())
    except Exception:
        p = pd.DataFrame()
    return p


@st.cache_data(ttl=1200, show_spinner="Calculando projeção...")
def build(df, params):
    return cm.project(df, params)


def fmt_int(x):
    return f"{x:,.0f}".replace(",", ".")


def fmt_pct(x):
    return f"{x:.2%}".replace(".", ",")


df_base, loaded_at = load_monitoring()
params = load_params()
params_fallback = params.empty
if params_fallback:
    params = cm.compute_params(df_base)  # 1ª execução, antes do job semanal rodar

proj = build(df_base, params)

# ----------------------------------------------------------------------------
# SIDEBAR - FILTROS
# ----------------------------------------------------------------------------
st.sidebar.header("Filtros")

if st.sidebar.button("🔄 Atualizar agora"):
    st.cache_data.clear()
    st.rerun()

destinos = sorted(proj["DESTINO_1"].dropna().unique())
destino_sel = st.sidebar.multiselect("Destino (SOC que recebe)", destinos, default=destinos[:1])

origens = sorted(proj["ORIGEM"].dropna().unique())
origem_sel = st.sidebar.multiselect("Origem", origens, placeholder="Todas")

turno_sel = st.sidebar.multiselect("Turno de chegada", ["T1", "T2", "T3"], placeholder="Todos")
status_sel = st.sidebar.multiselect("Status", ["Carregado", "Aberto"], default=["Carregado", "Aberto"])

today_cutoff = (pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None) - pd.Timedelta(hours=cm.CUTOFF_HOUR)).date()
cutoffs = sorted(proj["cutoff"].unique())
default_idx = cutoffs.index(today_cutoff) if today_cutoff in cutoffs else len(cutoffs) - 1
cutoff_sel = st.sidebar.selectbox("Data cutoff", cutoffs, index=max(default_idx, 0), format_func=lambda d: d.strftime("%Y-%m-%d"))

st.sidebar.caption(f"Monitoring lido em {loaded_at:%d/%m %H:%M} (cache de 20 min)")
if params_fallback:
    st.sidebar.warning("Planilha db_index_monitoring vazia: parâmetros calculados na hora. Rode o job semanal.")
else:
    st.sidebar.caption(f"Parâmetros atualizados em {params['atualizado_em'].dropna().iloc[0]}")

# Filtro base (sem cutoff e sem status) -> usado no resumo por cutoff
base = proj
if destino_sel:
    base = base[base["DESTINO_1"].isin(destino_sel)]
if origem_sel:
    base = base[base["ORIGEM"].isin(origem_sel)]
if turno_sel:
    base = base[base["turno"].isin(turno_sel)]

# Filtro completo -> usado nas visões por hora e por turno
d = base[(base["cutoff"] == cutoff_sel) & (base["status"].isin(status_sel))]

# ----------------------------------------------------------------------------
# ABAS
# ----------------------------------------------------------------------------
st.title("Portal PCP")
tab1, tab2 = st.tabs(["📥 Projeção de chegadas (recebimento)", "📤 Expedição (em breve)"])

with tab2:
    st.info("Visão do SOC que expede os carros: próxima etapa.")

with tab1:
    titulo = ", ".join(destino_sel) if destino_sel else "Todos os destinos"
    st.subheader(f"{titulo} | INBOUND | Cutoff {cutoff_sel:%Y-%m-%d}")

    # ---- Resumo D-1 / D / D+1 ------------------------------------------------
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
    c1, c2 = st.columns(2)
    c1.markdown("**Pacotes**")
    c1.dataframe(pd.DataFrame(rows_p), hide_index=True, use_container_width=True)
    c2.markdown("**Carros**")
    c2.dataframe(pd.DataFrame(rows_c), hide_index=True, use_container_width=True)

    # ---- Hora a hora -----------------------------------------------------------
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
    st.markdown(f"**Hora a hora (chegada projetada)**: {fmt_int(total_pac)} pacotes | {fmt_int(h['carros'].sum())} carros")
    st.dataframe(tabela, use_container_width=True)

    chart_df = h.reset_index()
    chart_df["hora"] = chart_df["hora"].astype(str)
    chart = (
        alt.Chart(chart_df)
        .mark_bar(color="#FF6A00")
        .encode(
            x=alt.X("hora:N", sort=[str(i) for i in cm.HOURS_ORDER], title="Hora"),
            y=alt.Y("pacotes:Q", title="Pacotes"),
            tooltip=["hora", "pacotes", "carros"],
        )
        .properties(height=260)
    )
    st.altair_chart(chart, use_container_width=True)

    # ---- Resumo por turno ------------------------------------------------------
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
    st.markdown("**Por turno de chegada**")
    st.dataframe(t_view, hide_index=True, use_container_width=False)

    # ---- Detalhe ---------------------------------------------------------------
    with st.expander("Detalhe dos carros"):
        cols = [
            "Solicitacao", "LH_TRIP", "ORIGEM", "DESTINO_1", "status", "pacotes", "origem_pacotes",
            "chegada", "fonte_chegada", "turno", "cutoff",
        ]
        det = d[cols].sort_values("chegada")
        st.dataframe(det, hide_index=True, use_container_width=True)
        st.download_button("Baixar CSV", det.to_csv(index=False).encode("utf-8-sig"), "projecao_chegadas.csv", "text/csv")

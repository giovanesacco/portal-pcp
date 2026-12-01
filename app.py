import html

import altair as alt
import pandas as pd
import streamlit as st

import common as cm

st.set_page_config(page_title="Portal PCP", page_icon="🚚", layout="wide")

# ----------------------------------------------------------------------------
# VISUAL (claro, azul-marinho + laranja)
# ----------------------------------------------------------------------------
CSS = """
<style>
:root{--navy:#0F1B3D;--orange:#F04E23;--ink:#1B2A49;--muted:#6B7690;--line:#E6EAF2;--bg:#F4F6FB;}
.stApp{background:var(--bg);}
header[data-testid="stHeader"]{background:transparent;}
.block-container{padding-top:2.4rem;max-width:1500px;}
section[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--line);}
section[data-testid="stSidebar"] h2{color:var(--navy);font-size:1.05rem;text-transform:uppercase;letter-spacing:.06em;}

/* faixa do topo */
.hero{background:linear-gradient(120deg,#0F1B3D 0%,#16295A 62%,#3B2C52 100%);border-radius:16px;
 padding:20px 28px;display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;}
.hero-left{display:flex;align-items:center;gap:16px;}
.hero-logo{width:52px;height:52px;border-radius:14px;background:#fff;color:var(--orange);font-weight:800;
 font-size:19px;display:flex;align-items:center;justify-content:center;}
.hero-title{color:#fff;font-size:1.6rem;font-weight:800;line-height:1.1;}
.hero-sub{color:#C9D3EC;font-size:.92rem;margin-top:3px;}
.hero-pill{color:#fff;border:1px solid rgba(255,255,255,.35);background:rgba(255,255,255,.12);
 border-radius:999px;padding:8px 18px;font-weight:600;white-space:nowrap;}

/* abas */
button[data-baseweb="tab"]{padding:12px 18px;}
button[data-baseweb="tab"] p{color:var(--muted)!important;font-weight:700;letter-spacing:.05em;
 text-transform:uppercase;font-size:.85rem;}
button[data-baseweb="tab"][aria-selected="true"] p{color:var(--orange)!important;}
div[data-baseweb="tab-highlight"]{background-color:var(--orange)!important;}
div[data-baseweb="tab-border"]{background-color:var(--line)!important;}

/* cartões */
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border:1px solid var(--line)!important;
 border-radius:14px!important;box-shadow:0 2px 10px rgba(20,35,80,.06);}
.sec{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--ink);font-size:1.02rem;margin:2px 0 10px;}
.sec:before{content:"";width:4px;height:18px;border-radius:2px;background:var(--orange);}
.sec small{margin-left:auto;color:var(--muted);font-weight:600;font-size:.82rem;}
.sub{color:var(--muted);font-size:.78rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;margin:4px 0 6px;}

/* botões */
.stButton>button,.stDownloadButton>button{background:var(--orange);color:#fff;border:0;border-radius:10px;font-weight:700;}
.stButton>button:hover,.stDownloadButton>button:hover{background:#D63F17;color:#fff;border:0;}

/* tabelas */
.tbl-wrap{overflow-x:auto;border-radius:12px;border:1px solid var(--line);}
table.pcp{width:100%;border-collapse:collapse;font-size:.9rem;background:#fff;}
table.pcp th{background:var(--navy);color:#fff;padding:9px 14px;text-align:center;font-weight:600;white-space:nowrap;}
table.pcp th.hl{background:var(--orange);}
table.pcp td{padding:8px 14px;text-align:center;border-top:1px solid var(--line);color:var(--ink);white-space:nowrap;}
table.pcp tr:nth-child(even) td{background:#FAFBFE;}
table.pcp td.rowh{font-weight:700;text-align:left;background:#EAF1FB!important;color:var(--navy);}
table.pcp td.peak{background:#FFEBE3!important;color:#B93511;font-weight:700;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def html_table(df, hl=(), rowhead=False, peak_col=None):
    cols = list(df.columns)
    head = "".join(
        f'<th class="{"hl" if c in hl else ""}">{html.escape(str(c))}</th>' for c in cols
    )
    body = ""
    for _, r in df.iterrows():
        tds = ""
        for j, c in enumerate(cols):
            cls = []
            if rowhead and j == 0:
                cls.append("rowh")
            if peak_col is not None and c == peak_col and not (rowhead and j == 0):
                cls.append("peak")
            tds += f'<td class="{" ".join(cls)}">{html.escape(str(r[c]))}</td>'
        body += f"<tr>{tds}</tr>"
    return f'<div class="tbl-wrap"><table class="pcp"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def section(title, right=""):
    r = f"<small>{html.escape(right)}</small>" if right else ""
    return f'<div class="sec">{html.escape(title)}{r}</div>'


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

agora = pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None)
today_cutoff = (agora - pd.Timedelta(hours=cm.CUTOFF_HOUR)).date()
cutoffs = sorted(proj["cutoff"].unique())
default_idx = cutoffs.index(today_cutoff) if today_cutoff in cutoffs else len(cutoffs) - 1
cutoff_sel = st.sidebar.selectbox(
    "Data cutoff", cutoffs, index=max(default_idx, 0), format_func=lambda d: d.strftime("%Y-%m-%d")
)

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
# TOPO
# ----------------------------------------------------------------------------
dias_sem = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
hoje_txt = "Hoje · " + dias_sem[agora.weekday()] + ", " + agora.strftime("%d/%m/%Y")
st.markdown(
    '<div class="hero"><div class="hero-left"><div class="hero-logo">PCP</div><div>'
    '<div class="hero-title">Portal PCP</div>'
    '<div class="hero-sub">Projeção de chegadas e pacotes — Central de Dados</div>'
    '</div></div><div class="hero-pill">' + hoje_txt + "</div></div>",
    unsafe_allow_html=True,
)

tab1, tab2 = st.tabs(["📥 Projeção de chegadas (recebimento)", "📤 Expedição (em breve)"])

with tab2:
    st.info("Visão do SOC que expede os carros: próxima etapa.")

with tab1:
    titulo = ", ".join(destino_sel) if destino_sel else "Todos os destinos"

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

    with st.container(border=True):
        st.markdown(section(f"{titulo} · INBOUND", f"Cutoff {cutoff_sel:%Y-%m-%d}"), unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown('<div class="sub">Pacotes</div>', unsafe_allow_html=True)
            st.markdown(html_table(pd.DataFrame(rows_p), hl={"Total previsto"}, rowhead=True), unsafe_allow_html=True)
        with c2:
            st.markdown('<div class="sub">Carros</div>', unsafe_allow_html=True)
            st.markdown(html_table(pd.DataFrame(rows_c), hl={"Carros previstos"}, rowhead=True), unsafe_allow_html=True)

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
    tabela = tabela.reset_index().rename(columns={"index": "Hora"})
    peak_col = str(int(h["pacotes"].idxmax())) if total_pac else None

    with st.container(border=True):
        st.markdown(
            section(
                "Hora a hora (chegada projetada)",
                f"{fmt_int(total_pac)} pacotes · {fmt_int(h['carros'].sum())} carros",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(html_table(tabela, hl={"Hora"}, rowhead=True, peak_col=peak_col), unsafe_allow_html=True)

        chart_df = h.reset_index()
        chart_df["hora"] = chart_df["hora"].astype(str)
        chart = (
            alt.Chart(chart_df)
            .mark_bar(color="#F04E23", cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("hora:N", sort=[str(i) for i in cm.HOURS_ORDER], title="Hora", axis=alt.Axis(labelAngle=0)),
                y=alt.Y("pacotes:Q", title="Pacotes"),
                tooltip=["hora", "pacotes", "carros"],
            )
            .properties(height=260)
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor="#6B7690", titleColor="#6B7690", gridColor="#E6EAF2", domainColor="#E6EAF2")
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

    with st.container(border=True):
        st.markdown(section("Por turno de chegada"), unsafe_allow_html=True)
        tc, _ = st.columns([1, 2])
        with tc:
            st.markdown(html_table(t_view, hl={"Turno"}, rowhead=True), unsafe_allow_html=True)

    # ---- Detalhe ---------------------------------------------------------------
    with st.expander("Detalhe dos carros"):
        cols = [
            "Solicitacao", "LH_TRIP", "ORIGEM", "DESTINO_1", "status", "pacotes", "origem_pacotes",
            "chegada", "fonte_chegada", "turno", "cutoff",
        ]
        det = d[cols].sort_values("chegada")
        st.dataframe(det, hide_index=True, use_container_width=True)
        st.download_button("Baixar CSV", det.to_csv(index=False).encode("utf-8-sig"), "projecao_chegadas.csv", "text/csv")

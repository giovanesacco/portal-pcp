"""Visual e componentes compartilhados do Portal PCP."""
import html

import pandas as pd
import streamlit as st

import common as cm

DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


@st.cache_resource
def client():
    return cm.get_client(dict(st.secrets["gcp_service_account"]))


def now_sp():
    return pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None)


def fmt_int(x):
    return f"{x:,.0f}".replace(",", ".")


def fmt_pct(x):
    return f"{x:.2%}".replace(".", ",")


# ----------------------------------------------------------------------------
# CSS
# ----------------------------------------------------------------------------
_BASE = """
<style>
:root{--navy:#1E2A44;--orange:#D9582B;--ink:#243049;--muted:#6F7A8E;--line:#DDE2EA;--bg:#EDF0F5;}
.stApp{background:var(--bg);}
header[data-testid="stHeader"]{background:transparent;}
.block-container{padding-top:2rem;max-width:1500px;}

/* faixa do topo */
.hero{background:linear-gradient(120deg,#1B2640 0%,#243252 65%,#33304A 100%);border-radius:10px;
 padding:18px 26px;display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;}
.hero-left{display:flex;align-items:center;gap:15px;}
.hero-logo{width:46px;height:46px;border-radius:10px;background:#fff;color:var(--orange);font-weight:800;
 font-size:17px;display:flex;align-items:center;justify-content:center;}
.hero-title{color:#fff;font-size:1.45rem;font-weight:700;line-height:1.15;}
.hero-sub{color:#BAC4DA;font-size:.88rem;margin-top:3px;}
.hero-pill{color:#fff;border:1px solid rgba(255,255,255,.28);background:rgba(255,255,255,.08);
 border-radius:999px;padding:7px 16px;font-weight:600;font-size:.9rem;white-space:nowrap;}

/* abas internas */
button[data-baseweb="tab"]{padding:11px 16px;}
button[data-baseweb="tab"] p{color:var(--muted)!important;font-weight:700;letter-spacing:.04em;
 text-transform:uppercase;font-size:.8rem;}
button[data-baseweb="tab"][aria-selected="true"] p{color:var(--orange)!important;}
div[data-baseweb="tab-highlight"]{background-color:var(--orange)!important;}
div[data-baseweb="tab-border"]{background-color:var(--line)!important;}

/* cartões */
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border:1px solid var(--line)!important;
 border-radius:10px!important;box-shadow:0 1px 4px rgba(25,35,60,.06);}
.sec{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--ink);font-size:.98rem;margin:2px 0 10px;}
.sec:before{content:"";width:4px;height:17px;border-radius:2px;background:var(--orange);}
.sec small{margin-left:auto;color:var(--muted);font-weight:600;font-size:.8rem;}
.sub{color:var(--muted);font-size:.74rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;margin:4px 0 6px;}
.intro{color:var(--muted);margin:2px 0 14px;font-size:.95rem;}
[data-testid="stMain"] h4{color:var(--navy);font-weight:700;margin-bottom:.2rem;}

/* selos (Home) */
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.7rem;font-weight:700;letter-spacing:.03em;}
.badge.ok{background:#DCEBE1;color:#25683F;}
.badge.wip{background:#F4E1D7;color:#A8431F;}
.badge.soon{background:#E3E7EE;color:#5A6579;}
.home-desc{color:var(--muted);font-size:.88rem;min-height:2.6rem;margin:2px 0 8px;}

/* botões da área principal */
[data-testid="stMain"] button[data-testid="stBaseButton-primary"],
[data-testid="stMain"] button[kind="primary"]{background:var(--orange);color:#fff;border:0;border-radius:8px;font-weight:700;}
[data-testid="stMain"] button[data-testid="stBaseButton-primary"]:hover,
[data-testid="stMain"] button[kind="primary"]:hover{background:#BF4A21;color:#fff;border:0;}
[data-testid="stMain"] button[data-testid="stBaseButton-secondary"],
[data-testid="stMain"] button[kind="secondary"]{background:#fff;color:var(--ink);border:1px solid var(--line);border-radius:8px;font-weight:600;}
[data-testid="stMain"] button[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stMain"] button[kind="secondary"]:hover{border-color:var(--orange);color:var(--orange);}

/* tabelas */
.tbl-wrap{overflow-x:auto;border-radius:8px;border:1px solid var(--line);}
table.pcp{width:100%;border-collapse:collapse;font-size:.88rem;background:#fff;}
table.pcp th{background:var(--navy);color:#fff;padding:8px 13px;text-align:center;font-weight:600;white-space:nowrap;}
table.pcp th.hl{background:var(--orange);}
table.pcp td{padding:7px 13px;text-align:center;border-top:1px solid var(--line);color:var(--ink);white-space:nowrap;}
table.pcp tr:nth-child(even) td{background:#F8F9FC;}
table.pcp td.rowh{font-weight:700;text-align:left;background:#E6ECF5!important;color:var(--navy);}
table.pcp td.peak{background:#F6E4DB!important;color:#A8431F;font-weight:700;}

/* DW: painéis por BPO */
.dwp{background:#fff;border:1px solid var(--line);border-top:3px solid #3A4A6E;border-radius:10px;
 box-shadow:0 1px 4px rgba(25,35,60,.06);overflow:hidden;margin-bottom:14px;}
.dwp.total{border-top-color:var(--orange);}
.dwp-h{display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border-bottom:1px solid var(--line);}
.dwp-h b{color:var(--navy);font-size:.95rem;}
.dwp-h span{color:var(--muted);font-size:.7rem;}
.dwp.total .dwp-h{background:var(--navy);border-bottom-color:var(--navy);}
.dwp.total .dwp-h b,.dwp.total .dwp-h span{color:#fff;}
.dwp-k{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;padding:10px;}
.dwp-k div{background:#F6F8FB;border:1px solid #E6EAF1;border-radius:8px;padding:7px 4px;text-align:center;}
.dwp-k small{display:block;font-size:.6rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);margin-bottom:3px;}
.dwp-k strong{font-size:1.05rem;color:var(--navy);font-variant-numeric:tabular-nums;}
.dwp-t{max-height:280px;overflow:auto;margin:0 10px 10px;border:1px solid #E6EAF1;border-radius:8px;}
.dwp-t table{width:100%;border-collapse:collapse;font-size:.78rem;white-space:nowrap;}
.dwp-t th{position:sticky;top:0;background:#EEF1F6;color:#4A5568;font-size:.64rem;font-weight:700;
 letter-spacing:.05em;text-transform:uppercase;padding:7px 6px;text-align:center;box-shadow:inset 0 -1px 0 #DDE2EA;}
.dwp-t td{padding:7px 6px;text-align:center;border-bottom:1px solid #EDF0F5;color:var(--ink);font-variant-numeric:tabular-nums;}
.dwp-t th:first-child,.dwp-t td:first-child{text-align:left;padding-left:9px;}
.dwp-t tbody tr:nth-child(even) td{background:#FAFBFD;}
.dwp-t tfoot td{position:sticky;bottom:0;background:#EEF1F6;font-weight:700;color:var(--navy);border-top:2px solid #DDE2EA;border-bottom:0;}
.dwp-empty{color:#8793A3;height:60px;text-align:center!important;white-space:normal;}
.t-ok{color:#25683F;font-weight:700;}
.t-warn{color:#A8670F;font-weight:700;}
.t-bad{color:#B3261E;font-weight:700;}
.t-neu{color:#8793A3;}

/* DW: KPIs e tabela por dia */
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:12px;}
.kpi{background:#fff;border:1px solid var(--line);border-top:3px solid #9AA6BF;border-radius:10px;padding:12px 14px;box-shadow:0 1px 4px rgba(25,35,60,.06);}
.kpi span{display:block;font-size:.66rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);}
.kpi strong{display:block;margin-top:3px;font-size:1.7rem;font-weight:700;color:var(--navy);font-variant-numeric:tabular-nums;}
.kpi.ac{border-top-color:var(--orange);} .kpi.ac strong{color:var(--orange);}
.kpi.nv{border-top-color:#3A4A6E;} .kpi.az{border-top-color:#3D6BA8;}
@media (max-width:800px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.pv-wrap{overflow:auto;max-height:66vh;background:#fff;border:1px solid var(--line);border-radius:8px;}
table.pv{width:100%;border-collapse:separate;border-spacing:0;font-size:.82rem;}
.pv th,.pv td{padding:7px 12px;border-bottom:1px solid #EDF0F5;white-space:nowrap;}
.pv thead th{position:sticky;top:0;z-index:3;background:var(--navy);color:#fff;text-align:right;font-weight:600;min-width:88px;}
.pv thead th .sem{display:block;font-size:.62rem;font-weight:500;letter-spacing:.06em;text-transform:uppercase;color:#9FB0CF;}
.pv thead th.nm{left:0;z-index:5;text-align:left;min-width:240px;vertical-align:middle;}
.pv thead th.tt{color:#F4C9BB;vertical-align:middle;}
.pv td.nm{position:sticky;left:0;z-index:2;text-align:left;min-width:240px;background:inherit;border-right:1px solid var(--line);}
.pv td.n,.pv td.tt{text-align:right;font-variant-numeric:tabular-nums;}
.pv td.tt{font-weight:700;background:#F6F8FB;}
.pv tr.g{background:#E8EEF7;font-weight:700;color:var(--navy);}
.pv tr.g td.tt{background:#DCE5F2;}
.pv tr.g small{margin-left:8px;font-weight:500;font-size:.68rem;color:#6B7C97;}
.pv tr.e{background:#fff;}
.pv tr.e td.nm{padding-left:30px;color:#475569;font-weight:400;}
.pv tfoot td{position:sticky;bottom:0;z-index:2;background:var(--navy);color:#fff;font-weight:700;border-bottom:0;text-align:right;}
.pv tfoot td.nm{left:0;z-index:4;text-align:left;}
.pv tfoot td.tt{color:#F4C9BB;background:var(--navy);}

/* menu lateral */
section[data-testid="stSidebar"]{background:#1E2A44;border-right:0;
 width:__W__px!important;min-width:__W__px!important;max-width:__W__px!important;}
section[data-testid="stSidebar"]>div{width:__W__px!important;}
[data-testid="stSidebarCollapseButton"],[data-testid="stSidebarCollapsedControl"]{display:none!important;}
[data-testid="stSidebarUserContent"]{padding:1rem __PAD__rem 1rem!important;}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.3rem;}
section[data-testid="stSidebar"] button{width:100%;justify-content:__JUST__!important;text-align:__ALIGN__!important;background:transparent;border:0;
 border-left:3px solid transparent;border-radius:8px;color:#C5CDDC;padding:.6rem .75rem;font-weight:500;box-shadow:none;}
section[data-testid="stSidebar"] button *{color:inherit!important;}
section[data-testid="stSidebar"] button>div{display:flex!important;align-items:center;justify-content:__JUST__!important;width:100%!important;gap:.65rem;}
section[data-testid="stSidebar"] button [data-testid="stMarkdownContainer"],section[data-testid="stSidebar"] button p{text-align:__ALIGN__!important;margin:0;}
section[data-testid="stSidebar"] button:hover{background:rgba(255,255,255,.08);color:#fff;}
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"],
section[data-testid="stSidebar"] button[kind="primary"]{background:rgba(255,255,255,.12);color:#fff;border-left:3px solid var(--orange);}
.nav-brand{display:flex;align-items:center;gap:12px;padding:4px 2px 14px;margin-bottom:6px;
 border-bottom:1px solid rgba(255,255,255,.12);justify-content:__JUST__;}
.nav-logo{width:38px;height:38px;border-radius:9px;background:#fff;color:var(--orange);font-weight:800;
 font-size:14px;display:flex;align-items:center;justify-content:center;flex-shrink:0;}
.nav-name{color:#fff;font-weight:700;font-size:1.05rem;line-height:1.1;}
.nav-name small{display:block;color:#9AA6BF;font-weight:500;font-size:.72rem;margin-top:2px;}
__HIDE_TEXT__
</style>
"""


def css(collapsed: bool) -> str:
    s = _BASE
    s = s.replace("__W__", "76" if collapsed else "280")
    s = s.replace("__PAD__", ".5" if collapsed else ".75")
    s = s.replace("__JUST__", "center" if collapsed else "flex-start")
    s = s.replace("__ALIGN__", "center" if collapsed else "left")
    hide = (
        'section[data-testid="stSidebar"] button [data-testid="stMarkdownContainer"]{display:none!important;}'
        "section[data-testid='stSidebar'] button{padding:.6rem 0;}"
        ".nav-name{display:none;}"
        if collapsed
        else ""
    )
    return s.replace("__HIDE_TEXT__", hide)


# ----------------------------------------------------------------------------
# COMPONENTES
# ----------------------------------------------------------------------------
def hero(title, subtitle):
    agora = now_sp()
    hoje = "Hoje · " + DIAS[agora.weekday()] + ", " + agora.strftime("%d/%m/%Y")
    st.markdown(
        '<div class="hero"><div class="hero-left"><div class="hero-logo">PCP</div><div>'
        f'<div class="hero-title">{html.escape(title)}</div>'
        f'<div class="hero-sub">{html.escape(subtitle)}</div>'
        f'</div></div><div class="hero-pill">{hoje}</div></div>',
        unsafe_allow_html=True,
    )


def section(title, right=""):
    r = f"<small>{html.escape(right)}</small>" if right else ""
    return f'<div class="sec">{html.escape(title)}{r}</div>'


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
    return (
        '<div class="tbl-wrap"><table class="pcp"><thead><tr>'
        + head
        + "</tr></thead><tbody>"
        + body
        + "</tbody></table></div>"
    )

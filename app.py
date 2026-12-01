import streamlit as st

st.set_page_config(
    page_title="Portal PCP", page_icon="🚚", layout="wide", initial_sidebar_state="expanded"
)

import ui  # noqa: E402
import projecao  # noqa: E402
import dw_page  # noqa: E402

# chave, nome, ícone (Material), descrição, status
REPORTS = [
    ("proj_lh", "Monitoring LH", "local_shipping",
     "Carros e pacotes por hora e por cutoff: recebimento e expedição.", "Disponível", "ok"),
    ("dw_sol", "Solicitações e aderências de DW", "fact_check",
     "Solicitação × presença de diaristas por SOC e BPO.", "Disponível", "ok"),
    ("abs", "Absenteísmo histórico", "person_off",
     "Evolução histórica das faltas por SOC e turno.", "Em breve", "soon"),
    ("turn", "Turnover histórico", "sync_alt",
     "Evolução histórica de desligamentos e reposição.", "Em breve", "soon"),
    ("pres", "Presenteísmo histórico", "assignment_ind",
     "Evolução histórica de presença com baixa produtividade.", "Em breve", "soon"),
]
INFO = {r[0]: r for r in REPORTS}

st.session_state.setdefault("page", "home")
st.session_state.setdefault("collapsed", False)


def go(page):
    st.session_state.page = page


def toggle():
    st.session_state.collapsed = not st.session_state.collapsed


collapsed = st.session_state.collapsed
page = st.session_state.page

st.markdown(ui.css(collapsed), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# MENU LATERAL
# ----------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="nav-brand"><div class="nav-logo">PCP</div>'
        '<div class="nav-name">Portal PCP<small>Central de Dados</small></div></div>',
        unsafe_allow_html=True,
    )
    st.button(
        "Recolher menu" if not collapsed else "Expandir menu",
        key="nav_toggle",
        icon=":material/menu_open:" if not collapsed else ":material/menu:",
        help="Expandir / recolher menu",
        on_click=toggle,
        width="stretch",
    )
    st.button(
        "Home", key="nav_home", icon=":material/home:", help="Home", on_click=go, args=("home",),
        type="primary" if page == "home" else "secondary", width="stretch",
    )
    for key, label, icon, *_ in REPORTS:
        st.button(
            label, key=f"nav_{key}", icon=f":material/{icon}:", help=label, on_click=go, args=(key,),
            type="primary" if page == key else "secondary", width="stretch",
        )


# ----------------------------------------------------------------------------
# PÁGINAS
# ----------------------------------------------------------------------------
def page_home():
    ui.hero("Portal PCP", "Planejamento e controle — todos os relatórios em um só lugar")
    st.markdown('<div class="intro">Escolha um relatório para começar.</div>', unsafe_allow_html=True)
    for linha in (REPORTS[:3], REPORTS[3:]):
        cols = st.columns(3)
        for col, (key, label, icon, desc, status, cls) in zip(cols, linha):
            with col.container(border=True):
                st.markdown(f"#### :material/{icon}: {label}")
                st.markdown(
                    f'<span class="badge {cls}">{status}</span>'
                    f'<div class="home-desc">{desc}</div>',
                    unsafe_allow_html=True,
                )
                st.button("Abrir", key=f"home_{key}", on_click=go, args=(key,), width="stretch")


def page_placeholder(key):
    _, label, icon, desc, *_ = INFO[key]
    ui.hero(label, desc)
    with st.container(border=True):
        st.markdown(ui.section("Em breve"), unsafe_allow_html=True)
        st.write("Este relatório ainda está em construção.")


if page == "home":
    page_home()
elif page == "proj_lh":
    projecao.render()
elif page == "dw_sol":
    dw_page.render()
else:
    page_placeholder(page)

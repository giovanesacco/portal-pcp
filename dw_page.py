"""Relatório: Solicitações e aderências de DW (porte do Apps Script)."""
import html

import pandas as pd
import streamlit as st

import dw
import ui
from ui import fmt_int

esc = html.escape


@st.cache_resource(ttl=900)
def _ss():
    return ui.client().open_by_key(dw.SPREADSHEET_ID)


@st.cache_data(ttl=600, show_spinner=False)
def _ler(aba, tipo, inicio, fim, opcional):
    cols = dw.COL_PRES if tipo == "pres" else dw.COL_SOL
    return dw.read_tab(_ss(), aba, cols, inicio, fim, opcional)


@st.cache_data(ttl=600, show_spinner=False)
def _consulta(inicio, fim, socs, regional):
    agora = ui.now_sp()
    hoje = agora.strftime("%Y-%m-%d")
    ontem = (agora - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    res = dw.consultar(
        lambda aba, i, f, o: _ler(aba, "pres", i, f, o),
        lambda aba, i, f, o: _ler(aba, "sol", i, f, o),
        inicio, fim, list(socs), regional, hoje, ontem,
    )
    res["atualizado_em"] = agora.strftime("%d/%m/%Y %H:%M:%S")
    return res


def _pct(v):
    return "—" if v is None else f"{v * 100:.1f}%".replace(".", ",")


def _num(v):
    return "—" if v is None else fmt_int(v)


def _cls(v):
    if v is None:
        return "neu"
    if v <= 0.70:
        return "bad"
    if v <= 0.90:
        return "warn"
    return "ok"


def _fdata(d):
    return "/".join(d.split("-")[::-1])


def painel_html(t, total=False):
    linhas = "".join(
        '<tr><td title="' + esc(r["escala"]) + '">' + esc(r["escala"]) + "</td>"
        "<td>" + _num(r["sol"]) + "</td><td>" + _num(r["pres"]) + "</td>"
        '<td class="t-' + _cls(r["ader"]) + '">' + _pct(r["ader"]) + "</td></tr>"
        for r in t["linhas"]
    ) or '<tr><td colspan="4" class="dwp-empty">Sem dados para os filtros</td></tr>'
    c = _cls(t["ader"])
    return (
        '<div class="dwp' + (" total" if total else "") + '">'
        '<div class="dwp-h"><b>' + esc(t["nome"]) + "</b><span>"
        + ("Todas as BPOs" if total else "Por escala") + "</span></div>"
        '<div class="dwp-k">'
        "<div><small>Solicitado</small><strong>" + _num(t["sol"]) + "</strong></div>"
        "<div><small>Presença</small><strong>" + _num(t["pres"]) + "</strong></div>"
        '<div><small>Aderência</small><strong class="t-' + c + '">' + _pct(t["ader"]) + "</strong></div>"
        "</div>"
        '<div class="dwp-t"><table><thead><tr><th>Escala</th><th title="Quantidade solicitada">Solic.</th>'
        '<th title="Presença real de diaristas">Pres.</th><th title="Presença ÷ solicitado">Ader.</th></tr></thead>'
        "<tbody>" + linhas + "</tbody>"
        "<tfoot><tr><td>Total</td><td>" + _num(t["sol"]) + "</td><td>" + _num(t["pres"]) + "</td>"
        '<td class="t-' + c + '">' + _pct(t["ader"]) + "</td></tr></tfoot></table></div></div>"
    )


def pivot_html(s, detalhar):
    datas = s["datas"]

    def cel(v):
        return '<td class="n">' + (fmt_int(v) if v else "") + "</td>"

    th = "".join(
        "<th>" + _fdata(d) + '<span class="sem">' + ui.DIAS[pd.Timestamp(d).weekday()] + "</span></th>" for d in datas
    )
    corpo = []
    for g in s["socs"]:
        nome = "<small>" + esc(g["nome"]) + "</small>" if g["nome"] and g["nome"] != g["soc"] else ""
        corpo.append(
            '<tr class="g"><td class="nm">' + esc(g["soc"]) + nome + "</td>"
            + "".join(cel(g["valores"].get(d)) for d in datas)
            + '<td class="tt">' + fmt_int(g["total"]) + "</td></tr>"
        )
        if detalhar:
            for e in g["escalas"]:
                corpo.append(
                    '<tr class="e"><td class="nm">' + esc(e["escala"]) + "</td>"
                    + "".join(cel(e["valores"].get(d)) for d in datas)
                    + '<td class="tt">' + fmt_int(e["total"]) + "</td></tr>"
                )
    rodape = (
        '<tr><td class="nm">Total geral</td>'
        + "".join(cel(s["totais_data"].get(d)) for d in datas)
        + '<td class="tt">' + fmt_int(s["total_geral"]) + "</td></tr>"
    )
    return (
        '<div class="pv-wrap"><table class="pv"><thead><tr><th class="nm">SOC / Escala</th>'
        + th + '<th class="tt">Total geral</th></tr></thead><tbody>' + "".join(corpo)
        + "</tbody><tfoot>" + rodape + "</tfoot></table></div>"
    )


def kpi(rotulo, valor, cor=""):
    return '<div class="kpi ' + cor + '"><span>' + esc(rotulo) + "</span><strong>" + valor + "</strong></div>"


def render():
    ui.hero("Solicitações e aderências de DW", "Solicitação × presença real de diaristas — Central de Dados")

    ontem = (ui.now_sp() - pd.Timedelta(days=1)).date()

    # ---- Filtros ------------------------------------------------------------
    with st.container(border=True):
        st.markdown(ui.section("Filtros"), unsafe_allow_html=True)
        c = st.columns([1.1, 2.6, 1.3, 1.3, 1.1, 1.1])
        reg_lbl = c[0].selectbox("Regional", ["Todas", "Reg 1", "Reg 2"], key="dw_reg")
        regional = {"Todas": "", "Reg 1": "REG1", "Reg 2": "REG2"}[reg_lbl]
        socs = c[1].multiselect(
            "SOC (um ou mais)", dw.socs_da_regional(regional), placeholder="Todos os SOCs", key="dw_soc"
        )
        ini = c[2].date_input("Data inicial", value=ontem, format="DD/MM/YYYY", key="dw_ini")
        fim = c[3].date_input("Data final", value=ontem, format="DD/MM/YYYY", key="dw_fim")
        with c[4]:
            st.markdown('<div style="height:1.75rem"></div>', unsafe_allow_html=True)
            consultar = st.button("Consultar", type="primary", icon=":material/search:", key="dw_go")
        with c[5]:
            st.markdown('<div style="height:1.75rem"></div>', unsafe_allow_html=True)
            atualizar = st.button("Atualizar", icon=":material/refresh:", key="dw_refresh", help="Descarta o cache e relê as planilhas")

    atual = (ini.isoformat(), fim.isoformat(), tuple(socs), regional)
    if consultar or atualizar:
        if ini > fim:
            st.error("A data final não pode ser anterior à data inicial.")
            return
        if atualizar:
            st.cache_data.clear()
        st.session_state.dw_q = atual

    q = st.session_state.get("dw_q")
    tab_a, tab_b = st.tabs(["Solicitação × Presença", "Solicitações por dia"])

    if not q:
        for t in (tab_a, tab_b):
            with t:
                st.info("Selecione os filtros e clique em Consultar.")
        return

    try:
        with st.spinner("Lendo as planilhas..."):
            res = _consulta(*q)
    except Exception as e:  # mensagem clara para o usuário
        st.error(f"Não foi possível concluir a consulta: {e}")
        return

    if q[2]:
        rotulo = ", ".join(q[2]) if len(q[2]) <= 3 else f"{len(q[2])} SOCs selecionados"
    else:
        rotulo = {"": "Todos os SOCs", "REG1": "Reg 1 · todos os SOCs", "REG2": "Reg 2 · todos os SOCs"}[q[3]]
    ctx = (
        f"{rotulo} | {_fdata(q[0])} até {_fdata(q[1])} | Consulta em {res['atualizado_em']}"
        + ("  ·  Filtros alterados: clique em Consultar." if q != atual else "")
    )

    # ---- Aba 1 --------------------------------------------------------------
    with tab_a:
        st.markdown('<div class="intro">' + esc(ctx) + "</div>", unsafe_allow_html=True)
        tabs_bpo = res["tabelas"]
        for linha in (tabs_bpo[:4], tabs_bpo[4:]):
            cols = st.columns(4)
            for col, t in zip(cols, linha):
                col.markdown(painel_html(t, total=t["nome"] == "TOTAL"), unsafe_allow_html=True)
        st.download_button(
            "Baixar Excel", dw.to_excel_bytes({"Solicitação x Presença": dw.df_painel(res)}),
            "solicitacao_x_presenca.xlsx", type="primary", icon=":material/download:", key="dw_x1",
        )
        with st.expander("Como os números são calculados"):
            st.write(
                "Período inclusivo (data inicial e final). Solicitado: quantidade com cancelamento vazio ou "
                "“falta de diaristas”, somente BPOs cadastradas. Presença: linhas com Ausente = “não”. "
                "Aderência: presença ÷ solicitado (sem solicitação aparece “—”). Cores: até 70% vermelho, "
                "até 90% amarelo, acima verde. TOTAL de presença inclui todas as BPOs da base; o solicitado do "
                "TOTAL é a soma das BPOs cadastradas. Regional: Reg 1 = SOCs que começam com “SOC-SP”; Reg 2 = os "
                "demais. Escolher um ou mais SOCs tem prioridade sobre a regional. O histórico tem prioridade sobre as "
                "abas D0: uma data só vem do D0 se não existir no histórico."
            )

    # ---- Aba 2 --------------------------------------------------------------
    with tab_b:
        s = res["solic"]
        st.markdown('<div class="intro">' + esc(ctx) + "</div>", unsafe_allow_html=True)
        if not s["socs"]:
            st.info("Sem solicitações para os filtros.")
        else:
            dias = len(s["datas"])
            st.markdown(
                '<div class="kpis">'
                + kpi("Total solicitado", fmt_int(s["total_geral"]), "ac")
                + kpi("SOCs", fmt_int(len(s["socs"])), "nv")
                + kpi("Dias com solicitação", fmt_int(dias), "az")
                + kpi("Média por dia", fmt_int(s["total_geral"] / dias if dias else 0))
                + "</div>",
                unsafe_allow_html=True,
            )
            b1, b2 = st.columns([1, 3])
            detalhar = b1.toggle("Detalhar por escala", value=True, key="dw_det")
            st.markdown(pivot_html(s, detalhar), unsafe_allow_html=True)
            st.download_button(
                "Baixar Excel", dw.to_excel_bytes({"Solicitações por dia": dw.df_solic(res)}),
                "solicitacoes_por_dia.xlsx", type="primary", icon=":material/download:", key="dw_x2",
            )

    with st.expander("Diagnóstico da leitura"):
        d = res["diag"]
        for nome, k in (("Presença", "presenca"), ("Solicitado", "solicitado")):
            x = d[k]
            st.write(
                f"**{nome}** — abas lidas: {', '.join(x['abas']) or '—'} · linhas do histórico: {x['linhas_historico']} · "
                f"linhas do D0: {x['linhas_d0']} · datas vindas do D0: "
                + (", ".join(_fdata(v) for v in x["datas_do_d0"]) or "nenhuma")
            )

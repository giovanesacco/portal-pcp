"""
Relatório de DW (porte do Apps Script "Gestão de DW SOC").

Fontes (mesma planilha):
  Presenteismo     -> presença histórica (até D-1)
  Presenteismo_D0  -> presença de hoje
  Solicitado       -> solicitações históricas (até D-1)
  solicitado_D0    -> solicitações de hoje até D+6

Regra: o HISTÓRICO TEM PRIORIDADE. Uma data só vem das abas D0 se não existir
na aba histórica correspondente.
"""
import csv
import io
import re
import unicodedata

import numpy as np
import pandas as pd

SPREADSHEET_ID = "1_v0cAXq8xmxjfLjkOkJ7D1p7ELlL8mkGfNd3Fx9g4vU"
ABA_PRESENCA = "Presenteismo"
ABA_PRESENCA_D0 = "Presenteismo_D0"
ABA_SOLIC = "Solicitado"
ABA_SOLIC_D0 = "solicitado_D0"

BPOS = ["Diárias Tech", "Horeca", "Fênix", "Mission", "Nexus", "GTO", "Tallenty"]

SOCS = [
    "SOC-SP18", "SOC-SP35", "SOC-SP7", "SOC-MG2", "SOC-ES3", "SOC-SP6", "SOC-SP24", "SOC-RJ2",
    "SOC-RJ4", "SOC-SP2", "SOC-SP8", "SOC-RJ6", "SOC-RJ1", "SOC-PR1", "SOC-GO2", "SOC-CE3",
    "SOC-SP25", "SOC-SC1", "SOC-SC2", "SOC-RS2", "SOC-MG4", "SOC-PE2", "SOC-PE4", "SOC-BA2",
    "SOC-SP5", "SOC-ES2", "SOC-PR4", "SOC-SP10", "SOC-SPV33",
]

# "?" no começo = coluna opcional
COL_PRES = {
    "soc": "Nome do Código de Operação",
    "data": "Data de Início",
    "escala": "Código Horário",
    "ausente": "Ausente",
    "bpo": "BPO",
}
COL_SOL = {
    "soc": "Sort Code Name",
    "nome_soc": "?Sort Code",
    "data": "Data de trabalho",
    "escala": "Work Time Code",
    "qtd": "Quantidade",
    "bpo": "BPO",
    "cancel": "Motivo de cancelamento",
}


# ----------------------------------------------------------------------------
# TEXTO / NÚMEROS / DATAS
# ----------------------------------------------------------------------------
def _t(v):
    if v is None:
        return ""
    if isinstance(v, float):
        if np.isnan(v):
            return ""
        if v.is_integer():
            return str(int(v))
    return re.sub(r"\s+", " ", str(v).replace("\ufeff", "")).strip()


def _norm(v):
    return "".join(c for c in unicodedata.normalize("NFD", _t(v)) if not unicodedata.combining(c)).lower()


def txt_series(s):
    return s.map(_t)


def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c)).lower()


def norm_series(s):
    return txt_series(s).map(_sem_acento)


def chave_soc_series(s):
    return norm_series(s).str.replace(r"[_\s]+", "-", regex=True)


def numero_series(s):
    def f(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v) if np.isfinite(v) else 0.0
        t = _t(v).replace(" ", "")
        if not t:
            return 0.0
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        try:
            x = float(t)
        except ValueError:
            return 0.0
        return x if np.isfinite(x) else 0.0

    return s.map(f)


def datas_iso(s):
    """Converte para texto 'AAAA-MM-DD' ('' se inválido). Aceita data nativa do
    Sheets (número serial), 'AAAA-MM-DD' e 'DD/MM/AAAA'."""
    s = s.reset_index(drop=True)
    iso = pd.Series("", index=s.index, dtype=object)
    num = pd.to_numeric(s, errors="coerce")
    m = num.between(20000, 80000)
    if m.any():
        d = pd.Timestamp("1899-12-30") + pd.to_timedelta(np.floor(num[m].astype(float)), unit="D")
        iso.loc[m] = d.dt.strftime("%Y-%m-%d")

    txt = txt_series(s[~m])
    e = txt.str.extract(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:\D|$)")
    ok = e[0].notna()
    if ok.any():
        iso.loc[e.index[ok]] = e[0][ok] + "-" + e[1][ok].str.zfill(2) + "-" + e[2][ok].str.zfill(2)

    rest = txt[~ok]
    e2 = rest.str.extract(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})(?:\D|$)")
    ok2 = e2[0].notna()
    if ok2.any():
        ano = e2[2][ok2]
        ano = ano.where(ano.str.len() == 4, "20" + ano)
        iso.loc[e2.index[ok2]] = ano + "-" + e2[1][ok2].str.zfill(2) + "-" + e2[0][ok2].str.zfill(2)

    valid = pd.to_datetime(iso, format="%Y-%m-%d", errors="coerce").notna()
    iso[~valid] = ""
    return iso


def _natural(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


def regional_do_soc(soc):
    return "REG1" if re.sub(r"[_\s]+", "-", _norm(soc)).startswith("soc-sp") else "REG2"


def socs_da_regional(regional):
    lista = sorted(SOCS, key=lambda x: _natural(x.lower()))
    if regional in ("REG1", "REG2"):
        lista = [s for s in lista if regional_do_soc(s) == regional]
    return lista


def mask_soc(keys, socs_sel, regional):
    """socs_sel: texto único ou lista de SOCs. SOC escolhido tem prioridade sobre a regional."""
    if isinstance(socs_sel, str):
        socs_sel = [socs_sel]
    sel = {re.sub(r"[_\s]+", "-", _norm(s)) for s in (socs_sel or []) if _t(s)}
    if sel:
        return keys.isin(sel)
    if regional == "REG1":
        return keys.str.startswith("soc-sp")
    if regional == "REG2":
        return keys.str.startswith("soc") & ~keys.str.startswith("soc-sp")
    return keys != ""


# ----------------------------------------------------------------------------
# LEITURA DO GOOGLE SHEETS (só colunas e linhas necessárias)
# ----------------------------------------------------------------------------
def _col_letter(i):
    from gspread.utils import rowcol_to_a1

    return re.sub(r"\d", "", rowcol_to_a1(1, i))


def _achar_aba(ss, nome):
    import gspread

    try:
        return ss.worksheet(nome)
    except gspread.exceptions.WorksheetNotFound:
        alvo = _norm(nome)
        for w in ss.worksheets():
            if _norm(w.title) == alvo:
                return w
    return None


def _resolver(headers, colunas, aba):
    idx = {}
    for k, bruto in colunas.items():
        opc = bruto.startswith("?")
        nome = bruto[1:] if opc else bruto
        try:
            idx[k] = headers.index(_norm(nome))
        except ValueError:
            if opc:
                idx[k] = -1
                continue
            raise ValueError(
                f'Coluna "{nome}" não encontrada na aba "{aba}". '
                f'Cabeçalhos encontrados: {" | ".join(h for h in headers if h)}'
            )
    return idx


def read_tab(ss, nome_aba, colunas, inicio, fim, opcional=False):
    """Lê uma aba e devolve só as linhas do período [inicio, fim] (datas ISO).
    Formatos aceitos: colunas normais ou CSV inteiro em uma célula por linha."""
    keys = list(colunas)
    vazio = pd.DataFrame(columns=keys)
    UNF = "UNFORMATTED_VALUE"

    ws = _achar_aba(ss, nome_aba)
    if ws is None:
        if opcional:
            return vazio
        raise ValueError(f'Aba "{nome_aba}" não encontrada.')

    fim_col = _col_letter(max(1, min(ws.col_count, 120)))
    topo = ws.get(f"A1:{fim_col}{max(1, min(ws.row_count, 10))}", value_render_option=UNF)
    hdr_idx = next((i for i, l in enumerate(topo) if any(_t(v) != "" for v in l)), None)
    if hdr_idx is None:
        if opcional:
            return vazio
        raise ValueError(f'A aba "{nome_aba}" está vazia.')

    linha_hdr = hdr_idx + 1
    primeira = list(topo[hdr_idx])
    ini_row = linha_hdr + 1
    csv_unico = "," in _t(primeira[0]) and all(_t(v) == "" for v in primeira[1:])

    # ---- CSV inteiro em uma célula --------------------------------------
    if csv_unico:
        headers = [_norm(h) for h in next(csv.reader([str(primeira[0])]))]
        while headers and headers[-1] == "":
            headers.pop()
        idx = _resolver(headers, colunas, nome_aba)
        n = len(headers)
        col = ws.get(f"A{ini_row}:A", value_render_option=UNF)
        rows = []
        for r in col:
            if not r:
                continue
            s = str(r[0])
            if not s.strip():
                continue
            try:
                campos = [c.strip() for c in next(csv.reader([s]))]
            except Exception:
                continue
            if all(c == "" for c in campos):
                continue
            while len(campos) > n and campos[-1] == "":
                campos.pop()
            if len(campos) != n:
                continue
            rows.append([campos[idx[k]] if idx[k] >= 0 else "" for k in keys])
        df = pd.DataFrame(rows, columns=keys)
        if df.empty:
            return vazio
        df["data"] = datas_iso(df["data"]).values
        return df[(df["data"] >= inicio) & (df["data"] <= fim) & (df["data"] != "")].reset_index(drop=True)

    # ---- colunas normais: lê só a coluna de datas, depois só o bloco ------
    headers = [_norm(h) for h in primeira]
    idx = _resolver(headers, colunas, nome_aba)
    L = {k: _col_letter(i + 1) for k, i in idx.items() if i >= 0}
    dl = L["data"]

    col_datas = ws.get(f"{dl}{ini_row}:{dl}", value_render_option=UNF)
    vals = [(r[0] if r else None) for r in col_datas]
    if not vals:
        return vazio
    iso = datas_iso(pd.Series(vals, dtype=object))
    dentro = ((iso >= inicio) & (iso <= fim) & (iso != "")).to_numpy()
    if not dentro.any():
        return vazio

    pos = np.flatnonzero(dentro)
    a, b = int(pos[0]), int(pos[-1])
    qtd = b - a + 1

    outros = [k for k in keys if k != "data" and idx[k] >= 0]
    res = []
    if outros:
        ranges = [f"{L[k]}{ini_row + a}:{L[k]}{ini_row + b}" for k in outros]
        res = ws.batch_get(ranges, value_render_option=UNF)

    data = {}
    for k, col in zip(outros, res):
        v = [(r[0] if r else None) for r in col]
        v += [None] * (qtd - len(v))
        data[k] = v[:qtd]
    for k in keys:
        if k not in data and k != "data":
            data[k] = [""] * qtd
    data["data"] = list(iso.iloc[a:b + 1])
    df = pd.DataFrame(data)[keys]
    return df[dentro[a:b + 1]].reset_index(drop=True)


# ----------------------------------------------------------------------------
# HISTÓRICO + D0
# ----------------------------------------------------------------------------
def percorrer(leitor, aba_hist, aba_d0, inicio, fim, hoje, ontem):
    """leitor(aba, inicio, fim, opcional) -> DataFrame do período."""
    partes = []
    diag = {"abas": [], "linhas_historico": 0, "linhas_d0": 0, "datas_do_d0": []}
    datas_hist = set()

    if inicio <= ontem:
        h = leitor(aba_hist, inicio, fim, False)
        diag["abas"].append(aba_hist)
        diag["linhas_historico"] = len(h)
        datas_hist = set(h["data"])
        partes.append(h)

    # Antes da carga das 6h o histórico ainda não tem ontem: ontem vem do D0.
    precisa_d0 = fim >= hoje or (fim >= ontem and ontem not in datas_hist)
    if precisa_d0:
        d0 = leitor(aba_d0, inicio, fim, True)
        diag["abas"].append(aba_d0)
        diag["linhas_d0"] = len(d0)
        d0 = d0[~d0["data"].isin(datas_hist)]
        diag["datas_do_d0"] = sorted(set(d0["data"]))
        partes.append(d0)

    partes = [p for p in partes if len(p)]
    if not partes:
        return pd.DataFrame(), diag
    return pd.concat(partes, ignore_index=True), diag


# ----------------------------------------------------------------------------
# CONSULTA
# ----------------------------------------------------------------------------
def _data_ok(s):
    try:
        pd.to_datetime(s, format="%Y-%m-%d")
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", s))
    except Exception:
        return False


def _tabela(nome, p, s):
    a = pd.DataFrame({"k": p["esc_k"], "escala": p["escala"], "sol": 0.0, "pres": 1.0})
    b = pd.DataFrame({"k": s["esc_k"], "escala": s["escala"], "sol": s["qtd"], "pres": 0.0})
    u = pd.concat([a, b], ignore_index=True)
    if u.empty:
        return {"nome": nome, "linhas": [], "sol": None, "pres": None, "ader": None}
    g = u.groupby("k", sort=False).agg(escala=("escala", "first"), sol=("sol", "sum"), pres=("pres", "sum"))
    g = g.reset_index()
    g = g.iloc[sorted(range(len(g)), key=lambda i: _natural(g["k"].iloc[i]))]
    linhas = []
    for r in g.itertuples():
        linhas.append({
            "escala": r.escala, "sol": r.sol, "pres": r.pres,
            "ader": (r.pres / r.sol) if r.sol > 0 else None,
        })
    ts, tp = float(g["sol"].sum()), float(g["pres"].sum())
    return {"nome": nome, "linhas": linhas, "sol": ts, "pres": tp, "ader": (tp / ts) if ts > 0 else None}


def consultar(ler_pres, ler_sol, inicio, fim, soc, regional, hoje, ontem):
    reg = re.sub(r"\s+", "", (regional or "").upper())
    if reg == "TODAS":
        reg = ""
    if reg not in ("", "REG1", "REG2"):
        raise ValueError("Regional inválida. Use Reg 1 ou Reg 2.")
    if not (_data_ok(inicio) and _data_ok(fim)):
        raise ValueError("Selecione uma data inicial e final válidas.")
    if inicio > fim:
        raise ValueError("A data final não pode ser anterior à data inicial.")

    bpos_n = {_norm(b): b for b in BPOS}

    # ---------------- PRESENÇA ----------------
    pres, diag_p = percorrer(ler_pres, ABA_PRESENCA, ABA_PRESENCA_D0, inicio, fim, hoje, ontem)
    if len(pres):
        pres = pres[mask_soc(chave_soc_series(pres["soc"]), soc, reg).to_numpy()]
        pres = pres[(norm_series(pres["ausente"]) == "nao").to_numpy()].copy()
    if len(pres):
        pres["escala"] = txt_series(pres["escala"]).replace("", "Sem escala")
        pres["bpo_n"] = norm_series(pres["bpo"])
    else:
        pres = pd.DataFrame(columns=["escala", "bpo_n"])
    pres["esc_k"] = norm_series(pres["escala"]) if len(pres) else pd.Series(dtype=object)

    # ---------------- SOLICITADO ----------------
    sol, diag_s = percorrer(ler_sol, ABA_SOLIC, ABA_SOLIC_D0, inicio, fim, hoje, ontem)
    if len(sol):
        sol = sol[mask_soc(chave_soc_series(sol["soc"]), soc, reg).to_numpy()].copy()
    if len(sol):
        canc = norm_series(sol["cancel"])
        bpo_n = norm_series(sol["bpo"])
        ok = ((canc == "") | (canc == "falta de diaristas")) & bpo_n.isin(list(bpos_n))
        sol = sol[ok.to_numpy()].copy()
    if len(sol):
        sol["bpo_n"] = norm_series(sol["bpo"])
        sol["qtd"] = numero_series(sol["qtd"])
        sol["escala"] = txt_series(sol["escala"]).replace("", "Sem escala")
        sol["esc_k"] = norm_series(sol["escala"])
    else:
        sol = pd.DataFrame(columns=["escala", "bpo_n", "qtd", "esc_k", "soc", "nome_soc", "data"])

    # ---------------- ABA 1: painel por BPO ----------------
    tabelas = [_tabela("TOTAL", pres, sol)]
    for b in BPOS:
        n = _norm(b)
        tabelas.append(_tabela(b, pres[pres["bpo_n"] == n], sol[sol["bpo_n"] == n]))

    # ---------------- ABA 2: solicitações por dia ----------------
    t2 = sol[sol["qtd"] != 0].copy() if len(sol) else sol
    socs, datas, totais_data, total_geral = [], [], {}, 0.0
    if len(t2):
        t2["soc_k"] = chave_soc_series(t2["soc"])
        t2["soc_txt"] = txt_series(t2["soc"])
        t2["nome"] = txt_series(t2["nome_soc"]) if "nome_soc" in t2 else ""
        datas = sorted(set(t2["data"]))
        por_soc = t2.groupby(["soc_k", "data"])["qtd"].sum()
        por_esc = t2.groupby(["soc_k", "esc_k", "data"])["qtd"].sum()
        nome_soc = t2.groupby("soc_k")["soc_txt"].first()
        nomes = t2[t2["nome"] != ""].groupby("soc_k")["nome"].first()
        esc_txt = t2.groupby(["soc_k", "esc_k"])["escala"].first()

        for sk in sorted(nome_soc.index, key=lambda x: _natural(nome_soc[x].lower())):
            val = por_soc.loc[sk].to_dict()
            escalas = []
            for ek in sorted(por_esc.loc[sk].index.get_level_values(0).unique(), key=_natural):
                v = por_esc.loc[(sk, ek)].to_dict()
                escalas.append({"escala": esc_txt[(sk, ek)], "valores": v, "total": float(sum(v.values()))})
            socs.append({
                "soc": nome_soc[sk], "nome": nomes.get(sk, ""), "valores": val,
                "total": float(sum(val.values())), "escalas": escalas,
            })
        totais_data = t2.groupby("data")["qtd"].sum().to_dict()
        total_geral = float(t2["qtd"].sum())

    return {
        "soc": soc, "regional": reg, "inicio": inicio, "fim": fim,
        "tabelas": tabelas,
        "solic": {"datas": datas, "socs": socs, "totais_data": totais_data, "total_geral": total_geral},
        "diag": {"presenca": diag_p, "solicitado": diag_s},
    }


# ----------------------------------------------------------------------------
# EXPORTAÇÃO
# ----------------------------------------------------------------------------
def df_painel(res):
    rows = []
    for t in res["tabelas"]:
        for r in t["linhas"]:
            rows.append({
                "BPO": t["nome"], "Escala": r["escala"], "Solicitado": r["sol"],
                "Presença": r["pres"], "Aderência": r["ader"],
            })
    return pd.DataFrame(rows, columns=["BPO", "Escala", "Solicitado", "Presença", "Aderência"])


def df_solic(res):
    s = res["solic"]
    datas = s["datas"]
    nomes = ["/".join(d.split("-")[::-1]) for d in datas]
    rows = []
    for g in s["socs"]:
        rows.append([g["soc"], "TOTAL SOC"] + [g["valores"].get(d, 0) for d in datas] + [g["total"]])
        for e in g["escalas"]:
            rows.append([g["soc"], e["escala"]] + [e["valores"].get(d, 0) for d in datas] + [e["total"]])
    rows.append(["TOTAL GERAL", ""] + [s["totais_data"].get(d, 0) for d in datas] + [s["total_geral"]])
    return pd.DataFrame(rows, columns=["SOC", "Escala"] + nomes + ["Total geral"])


def to_excel_bytes(sheets):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for nome, df in sheets.items():
            df.to_excel(w, sheet_name=nome[:31], index=False)
    return buf.getvalue()

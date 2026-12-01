"""
Lógica compartilhada do Portal PCP (visão: SOC que RECEBE os pacotes).

Usada pelo portal (app.py) e pelo job semanal (job_semanal.py).
"""
import re

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# CONFIGURAÇÃO
# ----------------------------------------------------------------------------
MONITORING_ID = "1g1yWqxSd1SgJVhm8R-pjTcshHqxpuY0vUdpcQPSqK0U"
MONITORING_TAB = "Monitoring_NEW2"

PARAMS_ID = "1Wrq91HPnim9S4OxV6U0u9dLJeBtnI-QPiJGaRZu-4RU"
PARAMS_TAB = "db_index_monitoring"

CUTOFF_HOUR = 6            # cutoff vai de 06:00 até 05:59 do dia seguinte
MIN_TRIPS = 3              # mínimo de viagens para confiar na média da rota
TT_MAX_MIN = 72 * 60       # transit time acima disso é tratado como erro de base
HOURS_ORDER = list(range(6, 24)) + list(range(0, 6))

# Só estas colunas são lidas do monitoring (leitura leve, sem trazer as 40)
COLS = [
    "Status_da_programacao",
    "Solicitacao",
    "LH_TRIP",
    "ORIGEM",
    "DESTINO_1",
    "total_orders",
    "Pacotes Planejados",
    "Prazo_CPT_Origem",
    "CPT_realizado",
    "Prazo_ETA_Destino",
    "ETA_Destino_Realizado",
]


# ----------------------------------------------------------------------------
# GOOGLE SHEETS
# ----------------------------------------------------------------------------
def get_client(sa_info: dict):
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_info(sa_info, scopes=scopes)
    return gspread.authorize(creds)


def load_monitoring(gc) -> pd.DataFrame:
    """Lê somente as colunas necessárias da aba do monitoring."""
    from gspread.utils import rowcol_to_a1

    ws = gc.open_by_key(MONITORING_ID).worksheet(MONITORING_TAB)
    header = [h.strip() for h in ws.row_values(1)]
    idx = {name: i + 1 for i, name in enumerate(header)}

    missing = [c for c in COLS if c not in idx]
    if missing:
        raise ValueError(f"Colunas não encontradas na linha 1 do monitoring: {missing}")

    ranges = []
    for c in COLS:
        letter = re.sub(r"\d", "", rowcol_to_a1(1, idx[c]))
        ranges.append(f"{letter}2:{letter}")

    # UNFORMATTED_VALUE: números chegam como número (sem problema de vírgula/ponto)
    res = ws.batch_get(ranges, value_render_option="UNFORMATTED_VALUE")

    n = max((len(r) for r in res), default=0)
    data = {}
    for c, col in zip(COLS, res):
        vals = [(r[0] if r else None) for r in col]
        vals += [None] * (n - len(vals))
        data[c] = vals
    df = pd.DataFrame(data)
    return df.replace("", np.nan)


def read_params(gc) -> pd.DataFrame:
    ws = gc.open_by_key(PARAMS_ID).worksheet(PARAMS_TAB)
    rows = ws.get_all_values(value_render_option="UNFORMATTED_VALUE")
    if len(rows) < 2:
        return pd.DataFrame()
    p = pd.DataFrame(rows[1:], columns=rows[0]).replace("", np.nan)
    for c in ["spr_medio", "n_spr", "tt_medio_min", "n_tt"]:
        p[c] = pd.to_numeric(p[c], errors="coerce")
    return p


def write_params(gc, params: pd.DataFrame):
    import json

    sh = gc.open_by_key(PARAMS_ID)
    try:
        ws = sh.worksheet(PARAMS_TAB)
    except Exception:
        ws = sh.add_worksheet(PARAMS_TAB, rows=2000, cols=12)

    clean = json.loads(params.to_json(orient="values"))  # tipos python puros, NaN -> None
    clean = [["" if v is None else v for v in row] for row in clean]
    ws.clear()
    ws.update(values=[list(params.columns)] + clean, range_name="A1")


# ----------------------------------------------------------------------------
# LIMPEZA / TIPOS
# ----------------------------------------------------------------------------
def to_num(s: pd.Series) -> pd.Series:
    if s.dtype.kind in "if":
        return s.astype(float)

    def f(x):
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return np.nan
        if isinstance(x, (int, float)):
            return float(x)
        t = str(x).strip()
        if t == "":
            return np.nan
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        try:
            return float(t)
        except ValueError:
            return np.nan

    return s.map(f)


def to_dt(s: pd.Series) -> pd.Series:
    """Aceita texto 'dd/mm/aaaa hh:mm:ss' ou data nativa do Sheets (serial)."""
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    num = pd.to_numeric(s, errors="coerce")
    is_num = num.notna()
    if is_num.any():
        out.loc[is_num] = (
            pd.Timestamp("1899-12-30") + pd.to_timedelta(num[is_num], unit="D")
        ).dt.round("s")

    txt = s[~is_num & s.notna()].astype(str).str.strip()
    txt = txt[txt != ""]
    if len(txt):
        parsed = pd.to_datetime(txt, format="%d/%m/%Y %H:%M:%S", errors="coerce")
        miss = parsed.isna()
        if miss.any():
            parsed.loc[miss] = pd.to_datetime(txt[miss], dayfirst=True, errors="coerce")
        out.loc[parsed.index] = parsed
    return out


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()

    # Só entram programações Aberta ou Fechada
    st = df["Status_da_programacao"].astype(str).str.strip().str.lower()
    df = df[st.isin(["aberta", "fechada"])].copy()

    for c in ["ORIGEM", "DESTINO_1"]:
        df[c] = df[c].astype(str).str.strip()

    df["total_orders"] = to_num(df["total_orders"])
    df["Pacotes Planejados"] = to_num(df["Pacotes Planejados"])
    # Carregado = total_orders preenchido e diferente de 0 | Aberto = vazio ou 0
    df["carregado"] = df["total_orders"].fillna(0) > 0

    df["cpt_plan"] = to_dt(df["Prazo_CPT_Origem"])
    df["cpt_real"] = to_dt(df["CPT_realizado"])
    df["eta_plan"] = to_dt(df["Prazo_ETA_Destino"])
    df["eta_real"] = to_dt(df["ETA_Destino_Realizado"])
    return df


# ----------------------------------------------------------------------------
# PARÂMETROS SEMANAIS (SPR e TRANSIT TIME) - média simples
# ----------------------------------------------------------------------------
def compute_params(df: pd.DataFrame) -> pd.DataFrame:
    # SPR: carros já carregados -> pacotes reais
    loaded = df[df["carregado"]]
    spr_rota = (
        loaded.groupby(["ORIGEM", "DESTINO_1"])["total_orders"]
        .agg(spr_medio="mean", n_spr="count")
        .reset_index()
    )
    spr_dest = (
        loaded.groupby("DESTINO_1")["total_orders"]
        .agg(spr_medio="mean", n_spr="count")
        .reset_index()
    )

    # Transit time: só com CPT realizado E ETA realizado preenchidos
    both = df[df["cpt_real"].notna() & df["eta_real"].notna()].copy()
    both["tt_min"] = (both["eta_real"] - both["cpt_real"]).dt.total_seconds() / 60
    both = both[(both["tt_min"] > 0) & (both["tt_min"] <= TT_MAX_MIN)]
    tt_rota = (
        both.groupby(["ORIGEM", "DESTINO_1"])["tt_min"]
        .agg(tt_medio_min="mean", n_tt="count")
        .reset_index()
    )
    tt_dest = (
        both.groupby("DESTINO_1")["tt_min"]
        .agg(tt_medio_min="mean", n_tt="count")
        .reset_index()
    )

    rota = spr_rota.merge(tt_rota, on=["ORIGEM", "DESTINO_1"], how="outer")
    rota.insert(0, "nivel", "ROTA")
    dest = spr_dest.merge(tt_dest, on="DESTINO_1", how="outer")
    dest.insert(0, "nivel", "DESTINO")
    dest.insert(1, "ORIGEM", "*")

    params = pd.concat([rota, dest], ignore_index=True)
    params = params[["nivel", "ORIGEM", "DESTINO_1", "spr_medio", "n_spr", "tt_medio_min", "n_tt"]]
    params["spr_medio"] = params["spr_medio"].round(1)
    params["tt_medio_min"] = params["tt_medio_min"].round(1)
    params["atualizado_em"] = pd.Timestamp.now(tz="America/Sao_Paulo").strftime("%d/%m/%Y %H:%M:%S")
    return params


# ----------------------------------------------------------------------------
# PROJEÇÕES (recebimento e expedição)
# ----------------------------------------------------------------------------
def _merge_params(df: pd.DataFrame, params: pd.DataFrame) -> pd.DataFrame:
    rota = params[params["nivel"] == "ROTA"][
        ["ORIGEM", "DESTINO_1", "spr_medio", "n_spr", "tt_medio_min", "n_tt"]
    ].rename(columns={c: c + "_r" for c in ["spr_medio", "n_spr", "tt_medio_min", "n_tt"]})
    dest = params[params["nivel"] == "DESTINO"][["DESTINO_1", "spr_medio", "tt_medio_min"]].rename(
        columns={"spr_medio": "spr_medio_d", "tt_medio_min": "tt_medio_min_d"}
    )
    return df.merge(rota, on=["ORIGEM", "DESTINO_1"], how="left").merge(dest, on="DESTINO_1", how="left")


def _pacotes(d: pd.DataFrame) -> pd.DataFrame:
    # SPR: rota (se >= MIN_TRIPS) -> média do destino -> 'Pacotes Planejados' da base
    spr = d["spr_medio_r"].where(d["n_spr_r"] >= MIN_TRIPS, d["spr_medio_d"])
    spr = spr.fillna(d["Pacotes Planejados"])
    d["pacotes"] = np.where(d["carregado"], d["total_orders"], spr)
    d["pacotes"] = pd.Series(d["pacotes"]).fillna(0).round(0)
    d["origem_pacotes"] = np.where(d["carregado"], "Real (total_orders)", "Estimado (SPR)")
    return d


def _finalizar(d: pd.DataFrame, col: str) -> pd.DataFrame:
    shifted = d[col] - pd.Timedelta(hours=CUTOFF_HOUR)
    d["cutoff"] = shifted.dt.date
    d["hora"] = d[col].dt.hour
    d["turno"] = np.select([d["hora"].between(6, 13), d["hora"].between(14, 21)], ["T1", "T2"], "T3")
    d["status"] = np.where(d["carregado"], "Carregado", "Aberto")
    return d


def project(df: pd.DataFrame, params: pd.DataFrame) -> pd.DataFrame:
    """Recebimento: hora de CHEGADA projetada (CPT + transit time)."""
    d = _pacotes(_merge_params(df, params))

    # Transit time: rota (se >= MIN_TRIPS) -> média do destino -> sem TT
    tt = d["tt_medio_min_r"].where(d["n_tt_r"] >= MIN_TRIPS, d["tt_medio_min_d"])
    tt_td = pd.to_timedelta(tt, unit="m")

    est_real = d["cpt_real"] + tt_td          # já saiu: saída real + TT
    est_plan = d["cpt_plan"] + tt_td          # não saiu: saída planejada + TT
    est = est_real.fillna(est_plan).fillna(d["eta_plan"])  # sem TT: ETA planejado
    d["chegada"] = d["eta_real"].fillna(est)

    d["fonte_chegada"] = np.select(
        [d["eta_real"].notna(), d["cpt_real"].notna() & tt.notna(), tt.notna()],
        ["Realizado", "CPT real + TT", "CPT plan + TT"],
        default="ETA planejado",
    )
    d = d[d["chegada"].notna()].copy()
    return _finalizar(d, "chegada")


def project_exp(df: pd.DataFrame, params: pd.DataFrame) -> pd.DataFrame:
    """Expedição: hora de SAÍDA = CPT realizado, ou CPT planejado se ainda não saiu.
    Sem transit time; os pacotes usam o SPR médio da rota."""
    d = _pacotes(_merge_params(df, params))
    d["saida"] = d["cpt_real"].fillna(d["cpt_plan"])
    d["fonte_saida"] = np.where(d["cpt_real"].notna(), "Realizado", "Planejado")
    d = d[d["saida"].notna()].copy()
    return _finalizar(d, "saida")

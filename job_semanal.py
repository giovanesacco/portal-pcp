"""
Job semanal: recalcula SPR e transit time (média simples por ORIGEM & DESTINO_1)
a partir das ~3 semanas do monitoring e SOBRESCREVE a aba db_index_monitoring.
"""
import json
import os

import common as cm


def main():
    gc = cm.get_client(json.loads(os.environ["GCP_SA_JSON"]))
    df = cm.prepare(cm.load_monitoring(gc))
    params = cm.compute_params(df)
    cm.write_params(gc, params)
    print(f"OK: {len(params)} linhas gravadas em {cm.PARAMS_TAB}")


if __name__ == "__main__":
    main()

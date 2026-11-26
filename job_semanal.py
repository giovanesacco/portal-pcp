import json
import os

import common as cm


def main():
    info = json.loads(os.environ["GCP_SA_JSON"])
    print("Robô em uso:", info.get("client_email"))
    gc = cm.get_client(info)
    df = cm.prepare(cm.load_monitoring(gc))
    params = cm.compute_params(df)
    cm.write_params(gc, params)
    print(f"OK: {len(params)} linhas gravadas em {cm.PARAMS_TAB}")


if __name__ == "__main__":
    main()

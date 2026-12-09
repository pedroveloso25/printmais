"""MVP (Entrega 7): página de sugestão de pedido gerada pelo próprio pipeline.

Uso:  python -m src.mvp [--fonte amostra|real]
  amostra -> docs/mvp/index.html     (versionado: dados 100% sintéticos)
  real    -> relatorios/real/mvp.html (ignorado pelo git: volumes reais por código)

A saída é um único HTML sem servidor nem dependência externa: abre com dois cliques e funciona
sem internet no Demo Day. Os dados vão embutidos como JSON; a página só faz contas de
apresentação (bobinas, piso, capacidade, ajuste do gestor). Nada é treinado no navegador.

Dois modos na mesma página:
  conferir  ago–set/2026: mesma tabela de features, população, partição e GB da E06
            (src/e06.py), com o que vendeu de verdade ao lado. A pinball que a página mostra
            é a do relatório;
  proximo   mês seguinte ao último mês fechado: o GB é retreinado com todos os meses fechados
            e a população inclui todos os códigos com venda até ali.
Entradas: só o que se sabe no fim do mês anterior (features defasadas de H = 1 mês, as mesmas
da E05/E06). O GB é treinado em τ = 0,6 / 0,75 / 0,9 e a página troca o τ sem retreinar.

Teto do modelo: um GB de árvores não prevê acima dos valores de folha que aprendeu. Códigos de
volume no topo ficam com a sugestão travada (ex.: a mesma sugestão em meses diferentes). Teste
por código: aumenta em 50% as features de volume (último mês, médias, máximo); se a previsão
sobe menos de 2% e o código está no quartil de cima das previsões, a página marca "no teto".
"""
import argparse
import json
import subprocess
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

from src import carregar, config as C, e06 as E, e06_decisao as D, modelo as M, preparar

TAUS = [0.6, C.QUANTIL_OPERACIONAL, 0.9]
N_HIST = 6                      # meses de histórico exibidos por código
CHOQUE_TETO, TOL_TETO = 1.5, 1.02   # volume +50% e a previsão sobe < 2% -> "no teto"
VOLUME = ["lag_1", "media_3", "max_3", "media_hist"]
# A amostra sintética vende poucos m² por mês: com a bobina média real (~58 m²) quase todo código
# cairia no piso de 30 e a tela não mostraria nada. Só na amostra, 1 bobina = 5 m² (avisado na tela).
M2_BOB_AMOSTRA = 5.0
TEMPLATE = C.RAIZ / "src" / "mvp_template.html"
SAIDA = {"amostra": C.RAIZ / "docs" / "mvp" / "index.html", "real": C.DIR_SAIDA_REAL / "mvp.html"}


# ---------------------------------------------------------------- modelos
def ajustar_gb(treino, tau):
    """Mesma busca da E06 (grade, CV temporal por mês, semente): mesmas previsões."""
    cv = list(M.splits_por_mes(treino[C.COL_MES], C.N_SPLITS_CV))
    gb = GradientBoostingRegressor(loss="quantile", alpha=tau, random_state=C.SEMENTE)
    est, params, _ = E.ajustar_busca(gb, C.GRADE_GB, treino, cv, tau)
    return est, params


def prever(treino, alvo):
    """Previsões em m² do GB e da regra atual, por τ; teto = maior previsão do modelo."""
    out, params = {}, {}
    for tau in TAUS:
        est, params[str(tau)] = ajustar_gb(treino, tau)
        p = np.clip(est.predict(alvo[E.X_COLS]), 0, None)
        choque = alvo[E.X_COLS].copy()
        choque[VOLUME] = choque[VOLUME] * CHOQUE_TETO
        p_choque = np.clip(est.predict(choque), 0, None)
        teto = (p_choque < TOL_TETO * p) & (p >= np.quantile(p, 0.75))
        out[str(tau)] = {"m2": p, "teto": teto}
    return out, params


# ---------------------------------------------------------------- tabelas
def tabela_proximo(fonte):
    """Features do mês seguinte ao último fechado (alvo desconhecido) + treino com todos os meses."""
    df, info = carregar.carregar_vendas(fonte)
    painel, _ = preparar.preparar_painel(df)          # população: venda em qualquer mês fechado
    prox = painel[C.COL_MES].max() + 1
    novos = pd.DataFrame({C.COL_SKU: painel[C.COL_SKU].unique(), C.COL_MES: prox,
                          C.COL_QTD: np.nan, "ruptura": False})
    # o alvo de `prox` é NaN e entra só como linha: as features usam shift(H), nunca o próprio mês
    f = M.construir_features(pd.concat([painel, novos], ignore_index=True),
                             M.carregar_produtos(info["fonte"])).rename(columns={C.COL_QTD: "y"})
    f = f[f["lag_1"].notna()].reset_index(drop=True)
    treino = f[f[C.COL_MES] < prox].reset_index(drop=True)
    alvo = f[f[C.COL_MES] == prox].reset_index(drop=True)
    return treino, alvo, painel


def descricoes(fonte):
    if fonte != "real":
        return {}
    p = pd.read_csv(C.DIR_BRUTO / C.ARQUIVO_PRODUTOS, sep=";", decimal=",", encoding="utf-8-sig")
    p = p[p["codigo"] == p["codigo_demanda"]]
    return dict(zip(p["codigo_demanda"].astype(str), p["descricao"].astype(str)))


def registros(alvo, prev, painel, mapa, media, desc, com_real):
    """Uma linha por código × mês, só com o que se sabia no fim do mês anterior (+ real, se conferir)."""
    hist = {s: g.set_index(C.COL_MES)[C.COL_QTD] for s, g in painel.groupby(C.COL_SKU)}
    linhas = []
    for i, r in alvo.iterrows():
        sku, mes = str(r[C.COL_SKU]), r[C.COL_MES]
        bob = float(mapa.get(sku, media))
        h = hist[r[C.COL_SKU]]
        h = h[h.index < mes].tail(N_HIST)
        lin = {
            "sku": sku, "mes": str(mes),
            "desc": desc.get(sku, f"Produto sintético {sku}" if not desc else sku),
            "linha": str(r["linha"]), "marca": str(r["marca"]), "acab": str(r["acabamento"]),
            "m2_bob": round(bob, 2), "bob_padrao": sku not in mapa,
            "hist": [[str(m), round(float(v) / bob, 1)] for m, v in h.items()],
            "regra_m2": round(float(r["media_3"]), 1),
            "x": {k: (None if pd.isna(r[k]) else round(float(r[k]) / bob, 1))
                  for k in ["lag_1", "media_3", "max_3", "media_hist"]},
            "n_meses": int(r["n_meses_hist"]),
            "gb_m2": {t: round(float(v["m2"][i]), 1) for t, v in prev.items()},
            "teto": {t: bool(v["teto"][i]) for t, v in prev.items()},
        }
        if com_real:
            lin["vendeu_bob"] = round(float(r["y"]) / bob, 1)
        linhas.append(lin)
    return linhas


def desempenho(teste, prev_tau):
    """Pinball relativa no teste em τ = 0,75: os números do quadro do relatório."""
    tau = C.QUANTIL_OPERACIONAL
    return {"regra": round(E.pinball_rel(teste["y"], teste["media_3"], tau), 1),
            "modelo": round(E.pinball_rel(teste["y"], prev_tau, tau), 1)}


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=C.RAIZ, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "?"


# ---------------------------------------------------------------- fluxo
def main(fonte):
    mapa, media = D.m2_por_bobina(fonte)
    if fonte != "real":
        media = M2_BOB_AMOSTRA
    desc = descricoes(fonte)

    # conferir: exatamente a partição da E06 (treino até o corte, teste = 2 meses seguintes)
    f, painel_t, _, _, corte = M.tabela_features(fonte)
    treino = f[f[C.COL_MES] <= corte].reset_index(drop=True)
    teste = f[f[C.COL_MES] > corte].reset_index(drop=True)
    prev_t, params_t = prever(treino, teste)
    conferir = registros(teste, prev_t, painel_t, mapa, media, desc, com_real=True)

    # próximo pedido: todos os meses fechados no treino
    treino_p, alvo_p, painel_p = tabela_proximo(fonte)
    prev_p, params_p = prever(treino_p, alvo_p)
    proximo = registros(alvo_p, prev_p, painel_p, mapa, media, desc, com_real=False)

    dados = {
        "fonte": fonte, "gerado_em": datetime.now().strftime("%d/%m/%Y %H:%M"), "commit": commit(),
        "taus": [str(t) for t in TAUS], "tau_padrao": str(C.QUANTIL_OPERACIONAL),
        "container_m2": C.M2_CONTAINER, "piso": C.PISO_BOBINAS, "m2_bob_padrao": round(media, 2),
        "corte_treino": str(corte), "ultimo_fechado": str(painel_p[C.COL_MES].max()),
        "proximo_mes": str(alvo_p[C.COL_MES].iloc[0]),
        "meses_conferir": sorted({r["mes"] for r in conferir}),
        "desempenho": desempenho(teste, prev_t[str(C.QUANTIL_OPERACIONAL)]["m2"]),
        "params": {"conferir": params_t, "proximo": params_p},
        "conferir": conferir, "proximo": proximo,
    }
    js = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DADOS__*/null", js)
    saida = SAIDA[fonte]
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(html, encoding="utf-8")
    d = dados["desempenho"]
    print(f"códigos: conferir {len({r['sku'] for r in conferir})}, próximo {len(proximo)} | "
          f"pinball rel. no teste (tau=0,75): regra {d['regra']}%, modelo {d['modelo']}%")
    print(f"Salvo em {saida.relative_to(C.RAIZ)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fonte", choices=["amostra", "real"], default="amostra")
    main(ap.parse_args().fonte)

"""Pipeline completo (Entrega 8): dado bruto -> modelos e avaliação -> aplicação, num comando.

Uso:  python -m src.pipeline [--fonte amostra|real]
  1. src.e06: carrega e trata os dados, monta o painel código × mês, roda o teste de vazamento,
     ajusta os baselines e os três modelos de quantil por CV temporal e avalia no teste
     -> relatorios/<fonte>/e06.json
  2. src.mvp: retreina o GB escolhido e gera a página de sugestão de pedido
     -> docs/mvp/index.html (amostra) ou relatorios/real/mvp.html (real)
O relatório final e o model card saem depois, com `python -m scripts.relatorio_final`.
"""
import argparse

from src import e06, mvp


def main(fonte):
    e06.main(fonte)
    mvp.main(fonte)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fonte", choices=["amostra", "real"], default="amostra")
    main(ap.parse_args().fonte)

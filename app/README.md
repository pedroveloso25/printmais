# Aplicação (MVP): sugestão de pedido de vinil

A aplicação é uma **página HTML única**, gerada pelo próprio pipeline. Ela abre com dois cliques,
sem servidor, sem instalação e sem internet. Nada é treinado no navegador: a página recebe as
previsões já calculadas e só faz as contas de apresentação (bobinas, mínimo por código,
capacidade do container e ajustes do gestor).

| Peça | Arquivo |
|---|---|
| Gerador (treina o GB e embute os dados) | `src/mvp.py` |
| Interface (HTML + CSS + JS, sem dependências) | `src/mvp_template.html` |
| Página gerada com a amostra sintética (versionada) | `docs/mvp/index.html` |
| Página gerada com os dados reais (não versionada) | `relatorios/real/mvp.html` |

## Como rodar
```bash
pip install -r requirements.txt
python -m src.mvp --fonte amostra    # ~2 min -> docs/mvp/index.html
python -m src.mvp --fonte real       # com a base em dados/bruto/ -> relatorios/real/mvp.html
```
Depois, abra o HTML gerado no navegador. Versão pública (dados sintéticos):
https://pedroveloso25.github.io/printmais/mvp/

Link direto para um caso: `index.html#conferir/2026-08/<código>`.

## O que a página faz
- **Próximo pedido:** o GB é retreinado com todos os meses fechados e prevê o mês seguinte.
- **Conferir ago/set:** mesma partição e mesmo GB do relatório, com o que vendeu ao lado.
- Controles: proteção contra falta (τ = 0,6 / 0,75 / 0,9), 1 ou 2 containers, mínimo por código.
- Explicação por código, sinais ("no teto do modelo", "sem venda há 3 meses", "histórico curto"),
  ajuste do gestor com motivo, exportação do pedido em CSV e o bloco de limitações na tela.

Na amostra, 1 bobina = 5 m² (a amostra vende poucos m² e quase tudo cairia no piso de 30).
A pasta `app/` só documenta a aplicação; o código fica em `src/` para usar o mesmo pipeline do
modelo.

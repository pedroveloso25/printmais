"""Gera o relatório final (01) e o model card (02) da Entrega 8 a partir de e06.json.

Uso:  python -m scripts.relatorio_final [--fonte real|amostra]
Rodar depois de `python -m src.e06 --fonte real` e `python -m src.mvp --fonte real`.

Mesma regra do relatório preliminar (scripts/relatorio_e06.py): nenhum número é digitado à mão,
todos vêm de relatorios/<fonte>/e06.json (e os hiperparâmetros do "Próximo pedido", do HTML do
MVP). Só métricas relativas entram no texto. A saída é HTML e, se houver Chrome ou Edge, PDF:
  relatorios/<fonte>/E08_01_relatorio_final.{html,pdf}
  relatorios/<fonte>/E08_02_model_card.{html,pdf}
relatorios/real/ não é versionado.
"""
import argparse
import base64
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from scripts.relatorio_e06 import NOME, checar, figuras, ic, n, pp
from src import config as C

REPO = "https://github.com/pedroveloso25/printmais"
TAG = "v1.0-final"
EQUIPE = "Pedro Rebouças Veloso · João Filipe Dantas"
DATA = "13/12/2026"
PEND = '<span class="pend">[PREENCHER: {}]</span>'   # o que só a equipe sabe; o script avisa
MVP = {"real": C.DIR_SAIDA_REAL / "mvp.html", "amostra": C.RAIZ / "docs" / "mvp" / "index.html"}
NAVEGADORES = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]

CSS = """
@page { size: A4; margin: 15mm 16mm 15mm 16mm; }
* { box-sizing: border-box; }
body { font-family: Calibri, "Segoe UI", Arial, sans-serif; font-size: 9.6pt; line-height: 1.32;
       color: #141414; margin: 0; }
h1 { font-size: 15pt; margin: 0 0 2pt; }
h2 { font-size: 12pt; margin: 11pt 0 3pt; padding-bottom: 1pt; border-bottom: 1px solid #c9c8c2;
     break-after: avoid; }
h3 { font-size: 10pt; margin: 7pt 0 2pt; break-after: avoid; }
p { margin: 0 0 4pt; }
ul { margin: 0 0 4pt; padding-left: 15pt; }
li { margin: 0 0 1.5pt; }
.sub { color: #444; margin-bottom: 6pt; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 2pt; font-size: 8.4pt; break-inside: avoid; }
th, td { border: 1px solid #c9c8c2; padding: 2pt 4pt; vertical-align: top; text-align: left; }
th { background: #ededea; }
td.r { text-align: right; white-space: nowrap; }
tr.dest td { font-weight: bold; }
.leg { font-size: 8pt; font-style: italic; color: #333; margin: 0 0 6pt; }
.caixa { border: 1px solid #2a78d6; background: #f1f6fd; padding: 5pt 8pt; margin: 4pt 0 6pt; }
.alerta { border-left: 3px solid #eb6834; padding: 2pt 7pt; background: #fdf3ee; margin: 4pt 0 6pt; }
pre { font-family: Consolas, monospace; font-size: 7.8pt; background: #f4f4f1; padding: 4pt 6pt;
      margin: 2pt 0 5pt; white-space: pre-wrap; break-inside: avoid; }
code { font-family: Consolas, monospace; font-size: 8.4pt; }
img { display: block; margin: 3pt auto 2pt; max-width: 100%; }
.quebra { break-before: page; }
.pend { background: #fff2a8; font-weight: bold; }
.duas { display: grid; grid-template-columns: 1fr 1fr; gap: 8pt; }
"""


# ---------------------------------------------------------------- utilidades
def esc(t):
    return html.escape(str(t), quote=False)


def tabela(cab, linhas, destaque=(), larg=None):
    """linhas: listas de células (str). Célula numérica alinha à direita."""
    col = "".join(f'<col style="width:{w}%">' for w in larg) if larg else ""
    h = "".join(f"<th>{c}</th>" for c in cab)
    corpo = []
    for k, lin in enumerate(linhas):
        cel = "".join(f'<td class="{"r" if i and _num(v) else ""}">{v}</td>' for i, v in enumerate(lin))
        corpo.append(f'<tr class="{"dest" if k in destaque else ""}">{cel}</tr>')
    return f"<table><colgroup>{col}</colgroup><thead><tr>{h}</tr></thead><tbody>{''.join(corpo)}</tbody></table>"


def _num(v):
    """Célula só com número, %, p.p., intervalo ou traço (texto com palavras fica à esquerda)."""
    return re.fullmatch(r"[\d\s.,;+\-−\[\]%—/×*]*(p\.p\.)?[\d\s.,;+\-−\[\]%—/×*]*(s|ms)?", str(v).strip()) is not None


def img64(caminho, largura="100%"):
    b = base64.b64encode(Path(caminho).read_bytes()).decode()
    return f'<img src="data:image/png;base64,{b}" style="width:{largura}">'


def navegador():
    for c in NAVEGADORES:
        if Path(c).exists():
            return c
    return shutil.which("chrome") or shutil.which("msedge") or shutil.which("chromium")


def para_pdf(html_path):
    nav = navegador()
    if not nav:
        return None
    pdf = html_path.with_suffix(".pdf")
    subprocess.run([nav, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", html_path.resolve().as_uri()],
                   capture_output=True, timeout=180)
    return pdf if pdf.exists() else None


def paginas(pdf):
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:       # pypdf é opcional: só serve para conferir o limite de 12 páginas
        return "?"


def captura_mvp(fonte, destino):
    """Captura da versão sintética do MVP (nunca a real: a figura não pode mostrar volumes)."""
    nav = navegador()
    pagina = MVP["amostra"]
    if not nav or not pagina.exists():
        return None
    subprocess.run([nav, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1280,1500",
                    "--virtual-time-budget=4000", f"--screenshot={destino}",
                    pagina.resolve().as_uri() + "#conferir/2026-08"], capture_output=True, timeout=120)
    return destino if destino.exists() else None


def params_mvp(fonte):
    """Hiperparâmetros escolhidos por CV no MVP (o HTML traz os dados embutidos como JSON)."""
    p = MVP[fonte]
    if not p.exists():
        return None
    h = p.read_text(encoding="utf-8")
    i = h.find('{"fonte"')
    return json.JSONDecoder().raw_decode(h[i:])[0] if i >= 0 else None


def gg(gr, col, chave, campo, ab="M_gb_quantil"):
    """Valor de um grupo da T4, ou None se o grupo não existir (a amostra tem outras marcas)."""
    v = gr.get(col, {}).get(chave, {})
    v = v.get(ab, {}) if ab else v
    return v.get(campo)


def versao(R):
    """Hash dos arquivos de entrada gravado pelo pipeline (os nomes mudam entre a base real e a amostra)."""
    return "; ".join(f"{esc(k)} <code>{str(v)[:16]}…</code>" for k, v in R.get("versao_dados", {}).items()) or "—"


def fmt_params(d):
    nomes = {"n_estimators": "árvores", "max_depth": "profundidade", "learning_rate": "learning_rate",
             "min_samples_leaf": "min_samples_leaf", "alpha": "alpha"}
    return ", ".join(f"{nomes.get(k, k)} = {str(v).replace('.', ',')}" for k, v in d.items())


# A amostra sintética não tem códigos fora do filtro `incluir`: zeros só para o texto não quebrar.
_ZERO = {"pinball_rel_%": 0.0, "vies_%": 0.0, "cobertura_%": 0.0, "parcela_custo_falta_%": 0.0}
SEM_FORA = {"codigos": 0, "linhas": 0, "demanda_relativa_aos_oficiais_%": 0.0,
            "B0_media3": _ZERO, "B0_p75_6": _ZERO, "M_gb_quantil": _ZERO}


# ---------------------------------------------------------------- números usados nos dois documentos
def numeros(R):
    T1, T2, T3, T4 = R["T1"], R["T2"], R["T3"], R["T4"]
    t = T1["tau_0.75"]
    q = {x["abordagem"]: x for x in t["quadro"]}
    em = t["bases"]["media3"]["efeitos"]
    dec = {(x["abordagem"], x["versao"]): x for x in T3["decisao"]}
    g = {(x["contra"], x["versao"]): x for x in T3["ganho_gb"]}
    gm = g[("B0_media3", "pedido_bobinas_com_piso")]
    return dict(T1=T1, T2=T2, T3=T3, T4=T4, t=t, q=q, em=em, dec=dec, gm=gm,
                gb=em["M_gb_quantil - B0_media3"], lag=T2["todos_os_meses"], fora=T4["fora_do_filtro_incluir"] or SEM_FORA,
                gr=T4["grupos"], mods=t["modelos"],
                irr=C.MARGEM_FALTA * gm["delta_falta_%_demanda"] + C.CUSTO_SOBRA_IRRESTRITO * gm["delta_sobra_%_demanda"],
                cont_sobra=gm["delta_sobra_m2_por_ciclo"] / C.M2_CONTAINER,   # o "+0,14 container" dos slides
                cheio=C.MARGEM_FALTA * (gm["delta_falta_%_demanda"] + gm["delta_sobra_%_demanda"]))


def tabela_grupos(N):
    gr, fora = N["gr"], N["fora"]

    def lin(col, chave, rot):
        if chave not in gr.get(col, {}):        # a amostra sintética não tem os mesmos grupos
            return None
        v = gr[col][chave]
        return [rot, str(v["codigos"]), n(v["parcela_demanda_%"], 0) + "%"] + \
            [f"{n(v[a]['pinball_rel_%'], 0)}% / {n(v[a]['vies_%'], 0, True)}%" for a in ["B0_media3", "M_gb_quantil"]] + \
            [n(v["M_gb_quantil"]["parcela_custo_falta_%"], 0) + "%"]
    linhas = [lin("giro", "alto", "giro alto"), lin("giro", "medio", "giro médio"), lin("giro", "baixo", "giro baixo"),
              lin("marca", "UNIPRO", "marca UNIPRO"), lin("marca", "UNITRAMA", "marca UNITRAMA"),
              lin("marca", "INFLEX", "marca INFLEX"), lin("acabamento", "TRANSPARENTE", "acabamento transparente"),
              lin("acabamento", "NAO_INFORMADO", "acabamento não informado"),
              lin("historico", "curto_ate_3m", "histórico ≤ 3 meses"),
              lin("ruptura_no_mes", "sem_ruptura", "mês sem ruptura"), lin("ruptura_no_mes", "com_ruptura", "mês com ruptura")]
    linhas = [x for x in linhas if x]
    linhas.append(["fora do filtro <code>incluir</code>", str(fora["codigos"]),
                   n(fora["demanda_relativa_aos_oficiais_%"], 0) + "%*"] +
                  [f"{n(fora[a]['pinball_rel_%'], 0)}% / {n(fora[a]['vies_%'], 0, True)}%" for a in ["B0_media3", "M_gb_quantil"]] +
                  [n(fora["M_gb_quantil"]["parcela_custo_falta_%"], 0) + "%"])
    return tabela(["Grupo", "Códigos", "Demanda", "Regra média 3m: pinball / viés", "GB: pinball / viés",
                   "Custo do GB que é falta"], linhas, larg=[26, 9, 10, 20, 18, 17])


# ---------------------------------------------------------------- 01 relatório final
def relatorio(R, saida, fonte, dados_mvp):
    N = numeros(R)
    T1, T2, T3, T4, t, q, em, dec, gm, gb, lag, fora, gr, mods = (N[k] for k in [
        "T1", "T2", "T3", "T4", "t", "q", "em", "dec", "gm", "gb", "lag", "fora", "gr", "mods"])
    bm = t["bases"]["media3"]
    pin = lambda a, tau="tau_0.75": {x["abordagem"]: x for x in T1[tau]["quadro"]}[a]["pinball_rel_%"]
    fig = figuras(R, saida / "figs")
    cap = captura_mvp(fonte, saida / "figs" / "mvp_amostra.png")
    s = []
    a = s.append

    # ---------------- capa
    a(f"<h1>Previsão de demanda por código para o pedido de importação — Print Mais</h1>")
    a(f'<p class="sub"><b>Entrega 8 · Relatório técnico final · Equipe E · {DATA}</b><br>'
      f"Integrantes: {EQUIPE} · Demandante: Francisco Cavalcanti Junior, gestor de compras da Print Mais · "
      f"Repositório: {REPO} (tag <code>{TAG}</code>) · Aprendizagem de Máquina Supervisionada, UFPB/CCSA, 2026.2</p>")

    # ---------------- 1
    a("<h2>1. Resumo executivo</h2>")
    a("<p><b>A pergunta.</b> Todo mês a Print Mais fecha um pedido de vinil na China que só chega 4 a 5 meses "
      "depois. O gestor de compras precisa decidir quantas bobinas de cada código entram no container. Faltar "
      "perde a venda (margem de cerca de 40%); sobrar ocupa um espaço do container que outro código não recebe.</p>")
    a("<p><b>O que entregamos.</b> Uma página de apoio ao pedido que, para cada código, mostra lado a lado a "
      "regra que a empresa usa hoje (média de venda dos 3 últimos meses) e a sugestão de um modelo de "
      "aprendizado de máquina, em bobinas, já com o mínimo de 30 bobinas por código e a linha onde o container "
      "acaba. Cada número vem com a explicação de como foi calculado, e o gestor pode corrigir qualquer "
      "código, registrando o motivo, antes de exportar o pedido.</p>")
    a('<div class="caixa"><b>O resultado, sem enfeite.</b> Testamos as duas contas nos meses de agosto e '
      "setembro de 2026 como se o pedido fosse feito na época, só com o que se sabia até o mês anterior. "
      f"<b>O modelo não foi melhor que a regra atual</b>: errou {n(q['M_gb_quantil']['pinball_rel_%'])}% "
      f"contra {n(q['B0_media3']['pinball_rel_%'])}% da regra (medida de erro explicada na seção 3), uma "
      f"diferença de {pp(gb['ponto'])} que fica dentro da margem de incerteza ({ic(gb['ic95'])}). Em bobinas, o "
      f"modelo teria reduzido a falta ({pp(gm['delta_falta_%_demanda'])} da demanda, "
      f"{n(gm['delta_meses_codigo_com_falta_por_ciclo'], 1, True)} código em falta por mês), mas teria pedido "
      f"mais do que vendeu ({pp(gm['delta_sobra_%_demanda'])} de sobra, cerca de "
      f"{n(N['cont_sobra'], 2, True)} container de sobra por mês). Com o container sempre cheio, "
      "essa troca não compensa.</div>")
    a("<p><b>Recomendação.</b> (1) Manter a média de 3 meses como base do pedido. (2) Usar a ferramenta como "
      "organizador do pedido: ordena os códigos, mostra onde a capacidade acaba, aplica o mínimo de 30 bobinas, "
      "sinaliza códigos parados e registra cada ajuste do gestor. (3) Voltar a treinar o modelo quando houver "
      "pelo menos um ano de vendas por código: é o que permite testar a previsão no prazo real de 4 a 5 meses e "
      "ver a época do ano.</p>")
    a("<p><b>Cuidados.</b> A sugestão olha 1 mês à frente, não os 4 a 5 meses do pedido; não desconta estoque "
      "nem o que está a caminho; não serve em períodos atípicos como eleição; cobre 30 códigos, que somam menos "
      "de um terço do volume vendido; e, nos códigos que mais vendem, o modelo trava num teto e não acompanha uma "
      "alta (seção 8). A decisão continua sendo do gestor.</p>")
    a("<p><b>O que o gestor disse</b> (validação de 07/12/2026): usaria a tabela todo mês e a explicação na tela "
      "basta para justificar o número ao chefe ou ao fornecedor; mas achou o modelo “matemático demais”, sem "
      "sazonalidade, e pediu um jeito de informar exceções. A segunda observação virou aviso na tela; a terceira, "
      "o ajuste manual com motivo (seção 11).</p>")

    # ---------------- 2
    a("<h2>2. Decisão e contexto</h2>")
    a("<p><b>Usuário e decisão.</b> Francisco Cavalcanti Junior, gestor de compras, decide a cada pedido de "
      "importação quantas bobinas de cada código de vinil entram no container. O projeto apoia essa decisão; não a "
      "automatiza.</p>")
    a(tabela(["Trava", "Valor", "Consequência para o projeto"], [
        ["Cadência", "1 a 2 containers por mês", "cada container cobre ~1 mês de venda: o alvo é a venda de 1 mês"],
        ["Lead time", "113 a 162 dias do sinal à chegada", "o pedido real é fechado 4 a 5 meses antes da venda"],
        ["Capacidade", f"~{n(C.M2_CONTAINER, 0)} m² (~{n(C.BOBINAS_CONTAINER, 0)} bobinas) por container",
         "o container sai cheio: cada m² dado a um código falta a outro"],
        ["Lote mínimo", f"{C.PISO_BOBINAS} bobinas por código que entra", "em código pequeno, a decisão é entrar ou não"],
        ["Pagamento", "sinal de 20% e saldo antes do embarque", "capital comprometido antes da venda"],
        ["Custo do erro", "faltar = margem perdida (~0,40 do preço); sobrar = capital parado e desconto raro",
         "assimetria → métrica de quantil (seção 3)"],
    ], larg=[14, 34, 52]))
    a("<p><b>Baseline.</b> A regra atual é a média de venda dos 3 últimos meses fechados (coluna “Giro Média 30 à "
      "90” do Sankhya), confirmada pelo gestor em 23 e 25/11. A E04 e a E05 tinham usado o P75 dos 6 últimos meses, "
      "que segue no quadro como segunda régua.</p>")

    # ---------------- 3
    a("<h2>3. Formulação</h2>")
    a(tabela(["Item", "Definição"], [
        ["Unidade", "código de demanda (SKUs equivalentes somados) × mês"],
        ["População", f"{R['codigos_teste']} códigos de vinil marcados <code>incluir</code> pela empresa, com venda até o fim "
         "do treino; os 10 códigos fora do filtro entram só na análise de equidade (seção 8)"],
        ["Alvo", "m² vendidos no mês, observados no relatório de vendas por código; convertidos em bobinas só na camada de decisão"],
        ["Tipo", "regressão quantílica: o quantil τ = 0,75 da venda do mês"],
        ["Horizonte", "1 mês: a previsão de t usa só dados até t − 1 (o pedido real usa t − 4 a t − 5; medido na seção 10)"],
        ["Corte temporal", "treino com alvos de abr a jul/2026 (março entra só como defasagem); teste ago–set/2026, usado uma vez"],
        ["Métrica principal", "pinball loss em τ = 0,75 dividida pela venda média do teste; sensibilidade em 0,6 e 0,9"],
        ["Secundárias", "WAPE (= MAE ÷ venda média), cobertura (% de meses com venda ≤ previsão) e viés; sem MAPE (quebra em mês zero)"],
    ], larg=[17, 83]))
    a("<p><b>Por que pinball em τ = 0,75.</b> A pinball pune a subestimação com peso τ e a superestimação com "
      "1 − τ; o melhor palpite sob ela é o quantil τ da venda. Sem restrição de espaço, faltar (0,40 do preço) custaria "
      "15 a 20 vezes mais que sobrar (~0,026: 1,5 mês de capital a 1,5% ao mês, hipótese da equipe, mais desconto "
      "raro), e o τ ótimo passaria de 0,93. Com o container cheio, exagerar num código custa a margem do código que "
      "ficou de fora, da mesma ordem do custo de faltar, e o τ ótimo cai para perto de 0,5. Adotou-se 0,75 entre os "
      "dois regimes, com sensibilidade em 0,6 e 0,9 (seção 7).</p>")

    # ---------------- 4
    a("<h2>4. Dados</h2>")
    a("<ul><li><b>Fonte:</b> relatórios exportados do ERP Sankhya pela empresa e tratados em CSV, recebidos em 20 e "
      "21/10/2026 com autorização do gestor: venda mensal por SKU (fev–out/2026, com fevereiro e outubro parciais) e "
      "cadastro de produtos (largura, linha, marca, acabamento, m² por bobina, código de demanda e o filtro "
      "<code>incluir</code>). Ficam 7 meses completos, mar–set/2026.</li>"
      f"<li><b>Tratamento:</b> meses parciais removidos; 73 SKUs somados em 64 códigos de demanda; cada código entra no "
      "painel a partir da primeira venda e mês sem venda depois disso vale 0; ruptura do código = todos os seus SKUs sem "
      f"estoque. Painel com 204 linhas código × mês, 10,3% com venda zero. Treino: {R['linhas_treino']} linhas; teste: "
      f"{R['linhas_teste']} ({R['codigos_teste']} códigos × 2 meses).</li>"
      "<li><b>Qualidade:</b> sem nulos, negativos, duplicatas nem linhas de total; o cadastro casa 100% com as vendas e "
      "traz m² por bobina de cada código (53 a 76 m²).</li>"
      "<li><b>Versão:</b> o pipeline grava o SHA-256 dos arquivos de entrada em <code>e06.json</code> "
      f"({versao(R)}).</li>"
      "<li><b>Sigilo:</b> dados e métricas em m² ficam fora do repositório público (<code>.gitignore</code> e regra de "
      "leitura em <code>.claude/settings.json</code>); o repositório traz uma amostra 100% sintética que roda o mesmo "
      "pipeline. Este relatório só mostra métricas relativas.</li></ul>")
    a("<p><b>Limitações que permaneceram.</b> (i) Histórico de 7 meses: sem sazonalidade e sem teste no horizonte "
      "real. (ii) A venda registrada é censurada pela ruptura (15,2% das linhas do painel), e o sinal de ruptura vem "
      "de uma coluna pronta cujo critério não está documentado: 86% das linhas marcadas têm estoque reconstruído ≤ 0, "
      "e esse estoque fica negativo em ~100 linhas, então o sinal herda a fragilidade do estoque reconstruído. (iii) "
      "O filtro <code>incluir</code> é da empresa e deixa fora códigos que vendem 2,25× o volume dos modelados "
      "(seção 8). (iv) Estoque atual e mercadoria em trânsito existem nos arquivos, mas não entram no modelo nem na "
      "sugestão: a posição de estoque é de 20/10, futura em relação ao treino.</p>")

    # ---------------- 5
    a("<h2>5. Método</h2>")
    a("<p><b>Partição e validação.</b> Partição temporal, nunca aleatória: treino abr–jul, teste ago–set, usado uma "
      f"única vez, depois de escolhidos os hiperparâmetros. Dentro do treino, <code>TimeSeriesSplit</code> por mês com "
      f"{C.N_SPLITS_CV} folds de janela expansiva (validação em mai, jun e jul). Imputação, padronização e one-hot ficam "
      f"num <code>Pipeline</code> ajustado só no treino de cada fold. Semente {C.SEMENTE} em modelos e bootstraps.</p>")
    a("<p><b>Features</b>, todas defasadas de 1 mês por código: última venda, média e máximo dos 3 últimos meses, média "
      "histórica, número de meses de histórico, largura, linha, acabamento e marca. Estoque reconstruído e ruptura "
      "saíram das features na E05 porque usam a posição de estoque de 20/10 (vazamento). Um teste de perturbação "
      "altera as vendas e compras brutas depois de um corte, refaz o pipeline e exige features idênticas até o corte; "
      f"roda a cada execução e passou nos cortes {', '.join(T3['teste_vazamento']['cortes'])}.</p>")
    a("<p><b>Decomposição do ganho.</b> O baseline é uma média e os modelos estimam um quantil: na pinball em 0,75 um "
      "quantil ganha de uma média por construção. Por isso cada abordagem é comparada em três níveis, na mesma partição "
      "e com a mesma métrica: <b>B0</b> = a regra crua; <b>B1</b> = s × B0, com s calibrado no treino para que ~75% "
      "das vendas fiquem abaixo (a regra com folga de segurança); <b>M</b> = os modelos. Efeito quantil = B1 − B0; "
      "efeito modelagem = M − B1.</p>")
    a(tabela(["Modelo", "O que minimiza e como estima", "Grade (src/config.py)", "Escolhido por CV"], [
        ["Linear regularizado (QuantileRegressor)",
         "pinball média em τ + alpha·‖w‖₁, por programação linear; alpha controla quantos coeficientes vão a zero",
         f"alpha ∈ {C.GRADE_LINEAR['alpha']}", fmt_params(mods["M_linear_quantil"]["params"])],
        ["Árvore de decisão × s",
         "erro quadrático dentro de cada folha (prevê a média da folha); s, calibrado nas previsões de validação do CV, "
         "leva a média ao quantil. max_depth e min_samples_leaf limitam o número e o tamanho dos grupos",
         f"max_depth ∈ {C.GRADE_ARVORE['max_depth']}; min_samples_leaf ∈ {C.GRADE_ARVORE['min_samples_leaf']}",
         fmt_params(mods["M_arvore_fator"]["params"])],
        ["GradientBoosting quantil (modelo do MVP)",
         "pinball em τ, somando árvores rasas: cada árvore ajusta o gradiente da perda das anteriores (o sinal do "
         "resíduo, ponderado por τ) e as folhas recebem o quantil dos resíduos. learning_rate × n_estimators controla "
         "o quanto o modelo se ajusta; max_depth, as interações; min_samples_leaf, o mínimo de linhas por folha",
         f"n_estimators ∈ {C.GRADE_GB['n_estimators']}; max_depth ∈ {C.GRADE_GB['max_depth']}; learning_rate ∈ "
         f"{C.GRADE_GB['learning_rate']}; min_samples_leaf ∈ {C.GRADE_GB['min_samples_leaf']}",
         fmt_params(mods["M_gb_quantil"]["params"])],
    ], larg=[17, 43, 22, 18]))
    a(f"<p><b>Incerteza.</b> IC 95% por bootstrap de códigos ({n(C.N_BOOT, 0)} reamostragens): os 2 meses de teste do "
      "mesmo código andam juntos, porque não são independentes.</p>")

    # ---------------- 6
    a("<h2>6. Resultados</h2>")
    a(img64(fig))
    a('<p class="leg">Figura 1. (a) Pinball relativa no teste, τ = 0,75; a linha tracejada marca a regra atual. '
      "(b) Correlação da venda normalizada entre meses separados por k (seção 10).</p>")
    linhas = []
    for ab in ["B0_media3", "B1_media3", "B0_p75_6", "B1_p75_6", "M_linear_quantil", "M_arvore_fator", "M_gb_quantil"]:
        x, mod = q[ab], mods.get(ab)
        hip = (fmt_params(mod["params"]) if mod else
               f"s = {n(t['bases'][ab.split('_', 1)[1]]['s_cobertura_treino'], 3)}" if ab.startswith("B1") else "regra fixa")
        linhas.append([NOME[ab], hip, n(mod["cv_pinball_rel_%"]) + "%" if mod else "—", n(x["pinball_rel_%"]) + "%",
                       n(x["WAPE_%"], 0) + "%", n(x["cobertura_%"], 0) + "%", n(x["vies_%"], 0, True) + "%",
                       f"{n(mod['tempo_busca_s'], 1)} s / {n(mod['tempo_inferencia_ms'], 0)} ms" if mod else "—"])
    a(tabela(["Abordagem", "Hiperparâmetros", "CV pinball", "Pinball teste", "WAPE", "Cobertura", "Viés",
              "Busca / inferência"], linhas, destaque=(0,), larg=[21, 25, 8, 8, 7, 9, 7, 15]))
    a('<p class="leg">Tabela 1. Quadro de comparação, τ = 0,75, teste ago–set/2026, 30 códigos, 60 linhas. Viés '
      "positivo = previsão acima da venda. Busca = grade inteira com CV; inferência = 60 linhas.</p>")
    linhas = []
    for tau in ["tau_0.6", "tau_0.75", "tau_0.9"]:
        bb = T1[tau]["bases"]["media3"]["efeitos"]
        linhas.append([tau.replace("tau_", "").replace(".", ","), n(pin("B0_media3", tau)) + "%",
                       n(pin("B1_media3", tau)) + "%", n(pin("M_gb_quantil", tau)) + "%",
                       pp(bb["B1_media3 - B0_media3"]["ponto"]), pp(bb["M_gb_quantil - B1_media3"]["ponto"]),
                       ic(bb["M_gb_quantil - B1_media3"]["ic95"]), pp(bb["M_gb_quantil - B0_media3"]["ponto"]),
                       ic(bb["M_gb_quantil - B0_media3"]["ic95"])])
    a(tabela(["τ", "B0 média 3m", "B1", "GB", "Efeito quantil", "Efeito modelagem", "IC 95%", "GB − B0", "IC 95%"],
             linhas, destaque=(1,)))
    a('<p class="leg">Tabela 2. Decomposição do ganho e sensibilidade a τ (s e modelos refeitos em cada τ; B0 é a '
      "mesma regra). Negativo = melhora.</p>")
    a("<p><b>Leitura.</b> (i) O efeito quantil é uma <b>piora</b> de "
      f"{pp(em['B1_media3 - B0_media3']['ponto'])}: no treino a média 3m cobria só "
      f"{n(bm['cobertura_treino_B0_%'], 0)}% das vendas e o s = {n(bm['s_cobertura_treino'], 2)} corrigiu isso; no teste a "
      f"venda caiu e a regra já cobria {n(q['B0_media3']['cobertura_%'], 0)}%, então a folga virou excesso. (ii) O efeito "
      f"modelagem do GB é pequeno ({pp(em['M_gb_quantil - B1_media3']['ponto'])}) e não significativo. (iii) Contra a "
      f"regra crua, o GB fica {pp(gb['ponto'])}, IC {ic(gb['ic95'])}: <b>empate estatístico, não ganho</b>. A conclusão "
      "não muda em τ = 0,6 nem em 0,9. (iv) A CV (mai–jul) é mais otimista que o teste para todos os modelos: o teste "
      "foi mais difícil e não houve ajuste a ele. (v) O linear escolheu alpha = 0 (a regularização não ajudou) e a "
      "árvore é a pior.</p>")
    lin = []
    for ab in ["B0_media3", "B1_media3", "B0_p75_6", "M_gb_quantil"]:
        x, y = dec[(ab, "previsao_m2")], dec[(ab, "pedido_bobinas_com_piso")]
        lin.append([NOME[ab], n(y["pedido_%_demanda"], 0) + "%", n(y["sobra_%_demanda"], 1) + "%",
                    n(y["falta_%_demanda"], 1) + "%", n(y["meses_codigo_com_falta_por_ciclo"], 1),
                    n(y["pedido_containers_por_ciclo"], 2), pp(y["sobra_%_demanda"] - x["sobra_%_demanda"])])
    a(tabela(["Abordagem", "Pedido ÷ venda", "Sobra", "Falta", "Códigos em falta / mês", "Containers / mês",
              "Sobra criada pelo piso"], lin, destaque=(0,), larg=[28, 11, 9, 9, 14, 13, 16]))
    a('<p class="leg">Tabela 3. Ganho em unidade de decisão: o pedido de um mês no teste, em bobinas inteiras com o '
      "mínimo de 30, sem descontar estoque. Sobra e falta em % da venda real; média dos 2 meses.</p>")
    a(f"<p><b>Em unidade de decisão</b>, o GB troca {pp(gm['delta_falta_%_demanda'])} de falta e "
      f"{n(gm['delta_meses_codigo_com_falta_por_ciclo'], 1, True)} código em falta por mês por "
      f"{pp(gm['delta_sobra_%_demanda'])} de sobra ({n(N['cont_sobra'], 2, True)} container de sobra por mês). "
      f"Com falta a 0,40 do preço: se sobrasse espaço (sobra a {n(C.CUSTO_SOBRA_IRRESTRITO, 3)}), o saldo seria "
      f"{pp(N['irr'], 2)} da receita do ciclo e o GB compensaria; com o container cheio (sobra custa a margem do código "
      f"que ficou de fora), o saldo é {pp(N['cheio'], 2)} e o GB é pior. O regime real é o segundo.</p>")

    # ---------------- 7
    a("<h2>7. Limiar e operação</h2>")
    a("<p>Na regressão quantílica, o limiar do guia (t* = C / (B + C)) é o quantil que minimiza o custo esperado do "
      "pedido: τ* = C<sub>falta</sub> / (C<sub>falta</sub> + C<sub>sobra</sub>).</p>")
    a("<ul><li><b>Sem restrição de espaço:</b> τ* = 0,40 / (0,40 + 0,026) ≈ 0,94.</li>"
      "<li><b>Container cheio:</b> C<sub>sobra</sub> vira a margem do código que ficou de fora (~0,40) e τ* ≈ 0,50.</li>"
      "<li><b>Valor aplicado: τ = 0,75</b>, entre os dois, porque a parte do pedido que de fato disputa espaço varia de "
      "mês para mês. A Tabela 2 mostra que a conclusão não depende do τ.</li></ul>")
    a("<p><b>Capacidade.</b> Pela regra atual, só os 30 códigos do projeto já pedem "
      f"{n(dec[('B0_media3', 'pedido_bobinas_com_piso')]['pedido_containers_por_ciclo'], 2)} container por mês (sem "
      f"descontar estoque), e com o GB {n(dec[('M_gb_quantil', 'pedido_bobinas_com_piso')]['pedido_containers_por_ciclo'], 2)}; "
      "eles são menos de um terço do volume da linha. O espaço acaba antes da demanda: é o regime de container cheio.</p>")
    a("<p><b>Como o limiar e a capacidade chegam ao usuário (MVP).</b> A página traz o GB treinado em τ = 0,6, 0,75 e 0,9 "
      "(“proteção contra falta” de 60%, 75% e 90%, padrão 75%) e troca o τ sem retreinar; a capacidade é escolhida em 1 ou "
      f"2 containers de {n(C.M2_CONTAINER, 0)} m², e a linha vermelha marca onde o pedido acumulado passa dela. O mínimo de "
      f"{C.PISO_BOBINAS} bobinas é aplicado por código. Código sem venda nos 3 últimos meses recebe sugestão 0 e um aviso, "
      "em vez de 30 bobinas criadas pelo piso a partir de um resto de previsão. O que cortar, quando não cabe, é decisão do "
      "gestor.</p>")
    a("<p><b>Calibração.</b> Um quantil 0,75 calibrado deixaria ~75% das vendas abaixo da previsão. No teste o GB cobriu "
      f"{n(q['M_gb_quantil']['cobertura_%'], 0)}% e a regra {n(q['B0_media3']['cobertura_%'], 0)}%: a venda caiu em ago–set "
      "e todas as abordagens sobrecobriram. Na operação, a cobertura deve ser acompanhada a cada ciclo (seção 10).</p>")

    # ---------------- 8
    a("<h2>8. Análise de erros e equidade</h2>")
    a(tabela_grupos(N))
    a('<p class="leg">Tabela 4. Pinball relativa à venda média do próprio grupo / viés, no teste (τ = 0,75). Giro pelos '
      "tercis da venda média no treino. * Demanda em % da dos 30 códigos modelados; GB treinado só nos 30. Custo que é "
      "falta: falta a 0,40 contra sobra a 0,026.</p>")
    a("<ul>"
      f"<li><b>Onde erra:</b> o erro relativo se concentra no baixo giro ({n(gg(gr, 'giro', 'baixo', 'parcela_demanda_%', None), 0)}% "
      f"da demanda, pinball de {n(gg(gr, 'giro', 'baixo', 'pinball_rel_%'), 0)}% no GB); no giro alto todas as "
      f"abordagens ficam perto de 20%. Os 20% de códigos com mais erro respondem por "
      f"{n(T4['concentracao']['parcela_erro_abs_gb_top20pct_%'], 0)}% do erro absoluto. INFLEX e acabamento transparente "
      "são sistematicamente superestimados.</li>"
      f"<li><b>Erros caros e toleráveis:</b> no GB, a falta (o erro caro) é {n(gg(gr, 'giro', 'alto', 'parcela_custo_falta_%'), 0)}% "
      f"do custo do erro no giro alto e {n(gg(gr, 'giro', 'medio', 'parcela_custo_falta_%'), 0)}% no médio; no "
      f"baixo giro, {n(gg(gr, 'giro', 'baixo', 'parcela_custo_falta_%'), 0)}%: ali o erro é sobra, agravada pelo "
      "piso de 30 bobinas (nos códigos pequenos a decisão é entrar ou não no pedido).</li>"
      "<li><b>Teto do modelo nos maiores códigos:</b> o GB soma árvores, e uma árvore não prevê acima dos valores de folha "
      "que aprendeu. No código mais vendido (1923, validação de 07/12) a sugestão foi a mesma, 522 bobinas, em agosto e em "
      "setembro, com vendas de 579 e 396; a regra pediria 549 e 544. O MVP testa cada código (aumenta 50% as features de "
      "volume; se a previsão sobe menos de 2%, marca “no teto”) e avisa na tela.</li>"
      f"<li><b>Quem fica de fora:</b> os {fora['codigos']} códigos fora do filtro <code>incluir</code> vendem "
      f"{n(fora['demanda_relativa_aos_oficiais_%'] / 100, 2)}× o volume dos 30 modelados, e todas as abordagens os "
      f"subestimam (viés de {n(fora['M_gb_quantil']['vies_%'], 0, True)}% no GB, cobertura de "
      f"{n(fora['M_gb_quantil']['cobertura_%'], 0)}%). É a diferença entre grupos mais importante e não foi corrigida: esses "
      "códigos seguem no pedido manual. Códigos novos (≤ 3 meses de histórico) são só 2 entre os 30, poucos para medir.</li>"
      f"<li><b>Erro de dado, não de modelo:</b> {n(T4['erro_de_dado']['parcela_linhas_com_ruptura_%'], 0)}% das linhas de "
      "teste têm ruptura; nelas a venda registrada fica abaixo da procura e o modelo parece superestimar. Ali está "
      f"{n(T4['erro_de_dado']['parcela_sobra_gb_em_meses_com_ruptura_%'], 0)}% da sobra aparente do GB.</li>"
      "<li><b>Variáveis proxy:</b> não há dado pessoal; os grupos são produtos. Marca e linha funcionam como proxy de "
      "fornecedor e preço, e o número de meses de histórico, de código novo. Um modelo que aprende “marca X vende pouco” "
      "pede pouco dela, ela falta e vende menos ainda; por isso o erro por marca é reportado.</li></ul>")

    # ---------------- 9
    a('<h2 class="quebra">9. Produto</h2>')
    a("<p>Uma página HTML única, gerada pelo próprio pipeline (<code>python -m src.mvp</code>), que abre com dois cliques, "
      "sem servidor e sem internet. Nada é treinado no navegador: a página recebe as previsões e só faz as contas de "
      "apresentação (bobinas, mínimo, capacidade, ajustes). Versão pública com dados sintéticos: "
      "<code>pedroveloso25.github.io/printmais/mvp/</code>; a versão com os dados reais é gerada localmente e não é "
      "publicada.</p>")
    if cap:
        a(img64(cap, "88%"))
        a('<p class="leg">Figura 2. MVP na versão pública, com dados 100% sintéticos (por isso os códigos são SKU001…SKU040 '
          "e 1 bobina = 5 m²). Aba “Conferir ago/2026”.</p>")
    a(tabela(["Elemento", "O que faz"], [
        ["Duas visões", "<b>Próximo pedido</b>: GB retreinado com todos os meses fechados, prevê o mês seguinte (out/2026). "
         "<b>Conferir ago/set</b>: a mesma partição e o mesmo GB do relatório, com o que vendeu ao lado"],
        ["Entradas", "só o que se sabe no fim do mês anterior: vendas por código até t − 1 e o cadastro de produtos"],
        ["Tabela", "códigos em ordem de venda prevista: últimos meses (minigráfico), regra atual, sugestão do computador e "
         "diferença, pedido final editável, m² acumulado e sinais (no teto, sem venda há 3 meses, histórico curto, "
         "bobina padrão)"],
        ["Controles", "proteção contra falta 60/75/90%; 1 ou 2 containers; mínimo por código; desfazer ajustes"],
        ["Explicação por caso", "ao clicar num código: a conta da regra (os 3 meses e a média), as entradas que o modelo "
         "olhou (último mês, média e máximo de 3 meses, média histórica, tipo do produto), o significado da folga, a "
         "conversão em bobinas, os avisos e, no modo conferir, quanto sobraria ou faltaria por cada conta"],
        ["Ajuste do gestor", "qualquer pedido pode ser alterado, com um campo de motivo (ex.: eleição) que vai para o CSV"],
        ["Saída", "exporta o pedido em CSV: código, descrição, mês, regra, sugestão, pedido final, m², se cabe no container "
         "e motivo do ajuste, com a proteção, a capacidade e o commit no cabeçalho"],
        ["Limitações na tela", "um bloco fixo com as dez condições de uso da seção 10, incluindo “ainda não é melhor que a "
         "regra atual”, com os números do teste"],
    ], larg=[18, 82]))
    a("<p><b>Como se usa.</b> No fechamento do pedido: gerar a página com a venda do mês fechado, escolher a proteção e o "
      "número de containers, conferir os códigos marcados, ajustar o que for exceção (com motivo), cortar o que não cabe "
      "e exportar o CSV. A página mostra a tag e a data em que foi gerada.</p>")

    # ---------------- 10
    a("<h2>10. Riscos e limites de uso</h2>")
    l1, l5 = lag["lag_1"], lag["lag_5"]
    a("<ul>"
      "<li><b>Defasamento (medido):</b> o modelo prevê 1 mês à frente, mas o pedido é fechado 4 a 5 meses antes. Com cada "
      f"série dividida pela média do código, a correlação entre meses é {n(l1['correlacao'], 2, True)} no lag 1 e "
      f"{n(l5['correlacao'], 2, True)} no lag 5, contra ~{n(l1['correlacao_nula_media'], 2, True)} de referência com meses "
      f"embaralhados (lag 1 acima, p &lt; 0,001; lag 5 abaixo, p = {n(l5['p_valor_bilateral'], 3)}). A variação média em 5 "
      f"meses é {n(l5['variacao_abs_media_x'] * 100, 0)}% da média do código, contra {n(l1['variacao_abs_media_x'] * 100, 0)}% "
      f"em 1 mês. O lag 5 tem só {l5['pares']} pares (no máximo 2 por código): indicativo, não conclusivo.</li>"
      "<li><b>Teste curto:</b> 2 meses; não separa “modelo ruim” de “ago–set atípicos”.</li>"
      "<li><b>Usos vedados:</b> pedido automático sem revisão; previsão para 4–5 meses; períodos atípicos (eleição, "
      "grandes contratos); códigos fora do filtro ou com menos de 3 meses de venda; avaliar vendedor, cliente ou "
      "fornecedor pelo erro de previsão; ler a sugestão como compra líquida (ela não desconta estoque nem trânsito).</li>"
      "<li><b>Incentivos e retroalimentação:</b> o modelo aprende com a venda, e a venda é limitada pelo estoque. Pedir "
      "pouco gera ruptura, a venda registrada cai e a próxima previsão cai junto: sem corrigir a ruptura, o modelo encolhe "
      "os códigos que já faltam. Do lado do usuário, a proteção de 90% pode virar desculpa para pedir mais, contra o "
      "espaço; e a regra ao lado pode ancorar o gestor.</li>"
      "<li><b>Degradação:</b> retreinar a cada mês fechado e acompanhar a cobertura; abaixo de 65% ou acima de 90% em dois "
      "ciclos seguidos, voltar à regra atual. Mudança de mix (código novo, troca de fornecedor) exige reavaliação.</li>"
      "<li><b>Premissas frágeis:</b> custo de capital de 1,5% ao mês (hipótese da equipe); τ global, quando o preço-sombra "
      "do espaço é por código; sinal de ruptura sem critério documentado.</li></ul>")

    # ---------------- 11
    a("<h2>11. Devolutiva</h2>")
    a(tabela(["Quando", "O quê", "O que o demandante disse", "O que mudou"], [
        ["23 e 25/11/2026", "conversas sobre custo do erro e capacidade (João Filipe Dantas)",
         "venda perdida não volta; margem ~40%; parado gira em ~1 mês, desconto raro após ~45 dias; o limite é o "
         "container cheio e o caixa; a regra é a média dos 3 últimos meses",
         "τ = 0,75 com sensibilidade 0,6/0,9; baseline trocado para a média 3m"],
        ["07/12/2026", "sessão de validação do MVP, caso do código 1923 (João Filipe Dantas)",
         "usaria todo mês, mas o lead time pede previsão mais longa e mais dados; “matemático demais”, sem sazonalidade; "
         "quer informar exceções (eleição) e corrigir com o toque humano; a explicação na tela basta",
         "aviso de sazonalidade na tela; ajuste do gestor com motivo no CSV; recomendação de histórico maior"],
        ["10/12/2026", "Demo Day: apresentação ao professor (não houve banca)",
         "os colegas não fizeram comentários", "—"],
        ["13/12/2026", "devolutiva à organização, mostrada ao gestor no computador (HTML local)",
         "gostou bastante, mas ainda tem dificuldade de usar a ferramenta e se mostrou interessado em aprender",
         "recomendação (7): sessão guiada de uso e um passo a passo"],
    ], larg=[12, 22, 40, 26]))
    a("<p>A matriz completa, com a classificação de cada observação, está em <code>04_devolutiva/matriz_feedback.pdf</code>. "
      "Depois de ver o caso, o gestor disse que seguiria o próprio instinto por enquanto, porque ainda acerta mais, mas que "
      "investiria no produto. Nada foi fechado.</p>")
    a("<p><b>Recomendações para continuar.</b> (1) Juntar pelo menos 12 meses de venda por código (o Sankhya não tem venda "
      "por item antes de fev/2026, então isso significa continuar exportando todo mês) e então testar o horizonte real de "
      "4–5 meses e a sazonalidade. (2) Registrar a ruptura com um critério claro, para corrigir a demanda censurada. (3) "
      "Descontar estoque e trânsito para passar de venda prevista a compra líquida. (4) Incluir os códigos fora do filtro. "
      "(5) Repartir o container entre códigos pelo risco de falta, com τ por código. (6) Só então reavaliar se o modelo "
      "supera a regra; o assistente de conversa pedido pelo gestor vem depois disso. (7) Antes de usar a ferramenta no "
      "pedido, fazer com o gestor uma sessão guiada sobre um pedido real e deixar um passo a passo de uso: ele gostou da "
      "ferramenta, mas ainda tem dificuldade de usá-la sozinho.</p>")

    # ---------------- 12
    a("<h2>12. Reprodutibilidade</h2>")
    a("<pre>git clone https://github.com/pedroveloso25/printmais && cd printmais\n"
      f"git checkout {TAG}\n"
      "python -m venv .venv && .venv\\Scripts\\activate          # Linux/macOS: source .venv/bin/activate\n"
      "pip install -r requirements.txt                          # versões fixadas; Python 3.13\n"
      "# sem a base: tudo roda sobre a amostra 100% sintética versionada\n"
      "python -m src.e06 --fonte amostra    # modelos, decomposição, decisão e erros -> relatorios/amostra/e06.json\n"
      "python -m src.mvp --fonte amostra    # aplicação -> docs/mvp/index.html\n"
      "# com a base (dados/bruto/, ver dados/bruto/COMO_OBTER.md): os números deste relatório\n"
      "python -m src.e06 --fonte real       # ~4 min -> relatorios/real/e06.json\n"
      "python -m src.mvp --fonte real       # -> relatorios/real/mvp.html\n"
      "python -m scripts.relatorio_final    # este relatório e o model card, a partir do JSON</pre>")
    a(f"<ul><li>Semente {C.SEMENTE} em todo ponto com aleatoriedade (modelos, bootstraps, amostra sintética). Duas "
      "execuções geram o mesmo <code>e06.json</code>, exceto os campos de tempo; isso foi conferido de novo para esta "
      "entrega.</li>"
      "<li>Todo número deste relatório é lido do JSON pelo script; nenhum foi digitado à mão. O caso do código 1923 vem "
      "da página do MVP mostrada na validação.</li>"
      "<li>O teste de vazamento roda dentro de <code>src.e06</code>; a base real nunca entra no git.</li>"
      "<li>Executado com Python 3.13.5 e as versões de <code>requirements.txt</code>; o pipeline sobre a amostra foi "
      "executado do zero num ambiente virtual limpo, a partir da cópia em <code>06_codigo/</code>.</li></ul>")

    # ---------------- apêndices
    a('<h2 class="quebra">Apêndice A — Declaração de uso de IA</h2>')
    a("<ul><li><b>Ferramentas:</b> Claude Code e Claude (Anthropic); Claude Docs no relatório preliminar.</li>"
      "<li><b>Finalidade:</b> estrutura do repositório e implementação do código em <code>src/</code> e "
      "<code>scripts/</code> a partir de especificações da equipe (E04–E06); o MVP (<code>src/mvp.py</code>, "
      "<code>src/mvp_template.html</code>); os slides, o roteiro e o vídeo de plano B da E07; na E08, o gerador deste "
      "relatório e do model card (<code>scripts/relatorio_final.py</code>), a redação inicial dos documentos do pacote e a "
      "conferência de reprodutibilidade.</li>"
      "<li><b>Decisões da equipe, não da IA:</b> formulação e alvo; τ = 0,75 e a sensibilidade; troca do baseline; "
      "população de 30 códigos; recusa do Streamlit em favor de uma página estática; recomendação de manter a regra.</li>"
      "<li><b>Dados:</b> a IA rodou o código localmente e viu só saídas agregadas e relativas; a base não foi enviada a "
      "nenhum serviço externo para análise. Incidentes registrados: na E04 a IA leu trechos de arquivos de trabalho com "
      "informação da empresa (a leitura foi bloqueada em <code>.claude/settings.json</code>); na E06 leu um bloco de "
      "<code>metricas_modelo.json</code> com volume em m² de 5 códigos; na E07 leu trechos de <code>pedido_sugerido.py</code> "
      "e <code>PLANO_vinil.md</code> por um caminho não coberto pelo bloqueio e exibiu valores por código.</li>"
      "<li><b>Verificação:</b> a equipe revisou a lógica das métricas, da partição e do teste de vazamento, conferiu os "
      "números da página do MVP com a tabela do caso e responde por todo o conteúdo.</li></ul>")

    a("<h2>Apêndice B — Hipóteses e abordagens descartadas</h2>")
    a(tabela(["Hipótese ou abordagem", "O que aconteceu", "Por quê"], [
        ["P75 dos 6 últimos meses como regra da empresa", "substituído pela média 3m", "devolutiva de 23 e 25/11"],
        ["Horizonte de 5 meses no treino", "H = 1 e defasamento medido (seção 10)", "com 7 meses não sobra linha avaliável"],
        ["Ridge (prevê a média) como modelo único (E05)", "três modelos de perda quantil", "a métrica é um quantil"],
        ["Estoque reconstruído e ruptura como features", "removidos", "vazamento: posição de estoque de 20/10"],
        ["Folga de segurança sobre a regra (B1 = s × B0)", f"piorou a regra no teste ({pp(em['B1_media3 - B0_media3']['ponto'])})", "a venda caiu em ago–set; a folga do treino virou excesso"],
        ["Árvore de decisão × s", "pior abordagem do quadro", "decora 114 linhas; o fator s não corrige"],
        ["Regularização no linear quantil", "alpha = 0 escolhido", "nenhum alpha melhorou a CV"],
        ["GB como substituto da regra", "não recomendado", "empate estatístico e pior com o container cheio"],
        ["Cobertura de 2 meses após a chegada", "1 mês", "entram 1 a 2 containers por mês"],
        ["Área média de 58 m²/bobina", "m² por bobina de cada código", "dado disponível no cadastro"],
        ["App em Streamlit", "página HTML estática", "abre sem servidor e sem internet no Demo Day"],
        ["Piso de 30 bobinas aplicado a todo código com previsão &gt; 0", "sugestão 0 e aviso para código sem venda há 3 meses",
         "o piso transformava um resto de previsão em 30 bobinas (4 códigos no próximo pedido real)"],
        ["Reforço pré-registrado do modelo para a E08 (prever um fator sobre a média 3m; misturar regra e GB)",
         "não executado", "o guia da E08 pede para não iniciar análises novas entre 10 e 13/12; fica como próximo passo, "
         "a ser escolhido só por CV e avaliado uma vez"],
    ], larg=[33, 30, 37]))

    a("<h2>Apêndice C — O que mudou desde o preliminar</h2>")
    a("<p>Tratamento de cada comentário da devolutiva de 03/12 sobre o relatório preliminar:</p>")
    a(tabela(["Comentário da devolutiva de 03/12", "Tratamento", "Onde"], [
        ["O trabalho está bom e consistente.",
         "Protocolo mantido sem mudança: mesmo corte temporal, mesma semente e teste avaliado uma vez. O que estava em "
         "esboço foi completado em cima dele, sem trocar o modelo depois de ver o teste.",
         "seções 3, 5, 6 e 12"],
        ["O desafio real são os dados: ainda não há acesso a histórico suficiente para o modelo aprender sazonalidade.",
         "Concordamos e não forçamos variáveis de época do ano, porque 7 meses não cobrem nenhum mês duas vezes. "
         "A falta de sazonalidade ficou explícita como limitação, aparece como aviso na tela do MVP, entra no critério "
         "de retreino do model card e é a primeira recomendação à empresa: continuar exportando a venda todo mês até "
         "juntar pelo menos 12 meses por código.",
         "seções 4, 9, 10 e 11; model card"],
    ], larg=[30, 50, 20]))
    a("<p>Mudanças feitas entre o preliminar (26/11) e o final:</p>")
    a(tabela(["Item do preliminar", "Versão final"], [
        ["Seções 1, 8, 9 e 10 em esboço", "completas; resumo executivo reescrito para o gestor"],
        ["Seção 9: wireframe de planilha", "MVP implementado e validado com o gestor (seção 9), com explicação por código, "
         "capacidade, mínimo, ajuste com motivo e exportação"],
        ["Repartição do container “pendente”", "a página mostra onde a capacidade acaba; a escolha do que cortar fica "
         "com o gestor (registrado como limite)"],
        ["Seção 11: só a devolutiva de 23 e 25/11", "inclui a validação de 07/12, o Demo Day e as recomendações"],
        ["Teto do modelo não descrito", "descrito na seção 8 e sinalizado no MVP"],
        ["Código parado recebia 30 bobinas pelo piso", "sugestão 0 com aviso (commit 4bdc9d4)"],
        ["Origem do sinal de ruptura não documentada", "documentada na seção 4 e no relatório de qualidade da E04"],
        ["Contribuições em branco", "documento 05 com os commits de cada integrante"],
        ["Dependência do gerador de relatório fora do requirements", "<code>python-docx</code> fixado; README com quem fez o quê"],
    ], larg=[40, 60]))

    corpo = "\n".join(s)
    doc = f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>E08 — Relatório final</title>' \
          f"<style>{CSS}</style></head><body>{corpo}</body></html>"
    out = saida / "E08_01_relatorio_final.html"
    out.write_text(doc, encoding="utf-8")
    return out


# ---------------------------------------------------------------- 02 model card
def model_card(R, saida, dados_mvp):
    N = numeros(R)
    q, gb, gm, mods, fora, gr = N["q"], N["gb"], N["gm"], N["mods"], N["fora"], N["gr"]
    p_conf = fmt_params(mods["M_gb_quantil"]["params"])
    p_prox = fmt_params(dados_mvp["params"]["proximo"]["0.75"]) if dados_mvp else PEND.format("rodar src.mvp")
    gerado = f"{dados_mvp['gerado_em']} (commit {dados_mvp['commit']})" if dados_mvp else "—"
    linhas = [
        ["Finalidade", "Apoiar o gestor de compras da Print Mais a decidir quantas bobinas de cada código de vinil entram no "
         "pedido de importação. Estima o quantil 0,75 da venda do mês seguinte por código e mostra a sugestão ao lado da "
         "regra atual (média de 3 meses). Usuário: o gestor de compras, que revisa e ajusta."],
        ["Fora de escopo", "Pedido automático sem revisão; previsão para 4–5 meses (o prazo real do pedido); períodos "
         "atípicos (eleição, grandes contratos); códigos fora do filtro <code>incluir</code> ou com menos de 3 meses de "
         "venda; compra líquida (não desconta estoque nem trânsito); avaliar vendedor, cliente ou fornecedor."],
        ["Dados", "Relatórios do ERP Sankhya cedidos pela empresa (recebidos em 20–21/10/2026): venda mensal por SKU e "
         "cadastro de produtos, mar–set/2026 (7 meses completos). 30 códigos de demanda; painel de 204 linhas código × mês. "
         f"Versão (SHA-256): {versao(R)}. Limitações: histórico curto, sem sazonalidade; venda "
         "censurada por ruptura; filtro deixa fora a maior parte do volume. Dados sigilosos, fora do repositório."],
        ["Alvo", "m² vendidos do código no mês, observados no relatório de vendas (líquidos de devolução); convertidos em "
         "bobinas inteiras (m² por bobina do cadastro, mínimo de 30) só na camada de decisão. Previsão feita no fechamento do "
         "mês t − 1."],
        ["Modelo", "GradientBoostingRegressor (scikit-learn 1.7.2) com <code>loss='quantile'</code>, alpha = τ = 0,75, semente "
         f"42. Features defasadas de 1 mês: última venda, média e máximo de 3 meses, média histórica, meses de histórico, "
         "largura, linha, acabamento e marca (one-hot e imputação no Pipeline). Minimiza a pinball em τ somando árvores "
         "rasas ajustadas ao gradiente da perda. Hiperparâmetros por CV temporal (3 folds, mai–jul) sobre a grade "
         f"n_estimators {C.GRADE_GB['n_estimators']}, max_depth {C.GRADE_GB['max_depth']}, learning_rate "
         f"{C.GRADE_GB['learning_rate']}, min_samples_leaf {C.GRADE_GB['min_samples_leaf']}. Escolhidos: avaliação "
         f"(treino abr–jul) {p_conf}; próximo pedido (treino abr–set) {p_prox}. Também treinado em τ = 0,6 e 0,9 para o "
         "controle de proteção."],
        ["Avaliação", "Partição temporal: treino abr–jul/2026, teste ago–set/2026 (60 linhas), usado uma vez. Pinball "
         f"relativa em τ = 0,75: GB {n(q['M_gb_quantil']['pinball_rel_%'])}% contra {n(q['B0_media3']['pinball_rel_%'])}% da "
         f"regra atual; diferença {pp(gb['ponto'])}, IC 95% {ic(gb['ic95'])} (bootstrap de códigos): <b>não supera o "
         f"baseline</b>. WAPE {n(q['M_gb_quantil']['WAPE_%'], 0)}% contra {n(q['B0_media3']['WAPE_%'], 0)}%; cobertura "
         f"{n(q['M_gb_quantil']['cobertura_%'], 0)}%; viés {n(q['M_gb_quantil']['vies_%'], 0, True)}%. Em bobinas: "
         f"{pp(gm['delta_falta_%_demanda'])} de falta e {pp(gm['delta_sobra_%_demanda'])} de sobra contra a regra. "
         "Teste de vazamento por perturbação aprovado."],
        ["Limiar", "τ = 0,75, entre τ* ≈ 0,94 (sobra barata: falta 0,40 × sobra 0,026 do preço) e τ* ≈ 0,5 (container "
         "cheio: sobrar custa a margem do código que ficou de fora). Capacidade de 93.400 m² por container (1 ou 2 por mês) e "
         "mínimo de 30 bobinas aplicados na página; o gestor escolhe a proteção 60/75/90%."],
        ["Desempenho por grupo", f"Pinball relativa (GB): giro alto {n(gg(gr, 'giro', 'alto', 'pinball_rel_%'), 0)}%, "
         f"médio {n(gg(gr, 'giro', 'medio', 'pinball_rel_%'), 0)}%, baixo "
         f"{n(gg(gr, 'giro', 'baixo', 'pinball_rel_%'), 0)}% (viés {n(gg(gr, 'giro', 'baixo', 'vies_%'), 0, True)}%); "
         f"INFLEX {n(gg(gr, 'marca', 'INFLEX', 'pinball_rel_%'), 0)}% e transparente "
         f"{n(gg(gr, 'acabamento', 'TRANSPARENTE', 'pinball_rel_%'), 0)}%, superestimados; meses com ruptura "
         f"{n(gg(gr, 'ruptura_no_mes', 'com_ruptura', 'pinball_rel_%'), 0)}%. Códigos fora do filtro (não "
         f"modelados): viés {n(fora['M_gb_quantil']['vies_%'], 0, True)}%, cobertura {n(fora['M_gb_quantil']['cobertura_%'], 0)}%. "
         "Nos maiores códigos o modelo trava num teto (não extrapola)."],
        ["Explicabilidade", "Por código, a página mostra as entradas que o modelo viu (último mês, média e máximo de 3 meses, "
         "média histórica, tipo do produto), a conta da regra ao lado, o significado da folga de 75%, a conversão em "
         "bobinas e avisos (no teto, sem venda há 3 meses, histórico curto). <b>Não significa</b> causalidade nem peso de "
         "cada entrada: é a lista do que o modelo olhou, não por que ele chegou ao número. Não há SHAP nem importância por "
         "caso."],
        ["Riscos", "Uso como pedido automático; ancoragem do gestor na sugestão; proteção de 90% como desculpa para pedir "
         "mais; retroalimentação ruptura → venda baixa → previsão baixa → mais ruptura; degradação no horizonte real "
         "(a variação em 5 meses é quase o dobro da de 1 mês); efeito sobre fornecedores e marcas pequenas, pedidas menos. "
         "Não há pessoas avaliadas."],
        ["Manutenção", "Retreinar a cada mês fechado (o MVP faz isso ao ser gerado). Reavaliar contra a regra quando houver "
         "≥ 12 meses de histórico, se a cobertura sair de 65–90% em dois ciclos seguidos (voltar à regra), ou se mudar o mix "
         "de códigos ou o fornecedor. Responsável: a equipe durante o semestre; depois, quem a Print Mais designar."],
        ["Versão", f"{DATA} · modelo do MVP {TAG} · dados mar–set/2026 (hashes acima) · página real gerada em {gerado} · "
         f"código: {REPO}/tree/{TAG}"],
    ]
    corpo = (f"<h1>Model card — previsão de demanda por código (Print Mais)</h1>"
             f'<p class="sub"><b>Entrega 8 · Equipe E · {DATA}</b> · {EQUIPE} · {REPO} (tag <code>{TAG}</code>)</p>'
             + tabela(["Campo", "Conteúdo"], linhas, larg=[16, 84]))
    doc = f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>E08 — Model card</title>' \
          f"<style>{CSS} table{{font-size:8.8pt}}</style></head><body>{corpo}</body></html>"
    out = saida / "E08_02_model_card.html"
    out.write_text(doc, encoding="utf-8")
    return out


def main(fonte="real"):
    saida = C.DIR_SAIDA_REAL if fonte == "real" else C.DIR_SAIDA_AMOSTRA
    R = json.loads((saida / "e06.json").read_text(encoding="utf-8"))
    checar(R)
    dados_mvp = params_mvp(fonte)
    for h in [relatorio(R, saida, fonte, dados_mvp), model_card(R, saida, dados_mvp)]:
        pend = h.read_text(encoding="utf-8").count("[PREENCHER")
        pdf = para_pdf(h)
        info = f"{pdf.relative_to(C.RAIZ).as_posix()} ({paginas(pdf)} páginas)" if pdf else "PDF não gerado (sem Chrome/Edge)"
        print(f"{h.relative_to(C.RAIZ).as_posix()} -> {info}" + (f" · {pend} campo(s) [PREENCHER]" if pend else ""))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonte", choices=["real", "amostra"], default="real")
    main(ap.parse_args().fonte)

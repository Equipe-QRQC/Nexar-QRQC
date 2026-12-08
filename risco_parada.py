"""
Risco de parada: estimativa de quando cada máquina deve falhar de novo.

O QRQC não recebe telemetria de sensor (vibração, temperatura, corrente). O que
existe é o histórico de ocorrências registrado pelos operadores. Com ele dá para
fazer uma estimativa estatística — e só isso. O cálculo abaixo é deliberadamente
simples e explicável, porque o valor para o time é a frase "a TM-05 falha a cada
12 dias e a última foi há 11" e não um número que ninguém sabe de onde veio.

Como funciona
-------------
1. Pega as datas das ocorrências da máquina e mede o intervalo entre elas.
2. A média desses intervalos é o tempo típico entre falhas (MTBF em dias).
3. Fatores que encurtam a janela estimada (cada um vira um motivo em texto):
   ocorrência ainda aberta, a mesma peça falhando de novo, falha marcada como
   recorrente, e intervalos recentes menores que a média (falhas se aproximando).
4. Compara "dias desde a última falha" com a janela encurtada e classifica em
   alto / médio / baixo.

Limites, que a tela precisa mostrar junto
-----------------------------------------
- Isto não prevê falha súbita: só capta o desgaste que já se repetiu antes.
- Com poucas falhas registradas a média é frágil; por isso toda estimativa vem
  com um nível de confiança, calculado a partir da quantidade de intervalos e
  de quanto eles variam entre si.
- Máquina com menos de três ocorrências fica em "sem dados" — não há intervalo
  suficiente para falar nada, e é mais honesto dizer isso do que chutar.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import mean, pstdev

# Mínimo de intervalos (= ocorrências − 1) para arriscar uma média.
MIN_INTERVALOS = 2
# Um intervalo nunca conta como zero: duas ocorrências no mesmo dia viram meio dia.
INTERVALO_MINIMO = 0.5
# O quanto os agravantes podem, somados, encurtar a janela estimada.
FATOR_MINIMO = 0.5

NIVEIS = ("sem_dados", "baixo", "medio", "alto")


def _dt(valor) -> datetime | None:
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor).strip().replace("T", " ")[:19])
    except ValueError:
        return None


def _confianca(n_intervalos: int, variacao: float) -> str:
    """
    `variacao` é o coeficiente de variação dos intervalos (desvio ÷ média):
    perto de 0 a máquina falha em ritmo regular, acima de 1 o histórico é
    irregular demais para a média significar muita coisa.
    """
    if n_intervalos >= 6 and variacao <= 0.5:
        return "alta"
    if n_intervalos >= 4 and variacao <= 0.8:
        return "media"
    return "baixa"


def _nivel(razao: float) -> str:
    """`razao` = dias desde a última falha ÷ janela estimada."""
    if razao >= 0.85:
        return "alto"
    if razao >= 0.6:
        return "medio"
    return "baixo"


def _historico(conn) -> dict[int, list[dict]]:
    linhas = conn.execute(
        "SELECT maquina_id, COALESCE(data_ocorrencia, data_registro) AS quando, status, "
        "maquina_parada, problema_recorrente, "
        "COALESCE(componente_real, componente_apontado) AS componente "
        "FROM ocorrencias WHERE maquina_id IS NOT NULL").fetchall()
    por_maquina: dict[int, list[dict]] = defaultdict(list)
    for o in linhas:
        quando = _dt(o["quando"])
        if not quando:
            continue
        por_maquina[o["maquina_id"]].append({
            "quando": quando,
            "aberta": (o["status"] or "Aberta") not in ("Resolvida", "Fechada"),
            "parou": bool(o["maquina_parada"]),
            "recorrente": (o["problema_recorrente"] or "").strip().lower() in ("sim", "s", "1", "true"),
            "componente": o["componente"],
        })
    for lista in por_maquina.values():
        lista.sort(key=lambda o: o["quando"])
    return por_maquina


def _de_ocorrencias(ocorrencias: list[dict], agora: datetime) -> dict:
    """Estimativa para uma máquina, a partir das ocorrências dela já ordenadas."""
    vazio = {"nivel": "sem_dados", "dias": None, "confianca": "baixa", "falhas": len(ocorrencias),
             "intervalo_medio": None, "desde_ultima": None, "motivos": [], "resumo": "",
             "para_a_maquina": False}

    passadas = [o for o in ocorrencias if o["quando"] <= agora]
    if len(passadas) < MIN_INTERVALOS + 1:
        vazio["resumo"] = ("Sem histórico suficiente para estimar: são precisas pelo menos "
                           f"{MIN_INTERVALOS + 1} ocorrências registradas nesta máquina.")
        return vazio

    intervalos = [max(INTERVALO_MINIMO, (b["quando"] - a["quando"]).total_seconds() / 86400)
                  for a, b in zip(passadas, passadas[1:])]
    medio = mean(intervalos)
    variacao = (pstdev(intervalos) / medio) if medio else 1.0
    desde = max(0.0, (agora - passadas[-1]["quando"]).total_seconds() / 86400)

    fator, motivos = 1.0, []
    if any(o["aberta"] for o in passadas):
        fator *= 0.8
        motivos.append("tem ocorrência aberta agora")

    pecas = defaultdict(int)
    for o in passadas:
        if o["componente"]:
            pecas[o["componente"]] += 1
    repetida = max(pecas.items(), key=lambda kv: kv[1], default=(None, 0))
    if repetida[1] >= 2:
        fator *= 0.8
        motivos.append(f"a mesma peça já falhou {repetida[1]} vezes")

    if passadas[-1]["recorrente"]:
        fator *= 0.85
        motivos.append("a última falha foi marcada como recorrente")

    # Falhas se aproximando: os dois últimos intervalos bem abaixo da média.
    if len(intervalos) >= 3 and mean(intervalos[-2:]) < medio * 0.7:
        fator *= 0.8
        motivos.append("as falhas estão ficando mais próximas umas das outras")

    fator = max(FATOR_MINIMO, fator)
    janela = medio * fator
    nivel = _nivel(desde / janela if janela else 1.0)
    dias = max(0, round(janela - desde))
    confianca = _confianca(len(intervalos), variacao)
    parou_antes = sum(1 for o in passadas if o["parou"])

    if dias == 0:
        resumo = (f"Já passou do intervalo típico: falha a cada {medio:.0f} dias em média "
                  f"e a última foi há {desde:.0f}.")
    else:
        resumo = (f"Falha a cada {medio:.0f} dias em média; a última foi há {desde:.0f}. "
                  f"Pela estimativa, próxima falha em torno de {dias} dia(s).")

    return {
        "nivel": nivel,
        "dias": dias,
        "confianca": confianca,
        "falhas": len(passadas),
        "intervalo_medio": round(medio, 1),
        "desde_ultima": round(desde, 1),
        "motivos": motivos,
        "resumo": resumo,
        "para_a_maquina": parou_antes > 0,
    }


def calcular(conn, agora: datetime | None = None) -> dict[int, dict]:
    """Risco de parada de todas as máquinas, indexado por id."""
    agora = agora or datetime.now()
    por_maquina = _historico(conn)
    ids = [r["id"] for r in conn.execute("SELECT id FROM maquinas")]
    return {mid: _de_ocorrencias(por_maquina.get(mid, []), agora) for mid in ids}


def para_maquina(conn, maquina_id: int, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now()
    return _de_ocorrencias(_historico(conn).get(maquina_id, []), agora)


def ordem(risco: dict) -> tuple:
    """Chave de ordenação: primeiro o que pede atenção mais cedo."""
    return (NIVEIS.index(risco["nivel"]) * -1, risco["dias"] if risco["dias"] is not None else 9999)

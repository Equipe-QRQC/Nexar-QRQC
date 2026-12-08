"""
Leituras de sensor da máquina e as medidas protetivas que saem delas.

ESTADO ATUAL: SIMULAÇÃO. Não há sensor instalado ainda. Este módulo gera
leituras fictícias coerentes para a tela poder ser construída, demonstrada e
validada com o time antes do hardware chegar. Toda resposta carrega
`"simulado": True` e a interface é obrigada a mostrar isso em tela — leitura
inventada apresentada como real é o pior defeito que esta tela pode ter.

QUANDO O SENSOR CHEGAR
----------------------
Trocar só `_valores_simulados()` por uma função que leia o dado real (CLP,
gateway IoT, histórico do supervisório) e devolver `simulado=False`. O resto
— limites, classificação, medidas, API e telas — continua valendo, porque
trabalha em cima de `{canal: valor}` e não de como o valor foi obtido.

COMO A SIMULAÇÃO SE COMPORTA
----------------------------
- Determinística por máquina e por dia: a mesma máquina mostra o mesmo número
  durante o dia inteiro (seed = id + data). Sem isso a tela "trepidaria" a
  cada F5 e ninguém confiaria nela numa demonstração.
- Puxada pelo risco de parada (risco_parada.py): máquina que o histórico
  aponta como próxima de falhar aparece com o canal principal perto ou acima
  do limite de alerta, e com a série dos últimos dias subindo. Assim a
  simulação conta a mesma história que o histórico real conta.
- Os canais são por família de máquina (robô, torno, motor, bomba,
  compressor), com os limites típicos de cada grandeza — vibração em mm/s RMS
  segue a faixa da ISO 10816 para máquinas pequenas/médias.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta

DIAS_SERIE = 14

# Canais por família. `componente` é o component_id do catálogo do modelo 3D,
# para a medida apontar a peça certa no 3D; `medida` é o que fazer antes de
# quebrar, `porque` explica a leitura em uma linha para quem está no chão.
_ROBO = [
    {"id": "vibracao_eixo2", "nome": "Vibração do eixo 2", "unidade": "mm/s", "componente": "eixo2",
     "base": 1.8, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Programar inspeção do redutor do eixo 2 (folga e ruído) e troca do óleo do redutor",
     "porque": "vibração subindo no eixo que sustenta a maior parte da carga"},
    {"id": "temp_servo1", "nome": "Temperatura do servo do eixo 1", "unidade": "°C", "componente": "eixo1",
     "base": 42.0, "alerta": 65.0, "critico": 80.0,
     "medida": "Limpar as aletas de refrigeração do servo e conferir o freio do eixo 1",
     "porque": "servo esquentando além do normal costuma anteceder perda de torque"},
    {"id": "corrente_eixo3", "nome": "Corrente do eixo 3", "unidade": "A", "componente": "eixo3",
     "base": 6.2, "alerta": 9.5, "critico": 12.0,
     "medida": "Verificar lubrificação e alinhamento do braço superior antes do próximo turno",
     "porque": "corrente acima da faixa indica esforço mecânico maior que o de projeto"},
    {"id": "ciclos_chicote", "nome": "Ciclos do chicote de cabos", "unidade": "mil ciclos", "componente": "chicote",
     "base": 180.0, "alerta": 450.0, "critico": 600.0,
     "medida": "Inspecionar o chicote na dobra do eixo 3 e programar a troca preventiva",
     "porque": "o chicote tem vida por ciclo, não por tempo: perto do limite ele falha sem aviso"},
]

_TORNO = [
    {"id": "vibracao_cabecote", "nome": "Vibração do cabeçote", "unidade": "mm/s", "componente": "cabecote",
     "base": 1.5, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Inspecionar os rolamentos da árvore e conferir o balanceamento da placa",
     "porque": "vibração no cabeçote marca desgaste de rolamento e sai no acabamento da peça"},
    {"id": "temp_mancal", "nome": "Temperatura do mancal da árvore", "unidade": "°C", "componente": "cabecote",
     "base": 38.0, "alerta": 60.0, "critico": 75.0,
     "medida": "Conferir nível e estado do óleo do cabeçote antes de nova produção longa",
     "porque": "mancal quente normalmente é lubrificação no fim da vida"},
    {"id": "corrente_motor", "nome": "Corrente do motor principal", "unidade": "A", "componente": "transmissao",
     "base": 11.0, "alerta": 17.0, "critico": 21.0,
     "medida": "Verificar tensão e estado da correia e as polias do acionamento",
     "porque": "correia patinando ou esticada puxa mais corrente do motor"},
    {"id": "folga_fuso", "nome": "Folga no fuso de avanço", "unidade": "mm", "componente": "fuso",
     "base": 0.02, "alerta": 0.08, "critico": 0.15,
     "medida": "Regular a porca do fuso e avaliar troca da castanha de avanço",
     "porque": "folga no fuso tira a medida da peça antes de travar a máquina"},
]

_MOTOR = [
    {"id": "vibracao_dianteiro", "nome": "Vibração do rolamento dianteiro", "unidade": "mm/s",
     "componente": "tampa_dianteira", "base": 1.4, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Programar relubrificação e, se persistir, troca do rolamento dianteiro",
     "porque": "é o rolamento que recebe a carga do acoplamento e falha primeiro"},
    {"id": "temp_carcaca", "nome": "Temperatura da carcaça", "unidade": "°C", "componente": "carcaca",
     "base": 48.0, "alerta": 80.0, "critico": 95.0,
     "medida": "Limpar a carcaça e a tampa defletora; conferir a ventilação do motor",
     "porque": "carcaça suja isola o calor e cozinha a bobinagem"},
    {"id": "corrente", "nome": "Corrente de linha", "unidade": "A", "componente": "caixa_ligacao",
     "base": 18.0, "alerta": 26.0, "critico": 31.0,
     "medida": "Medir as três fases e conferir o aperto dos bornes na caixa de ligação",
     "porque": "desequilíbrio entre fases aquece o estator e derruba o motor"},
]

_BOMBA = [
    {"id": "vibracao_mancal", "nome": "Vibração do mancal", "unidade": "mm/s", "componente": "mancal",
     "base": 1.6, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Conferir alinhamento bomba–motor e o estado dos rolamentos do mancal",
     "porque": "desalinhamento aparece como vibração antes de destruir o selo"},
    {"id": "temp_selo", "nome": "Temperatura junto ao selo", "unidade": "°C", "componente": "selo",
     "base": 44.0, "alerta": 70.0, "critico": 85.0,
     "medida": "Verificar o plano de selagem (flushing) e a refrigeração do selo mecânico",
     "porque": "selo trabalhando seco esquenta e vaza pouco antes de abrir"},
    {"id": "pressao_recalque", "nome": "Pressão de recalque", "unidade": "bar", "componente": "voluta",
     "base": 4.6, "alerta": 3.2, "critico": 2.4, "invertido": True,
     "medida": "Inspecionar o rotor e a folga do anel de desgaste; conferir filtro da sucção",
     "porque": "queda de pressão com a mesma rotação é rotor gasto ou sucção entupida"},
]

_COMPRESSOR = [
    {"id": "vibracao_mancais", "nome": "Vibração dos mancais", "unidade": "mm/s", "componente": "mancais",
     "base": 1.9, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Avaliar folga dos mancais e as engrenagens de sincronismo dos rotores",
     "porque": "folga nos mancais deixa os rotores se tocarem e trava o compressor"},
    {"id": "temp_descarga", "nome": "Temperatura de descarga", "unidade": "°C", "componente": "carcaca",
     "base": 78.0, "alerta": 105.0, "critico": 120.0,
     "medida": "Trocar o óleo e o separador; limpar o radiador antes do próximo pico de demanda",
     "porque": "descarga quente é óleo no fim da vida ou troca de calor suja"},
    {"id": "vedacao_eixo", "nome": "Vazamento na vedação do eixo", "unidade": "ml/h",
     "componente": "tampa_acionamento", "base": 0.5, "alerta": 4.0, "critico": 9.0,
     "medida": "Programar troca do retentor da tampa de acionamento",
     "porque": "perda de óleo pela vedação acaba em mancal sem lubrificação"},
]

_GENERICO = [
    {"id": "vibracao", "nome": "Vibração geral", "unidade": "mm/s", "componente": None,
     "base": 1.7, "alerta": 4.5, "critico": 7.1, "principal": True,
     "medida": "Inspecionar partes girantes, fixação e lubrificação",
     "porque": "vibração acima da faixa normal antecede quase toda falha mecânica"},
    {"id": "temperatura", "nome": "Temperatura de operação", "unidade": "°C", "componente": None,
     "base": 45.0, "alerta": 70.0, "critico": 85.0,
     "medida": "Conferir refrigeração, limpeza e carga de trabalho da máquina",
     "porque": "calor fora da faixa reduz a vida de rolamento e de isolação elétrica"},
]

# Família reconhecida pelos component_id que o modelo 3D da máquina tem.
_FAMILIAS = [
    ("robo", {"eixo6", "chicote"}, _ROBO),
    ("torno", {"cabecote", "barramento"}, _TORNO),
    ("bomba", {"voluta", "selo"}, _BOMBA),
    ("compressor", {"rotor_macho", "mancais"}, _COMPRESSOR),
    ("motor", {"carcaca", "tampa_dianteira"}, _MOTOR),
]

# Quanto o risco de parada empurra as leituras para cima.
_TENSAO = {"alto": 1.0, "medio": 0.70, "baixo": 0.55, "sem_dados": 0.50}


def familia(componentes: list[dict] | None) -> str:
    ids = {c.get("component_id") for c in (componentes or [])}
    for nome, marcas, _ in _FAMILIAS:
        if marcas <= ids:
            return nome
    return "generico"


def _canais(nome_familia: str) -> list[dict]:
    for nome, _, canais in _FAMILIAS:
        if nome == nome_familia:
            return canais
    return _GENERICO


def _semente(*partes) -> random.Random:
    chave = ":".join(str(p) for p in partes).encode()
    return random.Random(int(hashlib.sha256(chave).hexdigest()[:12], 16))


def _condicao_da_peca(maquina_id: int, canal_id: str) -> float:
    """
    Quanto aquela peça daquela máquina está pior ou melhor que a média.
    Não muda com o dia: uma máquina tem sempre o mesmo ponto fraco, como na
    vida real — senão a cada visita o alerta pularia de peça.
    """
    return _semente("peca", maquina_id, canal_id).uniform(0.5, 2.1)


def _valores_simulados(canal: dict, maquina_id: int, agora: datetime, tensao: float,
                       peso: float) -> list[float]:
    """
    Série dos últimos DIAS_SERIE dias, do mais antigo ao de hoje.

    Esta é a função a substituir quando o sensor real entrar: o resto do
    módulo só precisa da lista de valores.
    """
    rnd = _semente(maquina_id, agora.strftime("%Y-%m-%d"), canal["id"])
    base, alerta = canal["base"], canal["alerta"]
    # Desgaste do canal hoje: o histórico de falhas (tensao), o peso do canal
    # na máquina e a condição daquela peça. 1.0 = em cima do limite de alerta.
    desgaste = min(1.5, 0.22 * tensao + 1.05 * tensao * peso * _condicao_da_peca(maquina_id, canal["id"]))
    fim = base + (alerta - base) * desgaste
    # Peça folgada varia em torno do mesmo valor; peça gasta vem subindo.
    subida = max(0.25, 1 - 0.5 * desgaste) * rnd.uniform(0.92, 1.12)
    inicio = base + (fim - base) * subida
    serie = []
    for i in range(DIAS_SERIE):
        t = i / (DIAS_SERIE - 1)
        # Desgaste acelera no fim: curva quadrática, não reta.
        valor = inicio + (fim - inicio) * (t ** 1.8)
        serie.append(round(valor * rnd.uniform(0.97, 1.03), 3))
    return serie


def _nivel(canal: dict, valor: float) -> str:
    alerta, critico = canal["alerta"], canal["critico"]
    if canal.get("invertido"):          # pressão: o problema é cair
        if valor <= critico:
            return "critico"
        return "atencao" if valor <= alerta else "ok"
    if valor >= critico:
        return "critico"
    return "atencao" if valor >= alerta else "ok"


def _tendencia(serie: list[float]) -> str:
    if len(serie) < 6:
        return "estavel"
    antes, agora_ = sum(serie[:3]) / 3, sum(serie[-3:]) / 3
    if not antes:
        return "estavel"
    variacao = (agora_ - antes) / abs(antes)
    if variacao > 0.08:
        return "subindo"
    if variacao < -0.08:
        return "caindo"
    return "estavel"


def _prazo(risco: dict | None) -> str:
    if not risco or risco.get("dias") is None or risco.get("nivel") == "sem_dados":
        return "na próxima parada programada"
    dias = risco["dias"]
    if dias <= 0:
        return "nesta parada — o intervalo típico entre falhas já passou"
    if dias <= 2:
        return f"nas próximas {dias * 24} horas"
    return f"nos próximos {dias} dias"


def leituras(maquina_id: int, componentes: list[dict] | None = None, risco: dict | None = None,
             agora: datetime | None = None) -> dict:
    """
    Leituras atuais da máquina e as medidas protetivas que elas pedem.

    `componentes` vem de modelos_3d.componentes_da_config() e serve para
    nomear a peça; `risco` vem de risco_parada e inclina a simulação.
    """
    agora = agora or datetime.now()
    nome_familia = familia(componentes)
    nomes = {c.get("component_id"): c.get("name") for c in (componentes or [])}
    tensao = _TENSAO.get((risco or {}).get("nivel", "sem_dados"), 0.35)

    canais, medidas = [], []
    for canal in _canais(nome_familia):
        peso = 1.0 if canal.get("principal") else 0.72
        serie = _valores_simulados(canal, maquina_id, agora, tensao, peso)
        valor = serie[-1]
        nivel = _nivel(canal, valor)
        canais.append({
            "id": canal["id"], "nome": canal["nome"], "unidade": canal["unidade"],
            "valor": valor, "alerta": canal["alerta"], "critico": canal["critico"],
            "invertido": bool(canal.get("invertido")), "nivel": nivel,
            "tendencia": _tendencia(serie), "serie": serie,
            "componente": canal["componente"],
            "componente_nome": nomes.get(canal["componente"]) or canal["componente"],
            "desde": (agora - timedelta(days=DIAS_SERIE - 1)).strftime("%d/%m"),
        })
        if nivel != "ok":
            medidas.append({
                "canal": canal["id"], "nivel": nivel,
                "titulo": canal["medida"],
                "porque": canal["porque"],
                "componente": canal["componente"],
                "componente_nome": nomes.get(canal["componente"]) or canal["componente"],
                "leitura": f"{canal['nome']}: {valor} {canal['unidade']} "
                           f"({'mínimo' if canal.get('invertido') else 'limite'} {canal['alerta']} {canal['unidade']})",
                "prazo": _prazo(risco),
            })

    medidas.sort(key=lambda m: 0 if m["nivel"] == "critico" else 1)
    pior = "critico" if any(c["nivel"] == "critico" for c in canais) else (
        "atencao" if any(c["nivel"] == "atencao" for c in canais) else "ok")

    return {
        "simulado": True,                 # vira False quando o sensor real entrar
        "familia": nome_familia,
        "atualizado_em": agora.strftime("%d/%m/%Y %H:%M"),
        "nivel": pior,
        "canais": canais,
        "medidas": medidas,
        "aviso": ("Dados de sensor simulados para teste — o sensor físico ainda não foi instalado. "
                  "Os valores seguem o histórico de falhas da máquina para a tela poder ser avaliada."),
    }

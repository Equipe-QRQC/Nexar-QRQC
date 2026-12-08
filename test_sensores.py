"""Testes das leituras de sensor simuladas e das medidas protetivas."""

from datetime import datetime

import sensores

AGORA = datetime(2026, 12, 8, 10, 0)
OUTRO_DIA = datetime(2026, 12, 9, 10, 0)

ROBO = [{"component_id": c, "name": n} for c, n in
        [("base", "Base"), ("eixo1", "Carrossel"), ("eixo2", "Braço inferior"),
         ("eixo3", "Braço superior"), ("eixo6", "Flange"), ("chicote", "Chicote de cabos")]]
BOMBA = [{"component_id": c, "name": n} for c, n in
         [("voluta", "Carcaça espiral"), ("selo", "Selo mecânico"), ("mancal", "Mancal")]]

ALTO = {"nivel": "alto", "dias": 0}
BAIXO = {"nivel": "baixo", "dias": 15}


def test_sempre_marcado_como_simulado():
    d = sensores.leituras(1, ROBO, BAIXO, AGORA)
    assert d["simulado"] is True
    assert "simulad" in d["aviso"].lower()


def test_familia_vem_dos_componentes_do_modelo():
    assert sensores.familia(ROBO) == "robo"
    assert sensores.familia(BOMBA) == "bomba"
    assert sensores.familia([]) == "generico"


def test_mesmo_dia_mesma_maquina_da_o_mesmo_numero():
    a = sensores.leituras(1, ROBO, BAIXO, AGORA)
    b = sensores.leituras(1, ROBO, BAIXO, AGORA.replace(hour=18))
    assert [c["valor"] for c in a["canais"]] == [c["valor"] for c in b["canais"]]


def test_dia_diferente_muda_a_leitura():
    a = sensores.leituras(1, ROBO, BAIXO, AGORA)
    b = sensores.leituras(1, ROBO, BAIXO, OUTRO_DIA)
    assert [c["valor"] for c in a["canais"]] != [c["valor"] for c in b["canais"]]


def test_maquinas_diferentes_nao_sao_clones():
    a = sensores.leituras(1, ROBO, BAIXO, AGORA)
    b = sensores.leituras(2, ROBO, BAIXO, AGORA)
    assert [c["valor"] for c in a["canais"]] != [c["valor"] for c in b["canais"]]


def test_risco_alto_puxa_o_canal_principal_para_cima():
    folgada = sensores.leituras(3, ROBO, BAIXO, AGORA)["canais"][0]
    tensionada = sensores.leituras(3, ROBO, ALTO, AGORA)["canais"][0]
    assert tensionada["valor"] > folgada["valor"]


def test_canal_invertido_alerta_quando_a_pressao_cai():
    canal = {"id": "p", "alerta": 3.2, "critico": 2.4, "invertido": True}
    assert sensores._nivel(canal, 4.0) == "ok"
    assert sensores._nivel(canal, 3.0) == "atencao"
    assert sensores._nivel(canal, 2.0) == "critico"


def test_serie_termina_no_valor_mostrado():
    for c in sensores.leituras(5, BOMBA, ALTO, AGORA)["canais"]:
        assert len(c["serie"]) == sensores.DIAS_SERIE
        assert c["serie"][-1] == c["valor"]


def test_medida_so_aparece_para_canal_fora_da_faixa():
    d = sensores.leituras(5, BOMBA, ALTO, AGORA)
    fora = {c["id"] for c in d["canais"] if c["nivel"] != "ok"}
    assert {m["canal"] for m in d["medidas"]} == fora


def test_prazo_segue_o_risco_de_parada():
    assert "parada programada" in sensores._prazo(None)
    assert "parada programada" in sensores._prazo({"nivel": "sem_dados", "dias": None})
    assert "já passou" in sensores._prazo({"nivel": "alto", "dias": 0})
    assert "48 horas" in sensores._prazo({"nivel": "alto", "dias": 2})
    assert "9 dias" in sensores._prazo({"nivel": "medio", "dias": 9})


def test_medida_critica_vem_antes_da_de_atencao():
    d = sensores.leituras(7, ROBO, ALTO, AGORA)
    niveis = [m["nivel"] for m in d["medidas"]]
    assert niveis == sorted(niveis, key=lambda n: 0 if n == "critico" else 1)


def test_ponto_fraco_da_maquina_nao_muda_de_um_dia_para_o_outro():
    # a condição da peça é fixa por máquina: o alerta não pula de peça a cada dia
    hoje = sensores._condicao_da_peca(4, "vibracao_eixo2")
    assert hoje == sensores._condicao_da_peca(4, "vibracao_eixo2")
    assert hoje != sensores._condicao_da_peca(5, "vibracao_eixo2")

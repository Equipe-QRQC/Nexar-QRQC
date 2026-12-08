"""Testes da estimativa de risco de parada (lógica pura, sem banco)."""

from datetime import datetime, timedelta

import risco_parada as rp

AGORA = datetime(2026, 12, 8, 12, 0)


def oc(dias_atras, aberta=False, parou=False, recorrente=False, componente=None):
    return {"quando": AGORA - timedelta(days=dias_atras), "aberta": aberta,
            "parou": parou, "recorrente": recorrente, "componente": componente}


def test_poucas_ocorrencias_nao_estima():
    r = rp._de_ocorrencias([oc(30), oc(10)], AGORA)
    assert r["nivel"] == "sem_dados"
    assert r["dias"] is None


def test_ritmo_regular_calcula_intervalo_medio():
    # falhas a cada 10 dias, a última há 1 dia
    r = rp._de_ocorrencias([oc(31), oc(21), oc(11), oc(1)], AGORA)
    assert r["intervalo_medio"] == 10.0
    assert r["nivel"] == "baixo"
    assert r["dias"] == 9


def test_passou_do_intervalo_vira_risco_alto():
    # falhas a cada 10 dias, mas a última foi há 12
    r = rp._de_ocorrencias([oc(42), oc(32), oc(22), oc(12)], AGORA)
    assert r["nivel"] == "alto"
    assert r["dias"] == 0
    assert "Já passou do intervalo típico" in r["resumo"]


def test_agravantes_encurtam_a_janela():
    base = [oc(31), oc(21), oc(11), oc(1)]
    agravada = [oc(31, componente="rolamento"), oc(21), oc(11, componente="rolamento"),
                oc(1, aberta=True, recorrente=True)]
    assert rp._de_ocorrencias(agravada, AGORA)["dias"] < rp._de_ocorrencias(base, AGORA)["dias"]
    assert len(rp._de_ocorrencias(agravada, AGORA)["motivos"]) == 3


def test_agravantes_nao_passam_do_piso():
    # mesmo com todos os agravantes, a janela não cai abaixo de FATOR_MINIMO
    tudo = [oc(40, componente="selo"), oc(30, componente="selo"), oc(20, componente="selo"),
            oc(4), oc(1, aberta=True, recorrente=True, componente="selo")]
    r = rp._de_ocorrencias(tudo, AGORA)
    medio = r["intervalo_medio"]
    assert r["dias"] >= round(medio * rp.FATOR_MINIMO - r["desde_ultima"]) - 1


def test_confianca_sobe_com_historico_regular():
    regulares = [oc(70 - 10 * i) for i in range(8)]          # 7 intervalos iguais
    irregulares = [oc(70), oc(69), oc(40), oc(2)]             # 3 intervalos dispersos
    assert rp._de_ocorrencias(regulares, AGORA)["confianca"] == "alta"
    assert rp._de_ocorrencias(irregulares, AGORA)["confianca"] == "baixa"


def test_duas_falhas_no_mesmo_dia_nao_zeram_o_intervalo():
    r = rp._de_ocorrencias([oc(20), oc(20), oc(10), oc(1)], AGORA)
    assert r["intervalo_medio"] > 0


def test_ordem_poe_o_mais_urgente_na_frente():
    alto = {"nivel": "alto", "dias": 0}
    medio = {"nivel": "medio", "dias": 3}
    sem = {"nivel": "sem_dados", "dias": None}
    assert sorted([sem, medio, alto], key=rp.ordem) == [alto, medio, sem]

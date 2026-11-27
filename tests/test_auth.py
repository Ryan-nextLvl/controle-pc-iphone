import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import FakeFaceID
from controle.auth import Authenticator, Blocked, Denied, new_enrollment


def register(auth, phone, code):
    auth.finish_enrollment(code, phone.create(json.loads(auth.start_enrollment(code))))


def sign_in(auth, phone):
    auth.finish_login(phone.get(json.loads(auth.start_login())))


@pytest.fixture
def auth(cfg, clock):
    return Authenticator(cfg, clock)


@pytest.fixture
def phone(auth, cfg, clock):
    device = FakeFaceID()
    register(auth, device, new_enrollment(cfg.data_dir, clock))
    return device


def wait(auth, clock):
    clock.now += auth.retry_after()


def test_cadastra_e_entra(auth, phone):
    sign_in(auth, phone)


def test_cadastro_sobrevive_a_reinicio(cfg, clock, phone):
    sign_in(Authenticator(cfg, clock), phone)


def test_codigo_vale_uma_vez(auth, cfg, clock):
    code = new_enrollment(cfg.data_dir, clock)
    register(auth, FakeFaceID(), code)
    with pytest.raises(Denied):
        auth.start_enrollment(code)


def test_codigo_expira_em_10_minutos(auth, cfg, clock):
    code = new_enrollment(cfg.data_dir, clock)
    clock.now += 601
    with pytest.raises(Denied):
        auth.start_enrollment(code)


def test_codigo_aceita_minusculas_hifen_e_espacos(auth, cfg, clock):
    code = new_enrollment(cfg.data_dir, clock)
    auth.start_enrollment(f" {code.lower().replace('-', ' ')} ")


def test_novo_codigo_apaga_o_iphone_anterior(auth, cfg, clock, phone):
    new_enrollment(cfg.data_dir, clock)
    with pytest.raises(Denied):
        auth.start_login()


def test_recusa_outro_aparelho(auth, phone):
    intruder = FakeFaceID()
    intruder.id = phone.id  # mesmo identificador, chave diferente
    with pytest.raises(Denied):
        sign_in(auth, intruder)


@pytest.mark.parametrize("wrong", [{"verified": False}, {"origin": "https://mal.exemplo.com"}, {"rp_id": "mal.com"}])
def test_exige_rosto_e_o_endereco_certo(auth, cfg, clock, wrong):
    with pytest.raises(Denied):
        register(auth, FakeFaceID(**wrong), new_enrollment(cfg.data_dir, clock))


def test_resposta_antiga_nao_vale_de_novo(auth, phone):
    response = phone.get(json.loads(auth.start_login()))
    auth.finish_login(response)
    with pytest.raises(Denied):
        auth.finish_login(response)


def test_desafio_expira(auth, clock, phone):
    options = json.loads(auth.start_login())
    clock.now += 121
    with pytest.raises(Denied):
        auth.finish_login(phone.get(options))


def test_lixo_do_cliente_e_recusado_sem_quebrar(auth, phone, clock):
    for junk in ({}, {"response": 1}, {"response": {"clientDataJSON": "####"}}):
        wait(auth, clock)
        with pytest.raises(Denied):
            auth.finish_login(junk)


def test_atraso_cresce_e_sobrevive_a_reinicio(cfg, clock):
    auth = Authenticator(cfg, clock)
    waits = []
    for _ in range(6):
        with pytest.raises(Denied) as denied:
            auth.start_enrollment("ERRADO00")
        waits.append(denied.value.retry_after)
        with pytest.raises(Blocked):
            Authenticator(cfg, clock).start_enrollment("ERRADO00")
        clock.now += waits[-1]
    assert waits == [1, 2, 4, 8, 300, 600]


def test_tentativas_simultaneas_contam_como_uma(auth, cfg, clock):
    new_enrollment(cfg.data_dir, clock)

    def attempt(_):
        try:
            auth.start_enrollment("ERRADO00")
        except (Denied, Blocked):
            pass

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(attempt, range(8)))
    assert auth.failures == 1

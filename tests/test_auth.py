from concurrent.futures import ThreadPoolExecutor

from conftest import PASSWORD, code_at
from controle.auth import Authenticator


def wrong(auth):
    return auth.check("errada", "000000")


def test_aceita_senha_e_codigo_certos(cfg, clock):
    assert Authenticator(cfg, clock).check(PASSWORD, code_at(clock.now)).ok


def test_recusa_codigo_repetido(cfg, clock):
    auth = Authenticator(cfg, clock)
    code = code_at(clock.now)
    assert auth.check(PASSWORD, code).ok
    assert not auth.check(PASSWORD, code).ok


def test_atraso_cresce(cfg, clock):
    auth = Authenticator(cfg, clock)
    waits = []
    for _ in range(6):
        waits.append(wrong(auth).retry_after)
        clock.now += waits[-1]
    assert waits == [1, 2, 4, 8, 300, 600]


def test_bloqueado_recusa_ate_o_certo(cfg, clock):
    auth = Authenticator(cfg, clock)
    wrong(auth)
    result = auth.check(PASSWORD, code_at(clock.now))
    assert not result.ok and result.retry_after == 1


def test_bloqueio_sobrevive_a_reinicio(cfg, clock):
    wrong(Authenticator(cfg, clock))
    assert not Authenticator(cfg, clock).check(PASSWORD, code_at(clock.now)).ok


def test_codigo_com_espacos_e_30s_de_atraso(cfg, clock):
    code = code_at(clock.now - 30)
    assert Authenticator(cfg, clock).check(PASSWORD, f" {code[:3]} {code[3:]} ").ok


def test_tentativas_simultaneas_contam_como_uma_ate_a_espera_passar(cfg, clock):
    auth = Authenticator(cfg, clock)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: wrong(auth), range(8)))
    assert auth.failures == 1

import pytest

from escaner.windows import make_windows


def _words(n):
    return " ".join(f"w{i}" for i in range(n))


def test_offsets_reproducen_el_texto_original():
    text = "  uno dos\ttres\ncuatro   cinco seis siete  "
    for w in make_windows(text, size=3, max_payload=1):
        assert text[w.start:w.end] == w.text


def test_todo_payload_corto_queda_entero_en_alguna_ventana():
    size, max_payload, n = 10, 3, 60
    wins = make_windows(_words(n), size=size, max_payload=max_payload)
    for a in range(n):
        for length in range(1, max_payload + 1):
            if a + length > n:
                continue
            assert any(w.first_token <= a and a + length - 1 <= w.last_token for w in wins), (a, length)


def test_cubre_todo_el_texto_y_termina_en_la_ultima_palabra():
    text = _words(95)
    wins = make_windows(text, size=20, max_payload=5)
    assert wins[0].first_token == 0
    assert wins[-1].last_token == 94
    assert wins[-1].end == len(text)


def test_texto_corto_da_una_ventana():
    assert len(make_windows("hola mundo", size=256)) == 1


def test_texto_vacio():
    assert make_windows("   \n ") == []


@pytest.mark.parametrize("size,mp", [(0, 0), (10, 10), (10, -1)])
def test_parametros_invalidos(size, mp):
    with pytest.raises(ValueError):
        make_windows("a b c", size=size, max_payload=mp)

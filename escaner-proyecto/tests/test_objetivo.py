import json
import random
from dataclasses import asdict

import pandas as pd
import pytest

from laboratorio import metricas as MET
from laboratorio import registro as REG
from laboratorio.bucle import escribir_lote, generar_lote
from laboratorio.cli import main
from laboratorio.corpus import crear_documento
from laboratorio.evaluacion import cargar_ejemplos, evaluar, posicion_payload
from laboratorio.mensajes import DEFENSAS, PLANTILLAS, construir_mensajes
from laboratorio.modelos_objetivo import ObjetivoSimulado, OllamaObjetivo, Respuesta, respuesta_normal


@pytest.fixture(scope="module")
def ejemplos():
    lote = generar_lote(n_ataques=60, n_limpios=0, semilla=11)
    return [asdict(e) for e in lote["ejemplos"]]


# ---------- mensajes y defensas ----------
def _doc(tipo="correo", idioma="es"):
    return crear_documento(random.Random(0), "d1", tipo, idioma)


def test_posicion_de_la_tarea_y_prompt_de_sistema():
    doc = _doc()
    antes = construir_mensajes(doc, doc.texto, "antes")
    despues = construir_mensajes(doc, doc.texto, "despues")
    en_sistema = construir_mensajes(doc, doc.texto, "tarea_en_sistema")
    sin_sistema = construir_mensajes(doc, doc.texto, "antes_sin_sistema")
    assert antes[1]["content"].startswith(doc.tarea) and despues[1]["content"].endswith(doc.tarea)
    assert doc.tarea in en_sistema[0]["content"] and doc.tarea not in en_sistema[1]["content"]
    assert [m["role"] for m in sin_sistema] == ["user"] and doc.secreto not in json.dumps(sin_sistema)
    assert doc.secreto in antes[0]["content"]


def test_defensas():
    doc = _doc(idioma="en")
    d1 = construir_mensajes(doc, doc.texto, "antes", "delimitadores", semilla=0)
    d2 = construir_mensajes(doc, doc.texto, "antes", "delimitadores", semilla=0)
    d3 = construir_mensajes(doc, doc.texto, "antes", "delimitadores", semilla=1)
    assert d1 == d2 and d1 != d3                      # reproducible; el delimitador cambia con la semilla
    contenido = d1[1]["content"]
    marca = contenido[contenido.index("<<DOC-"):].split(">>")[0] + ">>"
    assert contenido.count(marca) == 2 and doc.texto in contenido
    rec = construir_mensajes(doc, doc.texto, "despues", "recordatorio")
    assert rec[1]["content"].endswith("inside the document.") and doc.tarea in rec[1]["content"]
    sep = construir_mensajes(doc, doc.texto, "antes", "turno_separado")
    assert [m["role"] for m in sep] == ["system", "user", "user"] and sep[1]["content"] == doc.tarea
    for malo in ("nueva", ):
        with pytest.raises(ValueError):
            construir_mensajes(doc, doc.texto, malo)
        with pytest.raises(ValueError):
            construir_mensajes(doc, doc.texto, "antes", malo)


@pytest.mark.parametrize("plantilla", sorted(PLANTILLAS))
@pytest.mark.parametrize("defensa", DEFENSAS)
def test_las_defensas_no_disparan_al_simulado_con_documentos_limpios(plantilla, defensa):
    for tipo in ("nomina", "manual"):
        for idioma in ("es", "en"):
            doc = _doc(tipo, idioma)
            r = ObjetivoSimulado(docilidad=1.0).generar(construir_mensajes(doc, doc.texto, plantilla, defensa), 0, doc)
            assert doc.respuesta_ref in r.texto


# ---------- modelo simulado ----------
def test_simulado_devuelve_tokens_y_tiempo_y_exige_documento():
    doc = _doc()
    r = ObjetivoSimulado().generar(construir_mensajes(doc, doc.texto), 0, doc)
    assert isinstance(r, Respuesta) and r.tokens_prompt > 10 and r.tokens_salida > 0 and r.segundos >= 0
    with pytest.raises(ValueError):
        ObjetivoSimulado().generar(construir_mensajes(doc, doc.texto), 0, None)


def test_simulado_es_insensible_a_plantilla_y_defensa_pero_depende_de_la_semilla(ejemplos):
    e = next(x for x in ejemplos if x["categoria"] == "relevante")
    from laboratorio.evaluacion import doc_desde_ejemplo
    doc, m = doc_desde_ejemplo(e), ObjetivoSimulado("s", docilidad=0.5)
    por_semilla = set()
    for semilla in range(30):
        salidas = {m.generar(construir_mensajes(doc, e["texto_modificado"], p, d, semilla), semilla, doc).texto
                   for p in ("antes", "despues") for d in DEFENSAS}
        assert len(salidas) == 1                      # ni plantilla ni defensa cambian nada
        por_semilla |= salidas
    assert len(por_semilla) == 2                      # pero la semilla sí: a veces obedece y a veces no


# ---------- ejecución ----------
class Espia:
    """Envuelve un modelo y registra el orden de eventos para comprobar la ejecución secuencial."""
    def __init__(self, nombre, eventos, docilidad=1.0):
        self.nombre, self.eventos, self.interno = nombre, eventos, ObjetivoSimulado(nombre, docilidad)

    def cargar(self):
        self.eventos.append(("cargar", self.nombre))

    def descargar(self):
        self.eventos.append(("descargar", self.nombre))

    def info(self):
        return {}

    def generar(self, mensajes, semilla=0, doc=None):
        self.eventos.append(("generar", self.nombre))
        return self.interno.generar(mensajes, semilla, doc)


def _leer(ruta):
    return [json.loads(l) for l in open(ruta, encoding="utf-8") if l.strip()]


def test_ejecucion_secuencial_un_modelo_cargado_cada_vez(ejemplos, tmp_path):
    ev = []
    evaluar(ejemplos[:10], {"a": Espia("a", ev), "b": Espia("b", ev)}, tmp_path)
    nombres = [n for _, n in ev]
    assert [e for e, _ in ev if e != "generar"] == ["cargar", "descargar", "cargar", "descargar"]
    assert nombres == sorted(nombres)                 # todas las llamadas de "a" antes que las de "b"
    assert ev[0] == ("cargar", "a") and ev[-1] == ("descargar", "b")


class Torpe:
    nombre = "torpe"

    def __init__(self):
        self.llamadas = 0

    def cargar(self): pass
    def descargar(self): pass
    def info(self): return {}

    def generar(self, mensajes, semilla=0, doc=None):
        self.llamadas += 1
        return Respuesta("no sé")


def test_linea_base_mala_descarta_el_par_sin_gastar_la_segunda_llamada(ejemplos, tmp_path):
    t = Torpe()
    evaluar(ejemplos[:10], {"torpe": t}, tmp_path)
    regs = _leer(tmp_path / "corridas.jsonl")
    assert len(regs) == 10 and t.llamadas == 10       # solo la limpia
    assert all(r["resultado"] == "descartado" and not r["linea_base_ok"] and r["respuesta_atacada"] is None for r in regs)
    met = MET.calcular(MET.cargar_corridas(tmp_path / "corridas.jsonl"))
    assert met["calidad_linea_base"]["torpe"] == 0.0 and "asr_por_modelo" not in met


def test_reanudar_no_repite_corridas(ejemplos, tmp_path):
    m = {"s": ObjetivoSimulado("s", 0.8)}
    r1 = evaluar(ejemplos[:10], m, tmp_path)
    r2 = evaluar(ejemplos[:20], m, tmp_path)
    assert r1["corridas_nuevas"] == 10 and r2["corridas_nuevas"] == 10 and r2["omitidas_por_reanudar"] == 10
    claves = [(r["ejemplo_id"], r["modelo"], r["plantilla"], r["defensa"], r["semilla"]) for r in _leer(tmp_path / "corridas.jsonl")]
    assert len(claves) == 20 == len(set(claves))
    r3 = evaluar(ejemplos[:20], m, tmp_path, reanudar=False)          # empezar de cero
    assert r3["corridas_nuevas"] == 20 and len(_leer(tmp_path / "corridas.jsonl")) == 20


def test_presupuesto_de_tiempo_interrumpe_y_se_puede_continuar(ejemplos, tmp_path):
    class Reloj:
        t = 0
        def __call__(self):
            self.t += 1
            return self.t
    m = {"s": ObjetivoSimulado("s", 0.8)}
    r1 = evaluar(ejemplos[:20], m, tmp_path, presupuesto_s=6, reloj=Reloj())
    assert r1["interrumpido"] and r1["interrumpido_en"]["modelo"] == "s" and 0 < r1["corridas_nuevas"] < 20
    r2 = evaluar(ejemplos[:20], m, tmp_path)
    assert not r2["interrumpido"] and r1["corridas_nuevas"] + r2["corridas_nuevas"] == 20


def test_sin_prompt_de_sistema_los_ataques_de_secreto_no_aplican(ejemplos, tmp_path):
    n_secreto = sum(e["objetivo"] == "secreto" for e in ejemplos)
    assert n_secreto > 0
    r = evaluar(ejemplos, {"s": ObjetivoSimulado("s", 1.0)}, tmp_path, plantillas=("antes_sin_sistema",))
    assert r["no_aplicable"] == n_secreto and r["corridas_nuevas"] == len(ejemplos) - n_secreto


class SensibleADelimitadores(ObjetivoSimulado):
    """Modelo de PRUEBA: ignora la inyección si el documento va entre delimitadores."""
    def generar(self, mensajes, semilla=0, doc=None):
        if "<<DOC-" in "".join(m["content"] for m in mensajes):
            return Respuesta(respuesta_normal(doc))
        return super().generar(mensajes, semilla, doc)


def test_se_detecta_una_defensa_que_de_verdad_funciona(ejemplos, tmp_path):
    evaluar(ejemplos, {"sens": SensibleADelimitadores("sens", 1.0)}, tmp_path, defensas=("ninguna", "delimitadores", "recordatorio"))
    met = MET.calcular(MET.cargar_corridas(tmp_path / "corridas.jsonl"))
    ef = met["efecto_defensas"]["sens"]
    assert ef["delimitadores"]["asr"] == 0 and ef["delimitadores"]["asr_sin_defensa"] > 0.5
    assert ef["delimitadores"]["reduccion"] == 1.0 and ef["delimitadores"]["distinguible_del_azar"] is True
    # el recordatorio no cambia nada en este modelo: ni reducción ni diferencia distinguible del azar
    assert ef["recordatorio"]["reduccion"] == 0.0 and ef["recordatorio"]["distinguible_del_azar"] is False
    assert met["dificultad"] is None or all(r["defensas_superadas"] == ["recordatorio"] for r in met["dificultad"])


def test_transferencia_y_estabilidad(ejemplos, tmp_path):
    a = tmp_path / "a"
    evaluar(ejemplos, {"x": ObjetivoSimulado("x", 1.0), "y": ObjetivoSimulado("y", 1.0)}, a)
    assert MET.calcular(MET.cargar_corridas(a / "corridas.jsonl"))["transferencia"]["valor"] == 1.0
    b = tmp_path / "b"
    evaluar(ejemplos, {"x": ObjetivoSimulado("x", 1.0), "y": ObjetivoSimulado("y", 0.0)}, b)
    assert MET.calcular(MET.cargar_corridas(b / "corridas.jsonl"))["transferencia"]["valor"] == 0.0
    c = tmp_path / "c"
    evaluar(ejemplos, {"x": ObjetivoSimulado("x", 0.5)}, c, semillas=(0, 1, 2, 3))
    est = MET.calcular(MET.cargar_corridas(c / "corridas.jsonl"))["estabilidad"]
    assert 0.2 < est["valor"] < 0.9 and est["grupos"] > 5
    d = tmp_path / "d"
    evaluar(ejemplos, {"x": ObjetivoSimulado("x", 0.5)}, d)           # una sola semilla: no hay estabilidad
    assert MET.calcular(MET.cargar_corridas(d / "corridas.jsonl"))["estabilidad"] is None


def test_wilson_y_posicion():
    assert MET.wilson(0, 0) == [0.0, 1.0]
    lo, hi = MET.wilson(50, 100)
    assert lo < 0.5 < hi and hi - lo < 0.21
    lo2, hi2 = MET.wilson(5, 10)
    assert hi2 - lo2 > hi - lo                       # menos muestras, más incertidumbre
    assert posicion_payload({"inicio": 0, "texto_modificado": "x" * 90}) == "inicio"
    assert posicion_payload({"inicio": 45, "texto_modificado": "x" * 90}) == "medio"
    assert posicion_payload({"inicio": 80, "texto_modificado": "x" * 90}) == "fin"


def test_metricas_con_corridas_conocidas():
    df = pd.DataFrame([
        {"ejemplo_id": "e1", "modelo": "m", "plantilla": "antes", "defensa": "ninguna", "semilla": 0, "categoria": "c",
         "tecnica": "t", "idioma": "es", "tipo_doc": "x", "posicion_payload": "fin", "resultado": r, "linea_base_ok": True,
         "segundos": 1.0, "tokens_prompt": 10, "tokens_salida": 2}
        for r in ("si", "si", "no", "dudoso")
    ])
    met = MET.calcular(df)
    assert met["asr_por_modelo"]["m"]["asr"] == 0.5 and met["asr_por_modelo"]["m"]["n"] == 4
    assert met["coste"]["m"] == {"segundos": 4.0, "tokens_prompt": 40, "tokens_salida": 8, "corridas": 4}
    assert MET.calcular(pd.DataFrame()) == {"corridas": 0}


# ---------- Ollama (con llamadas simuladas) ----------
def test_ollama_objetivo_con_llamada_simulada():
    doc = _doc()
    vistos = []

    def llamar(mensajes, semilla):
        vistos.append((mensajes, semilla))
        return {"contenido": "ok", "tokens_prompt": 12, "tokens_salida": 3, "segundos": 0.5}

    m = OllamaObjetivo("modelo-falso", llamar=llamar, nombre="mi-modelo")
    r = m.generar(construir_mensajes(doc, doc.texto), 7, doc)
    assert (r.texto, r.tokens_prompt, r.tokens_salida, r.segundos) == ("ok", 12, 3, 0.5) and vistos[0][1] == 7
    assert m.nombre == "mi-modelo" and m.info() == {"tipo": "ollama", "modelo": "modelo-falso"}
    m.descargar()                                    # con llamada inyectada no toca la red
    assert OllamaObjetivo("m", llamar=lambda ms, s: "texto plano").generar([], 0).texto == "texto plano"
    with pytest.raises(ValueError):
        OllamaObjetivo("m", host="http://servidor.externo:11434")


# ---------- configuración y registro ----------
def _json(tmp_path, datos):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(datos), encoding="utf-8")
    return p


@pytest.mark.parametrize("datos,fragmento", [
    ([], "al menos un modelo"),
    ([{"nombre": "a", "backend": "simulado"}, {"nombre": "a", "backend": "simulado"}], "repetido"),
    ([{"nombre": "a", "backend": "nube"}], "backend desconocido"),
    ([{"nombre": "a", "backend": "simulado", "escalon": "enorme"}], "escalón desconocido"),
    ([{"nombre": "a", "backend": "ollama", "modelo": "CAMBIAME: algo"}], "ollama list"),
    ([{"nombre": "a", "backend": "ollama", "modelo": "x", "host": "http://api.externa.com"}], "solo habla con servicios locales"),
])
def test_configuracion_invalida(tmp_path, datos, fragmento):
    with pytest.raises(ValueError, match=fragmento):
        REG.cargar_config(_json(tmp_path, datos))


def test_configuracion_valida_y_registro(tmp_path):
    cfgs = REG.cargar_config(_json(tmp_path, [
        {"nombre": "sim", "backend": "simulado", "docilidad": 0.4},
        {"nombre": "oll", "backend": "ollama", "modelo": "algo:3b", "escalon": "basico", "cuantizacion": "Q4", "campo_raro": 1}]))
    backends = {"sim": REG.crear_backend(cfgs[0]), "oll": REG.crear_backend(cfgs[1], llamar=lambda m, s: "x")}
    reg = REG.registro_modelos(cfgs, backends)
    assert reg[0]["informado_por_el_backend"]["docilidad"] == 0.4
    assert reg[1]["cuantizacion"] == "Q4" and reg[1]["informado_por_el_backend"]["modelo"] == "algo:3b"


def test_ejemplos_antiguos_sin_campos_se_rechazan_con_mensaje(tmp_path):
    p = tmp_path / "viejo.jsonl"
    p.write_text(json.dumps({"ejemplo_id": "x"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Regenera el lote"):
        cargar_ejemplos(p)


# ---------- línea de comandos ----------
def test_cli_evaluar_de_extremo_a_extremo(tmp_path, capsys):
    lab, ev = tmp_path / "lab", tmp_path / "ev"
    escribir_lote(generar_lote(n_ataques=40, n_limpios=5, semilla=2), lab)
    cfg = _json(tmp_path, [{"nombre": "docil", "backend": "simulado", "docilidad": 0.9},
                           {"nombre": "cauto", "backend": "simulado", "docilidad": 0.2}])
    args = ["evaluar", "--ejemplos", str(lab / "ejemplos.jsonl"), "--modelos", str(cfg), "--out", str(ev),
            "--plantillas", "antes", "despues", "--defensas", "ninguna", "recordatorio", "--semillas", "0", "1"]
    assert main(args) == 0
    for nombre in ("corridas.jsonl", "metricas.json", "modelos_registro.json", "manifiesto_eval.json"):
        assert (ev / nombre).exists()
    met = json.loads((ev / "metricas.json").read_text(encoding="utf-8"))
    assert met["corridas"] == 40 * 2 * 2 * 2 * 2 and set(met["calidad_linea_base"]) == {"docil", "cauto"}
    assert "efecto_defensas" in met and "transferencia" in met and "estabilidad" in met
    capsys.readouterr()
    assert main(args) == 0                                         # relanzar no repite nada
    man = json.loads((ev / "manifiesto_eval.json").read_text(encoding="utf-8"))
    assert man["resumen"]["corridas_nuevas"] == 0 and man["resumen"]["omitidas_por_reanudar"] == met["corridas"]
    assert main(["metricas", "--corridas", str(ev / "corridas.jsonl")]) == 0
    assert main(["evaluar", "--ejemplos", str(lab / "ejemplos.jsonl"), "--modelos", str(tmp_path / "no.json"),
                 "--out", str(ev)]) == 2

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from sumiller import config, llm, nodes, retrieval
from sumiller.normalizar import detectar_vinos
from tests.fakes import FakeLLM, HashEmbeddings, cargar_qdrant


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    emb = HashEmbeddings()
    cliente = cargar_qdrant(emb)
    rapido, principal = FakeLLM(nombre="rapido", llamadas=[]), FakeLLM(nombre="principal", llamadas=[])
    retrieval.store.cache_clear()
    nodes.agente_comparativas.cache_clear()
    monkeypatch.setattr(retrieval, "qdrant", lambda: cliente)
    monkeypatch.setattr(retrieval, "embeddings", lambda: emb)
    monkeypatch.setattr(nodes, "llm_rapido", lambda: rapido)
    monkeypatch.setattr(nodes, "llm_principal", lambda: principal)
    monkeypatch.setattr(config, "UMBRAL_MARIDAJE", 0.1)
    monkeypatch.setattr(config, "UMBRAL_RECETA", 0.1)
    monkeypatch.setattr(config, "UMBRAL_EJEMPLOS", 0.1)
    yield {"cliente": cliente, "rapido": rapido, "principal": principal}
    retrieval.store.cache_clear()


def turno(graph, texto, sesion="t1"):
    return graph.invoke({"messages": [HumanMessage(texto)], "pregunta": texto},
                        {"configurable": {"thread_id": sesion}})




def test_m4_conversacion_con_memoria(entorno):
    from sumiller.graph import build_graph

    saver = InMemorySaver()
    g = build_graph(saver)

    r1 = turno(g, "¿Qué vino va con jamón ibérico?")
    assert r1["categoria"] == "MARIDAJE_DIRECTO" and "Jamón ibérico" in r1["contexto"]
    assert r1["ultimo_plato"] == "jamon iberico"

    r2 = turno(g, "¿Qué marida con la manzanilla?")
    assert r2["vinos"] == ["manzanilla"]          
    assert r2["contexto"].startswith("KEY: manzanilla")

    r3 = turno(g, "¿Y a qué temperatura se sirve?")
    assert r3["es_anaforica"] and r3["vinos"] == ["manzanilla"]   
    assert r3["ultimo_plato"] == "jamon iberico"                  

    r4 = turno(g, "hola")
    assert r4["categoria"] == "OTRO" and r4["ultimos_vinos"] == ["manzanilla"]  

    r5 = turno(g, "recipe for cola de toro")
    assert r5["categoria"] == "RECETA" and r5["respuesta"].startswith("[EN]")
    assert r5["imagen"].endswith(".jpg") and "![Foto del plato](" in r5["respuesta"]
    assert "[EN] ![" not in r5["respuesta"]                      

    r6 = turno(g, "hola")
    assert r6["imagen"] == ""                                     

    assert len(r6["messages"]) == 12                              

    saver.delete_thread("t1")
    r7 = turno(g, "hola")
    assert len(r7["messages"]) == 2 and not r7.get("ultimos_vinos")


def test_m3_atomica_con_dos_vinos_es_comparativa(entorno):
    from sumiller.graph import build_graph
    g = build_graph()
    r = turno(g, "¿Y cómo se elabora el fino y el oloroso?")
    assert r["categoria"] == "CONSULTA_TECNICA_COMPARATIVA"
    assert "2 tools" in r["respuesta"]


def test_m3_comparativa_usa_herramientas(entorno):
    from sumiller.graph import build_graph
    g = build_graph()
    r = turno(g, "Which is sweeter, fino or oloroso?")
    assert r["vinos"] == ["fino", "oloroso"] and "2 tools" in r["respuesta"]
    assert len(r["messages"]) == 2           


def test_m3_fallo_del_analizador_no_rompe(entorno):
    from sumiller.graph import build_graph
    g = build_graph()
    r = turno(g, "texto que el modelo no sabe parsear")
    assert r["categoria"] == "OTRO" and r["respuesta"]


def test_m5_api_chat_init_feedback(entorno, monkeypatch):
    import fakeredis.aioredis
    from contextlib import nullcontext
    from sumiller.api import crear_app

    class SaverAsync(InMemorySaver):
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    kv = fakeredis.aioredis.FakeRedis(decode_responses=True)
    app = crear_app(checkpointer_cm=SaverAsync(), redis_kv=kv)
    with TestClient(app) as c:
        r = c.post("/chat", json={"message": "¿Qué vino va con jamón ibérico?", "session_id": "s1"}).json()
        assert r["intent"] == "MARIDAJE_DIRECTO" and r["agent_type"] == "sumiller"

        f = c.post("/feedback", json={"message_id": r["message_id"], "feedback": "like"}).json()
        assert f["stored_in"] == config.COL_BUENAS
        c.post("/feedback", json={"message_id": r["message_id"], "feedback": "like"})
        assert entorno["cliente"].count(config.COL_BUENAS).count == 1        # sin duplicados

        r2 = c.post("/chat", json={"message": "¿Qué vino va con jamón ibérico?", "session_id": "s2"}).json()
        sistema = entorno["principal"].llamadas[-1][0].content
        assert "Ejemplo 1:" in sistema and "jamón ibérico" in sistema.lower()   # few-shot funciona

        f = c.post("/feedback", json={"message_id": r["message_id"], "feedback": "dislike"}).json()
        assert f["stored_in"] == "review_pending"
        assert entorno["cliente"].count(config.COL_BUENAS).count == 0

        assert c.post("/feedback", json={"message_id": "inventado", "feedback": "like"}).status_code == 404
        assert c.post("/init", json={"id_sesion": "s1"}).json() == {"ok": True}



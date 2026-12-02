import logging
from functools import lru_cache
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, trim_messages
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import config, prompts, retrieval
from .herramientas import HERRAMIENTAS
from .llm import llm_principal, llm_rapido
from .normalizar import VINOS, detectar_vinos, normalizar, detectar_idioma_rapido
from .schemas import Analisis
from .state import SumillerState

log = logging.getLogger(__name__)

CATS_VINO = {"MARIDAJE_INVERSO", "CONSULTA_TECNICA_ATOMICA", "CONSULTA_TECNICA_COMPARATIVA"}
CATS_COMIDA = {"MARIDAJE_DIRECTO", "RECETA"}
SIN_DATOS = "Lo siento, no he podido recuperar la información exacta de mis archivos en este momento."



def analizar(state: SumillerState) -> dict:
    modelo = llm_rapido().with_structured_output(Analisis)
    entrada = [
        SystemMessage(prompts.ANALIZADOR),
        HumanMessage(
            prompts.ANALIZADOR_USUARIO.format(
                mensaje=state["pregunta"],
                ultimo_vino=", ".join(VINOS[v] for v in state.get("ultimos_vinos", [])) or "-",
                ultimo_plato=state.get("ultimo_plato") or "-",
            )
        ),
    ]
    try:
        a: Analisis = modelo.invoke(entrada)
    except Exception:  # JSON inválido o fuera del esquema: no rompemos la conversación
        log.exception("Error al analizar la pregunta del usuario")
        a = Analisis(categoria="OTRO", idioma="es", es_anaforica=False)

    idioma = detectar_idioma_rapido(state["pregunta"], fallback=a.idioma or "es")

    return {
        "categoria": a.categoria,
        "idioma": idioma,
        "es_anaforica": a.es_anaforica,
        "entidad": a.entidad,
        "consultas": [a.consulta, a.consulta_alt],
        "vinos": [],
        "contexto": "",
        "ejemplos": "",
        "imagen": "",
        "respuesta": "",
    }


def resolver(state: SumillerState) -> dict:
    """Normalización y anáforas en Python puro, sin LLM."""
    categoria = state["categoria"]
    entidad = normalizar(state.get("entidad", ""))
    anaforica = state.get("es_anaforica", False) or not entidad
    vinos: list[str] = []

    if categoria in CATS_VINO:
        vinos = detectar_vinos(entidad) or detectar_vinos(state["pregunta"])
        if not vinos and anaforica:
            vinos = list(state.get("ultimos_vinos", []))
        if categoria == "CONSULTA_TECNICA_ATOMICA" and len(vinos) > 1:
            categoria = "CONSULTA_TECNICA_COMPARATIVA"
            entidad = " ".join(vinos)
        elif not vinos and not anaforica and categoria == "MARIDAJE_INVERSO":
            categoria = "MARIDAJE_DIRECTO"

    consultas = [normalizar(c) for c in state.get("consultas", [])]
    consultas = [c for c in dict.fromkeys([*consultas, entidad]) if c]
    return {"categoria": categoria, "entidad": entidad, "vinos": vinos, "consultas": consultas}


def ejemplos(state: SumillerState) -> dict:
    """Few-shot con respuestas valoradas con 'like', filtradas por la MISMA categoría."""
    if state["categoria"] == "OTRO":
        return {"ejemplos": ""}
    try:
        res = retrieval.buscar_ejemplos(
            state["entidad"] or state["pregunta"], state["categoria"]
        )
    except Exception:  # colección aún vacía o inexistente
        log.warning("Sin ejemplos valorados disponibles")
        return {"ejemplos": ""}
    texto = "\n\n".join(
        f"Ejemplo {i}:\nPregunta: {d.metadata.get('pregunta', '')}\nRespuesta: {d.metadata.get('respuesta', '')}"
        for i, (d, _) in enumerate(res, 1)
    )
    return {"ejemplos": texto}


def ruta_por_categoria(
    state: SumillerState,
) -> Literal["recuperar_maridajes", "recuperar_ficha", "recuperar_receta", "comparativa", "otro"]:
    return {
        "MARIDAJE_DIRECTO": "recuperar_maridajes",
        "MARIDAJE_INVERSO": "recuperar_ficha",
        "CONSULTA_TECNICA_ATOMICA": "recuperar_ficha",
        "CONSULTA_TECNICA_COMPARATIVA": "comparativa",
        "RECETA": "recuperar_receta",
    }.get(state["categoria"], "otro")


def recuperar_maridajes(state: SumillerState) -> dict:
    entidad = state.get("entidad", "").strip()
    if entidad:
        consultas = [entidad]
    else:
        consultas = [c for c in state.get("consultas", []) if c.strip()] or [state["pregunta"]]
    res = retrieval.buscar_maridajes(consultas)
    return {"contexto": retrieval.formatear([d for d, _ in res])}


def recuperar_ficha(state: SumillerState) -> dict:
    docs = retrieval.fichas_por_clave(state["vinos"][:1])
    return {"contexto": retrieval.formatear(docs)}


def recuperar_receta(state: SumillerState) -> dict:
    res = retrieval.buscar_recetas(state["consultas"], k=1)
    if not res:
        return {"contexto": ""}
    doc = res[0][0]
    return {"contexto": doc.page_content, "imagen": doc.metadata.get("image_url", "")}


def historial(state: SumillerState) -> list:
    return trim_messages(state["messages"], 
                         max_tokens=config.MAX_TOKENS_HISTORIAL,
                         token_counter="approximate", 
                         strategy="last", 
                         start_on="human",)


def generar(state: SumillerState) -> dict:
    categoria = state["categoria"]
    if not state.get("contexto"):
        if categoria == "MARIDAJE_DIRECTO":
            return {"respuesta": "Lo siento, actualmente no tengo información específica sobre "
            f"{state['entidad'] or 'ese plato'} ni sobre platos de su misma familia en mis, archivos."}
        return {"respuesta": SIN_DATOS}
    vino = VINOS.get(state["vinos"][0], "") if state.get("vinos") else ""
    plantilla = {
        "MARIDAJE_DIRECTO": prompts.SUMILLER,
        "MARIDAJE_INVERSO": prompts.BODEGA_INVERSO,
        "CONSULTA_TECNICA_ATOMICA": prompts.BODEGA_TECNICA,
        "RECETA": prompts.CHEF,}[categoria]
    sistema = plantilla.format(entidad=state["entidad"], vino=vino) + prompts.BLOQUE_DATOS.format(contexto=state["contexto"], ejemplos=state.get("ejemplos" or "(ninguno)"))
    r = llm_principal().invoke([SystemMessage(sistema), *historial(state)])
    return {"respuesta": r.content}


def otro(state: SumillerState) -> dict:
    r = llm_rapido().invoke([SystemMessage(prompts.OTRO), *historial(state)])
    return {"respuesta": r.content}


def _nodo_modelo(state: MessagesState) -> dict:
    return  {"messages": [llm_principal().bind_tools(HERRAMIENTAS).invoke(state["messages"])]}


@lru_cache
def agente_comparativas():
    g = StateGraph(MessagesState)
    g.add_node("modelo", _nodo_modelo)
    g.add_node("tools", ToolNode(HERRAMIENTAS))
    g.add_edge(START, "modelo")
    g.add_conditional_edges("modelo", tools_condition) # -> "tools" o END
    g.add_edge("tools", "modelo")
    return g.compile()


def comparativa(state: SumillerState) -> dict:
    vinos = ", ".join(VINOS[v] for v in state.get("vinos", [])) or "no especificados"
    entrada = {
        "messages": [SystemMessage(prompts.COMPARATIVA.format(vinos=vinos)), HumanMessage(state["pregunta"])],
    }
    try:
        res = agente_comparativas().invoke(entrada, config={"recursion_limit": 8})
    except GraphRecursionError:
        return {"respuesta": SIN_DATOS}
    return {"respuesta": res["messages"][-1].content or SIN_DATOS}


def ruta_idioma(state: SumillerState) -> Literal["traducir", "finalizar"]:
    return "finalizar" if state["idioma"] == "es" else "traducir"


def traducir(state: SumillerState) -> dict:
    idioma = prompts.IDIOMAS.get(state["idioma"], "English")
    r = llm_rapido().invoke(
        [SystemMessage(prompts.TRADUCTOR.format(idioma=idioma)), HumanMessage(content=f"<text>\n{state['respuesta']}\n</text>")]
    )
    return {"respuesta": r.content}


def finalizar(state: SumillerState) -> dict:
    texto = state["respuesta"]
    if state.get("imagen"):
        texto += f"\n\n![Foto del plato]({state['imagen']})"
    update: dict = {"respuesta": texto, "messages": [AIMessage(texto)]}
    if state["categoria"] in CATS_VINO and state.get("vinos"):
        update["ultimos_vinos"] = state["vinos"]
    elif state["categoria"] in CATS_COMIDA and state.get("entidad"):
        update["ultimo_plato"] = state["entidad"]
    return update
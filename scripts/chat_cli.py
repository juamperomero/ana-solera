import argparse
import uuid
from contextlib import nullcontext

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from sumiller import config  
from sumiller.graph import build_graph


def bucle(graph, checkpointer, thread_id: str) -> None:
    print(f"Sesión {thread_id}. Escribe 'salir' para terminar o '/nuevo' para reiniciar.")
    while True:
        texto = input("\nTú: ").strip()
        if texto.lower() in {"salir", "exit", "q"}:
            break
        if texto == "/nuevo":
            checkpointer.delete_thread(thread_id)
            print("Conversación borrada.")
            continue
        cfg = {"configurable": {"thread_id": thread_id}}
        out = graph.invoke({"messages": [HumanMessage(texto)], "pregunta": texto}, cfg)
        print(f"\nAna [{out['categoria']} | {out.get('entidad') or '-'}]: {out['respuesta']}")



def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--redis", action="store_true")
    p.add_argument("--sesion", default=str(uuid.uuid4()))
    args = p.parse_args()

    if args.redis:
        from langgraph.checkpoint.redis import RedisSaver

        ctx = RedisSaver.from_conn_string(config.REDIS_URL)

    else:
        ctx = nullcontext(InMemorySaver())

    with ctx as checkpointer:
        if args.redis:
            checkpointer.setup()  
        bucle(build_graph(checkpointer), checkpointer, args.sesion)


if __name__ == "__main__":
    main()

"""Módulo 2 - Calibración de umbrales. Imprime las puntuaciones reales de bge-m3.
python -m modulos.calibrar"""

from sumiller import config, retrieval

CASOS = {
    # consulta -> título que DEBERÍA salir primero (None = no debería haber nada útil)
    "jamon iberico": "Maridaje: Jamón ibérico y embutidos",
    "boquerones fritos": "Maridaje: Pescado frito, tempuras y frituras.",
    "sardinas": "Maridaje: Pescados azules, grasos o ahumados",
    "gambas al ajillo": "Maridaje: Gambas al ajillo",
    "sushi": "Maridaje: Pescados crudos.",
    "ruedas de coche": None,
    "pizza hawaiana": None,
}

for consulta, esperado in CASOS.items():
    res = retrieval.buscar(config.COL_MARIDAJES, [consulta], k=3, umbral=-1.0)
    print(f"\n{consulta!r}  (esperado: {esperado})")
    for doc, score in res:
        marca = "OK" if doc.metadata.get("title") == esperado else "  "
        print(f"  {marca} {score:.3f}  {doc.metadata.get('title')}")

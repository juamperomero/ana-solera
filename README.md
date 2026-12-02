# Ana Solera — Sumiller Virtual de Vinos de Jerez (RAG Híbrido + LangGraph)

Asistente conversacional especializado en los vinos de la **D.O. Jerez-Xérès-Sherry** y **Manzanilla-Sanlúcar de Barrameda** (maridajes, fichas técnicas, comparativas y recetario tradicional), desplegado íntegramente *on-premise* con Docker, FastAPI, LangGraph, Qdrant, Redis y Ollama.

---

## Arquitectura del Sistema

El proyecto combina un **pipeline RAG determinista** para consultas directas sobre una colección concreta con un **sub-agente con herramientas (*tool-calling*)** para comparativas multi-vino, además de memoria conversacional, aprendizaje por retroalimentación (`good_answers`) y soporte multilingüe.

```mermaid
flowchart TD
    __start__([__start__]) --> analizar[analizar<br/>Intención, entidades e idioma]
    analizar --> resolver[resolver<br/>Resolución de anáforas con historial]
    resolver --> ejemplos[ejemplos<br/>Few-shot desde good_answers]

    ejemplos -.->|MARIDAJE| recuperar_maridajes[recuperar_maridajes]
    ejemplos -.->|TÉCNICA| recuperar_ficha[recuperar_ficha]
    ejemplos -.->|RECETA| recuperar_receta[recuperar_receta]
    ejemplos -.->|COMPARATIVA| comparativa[comparativa<br/>Agente con herramientas]
    ejemplos -.->|OTRO| otro[otro]

    recuperar_maridajes --> generar[generar<br/>Redacción en español]
    recuperar_ficha --> generar
    recuperar_receta --> generar

    generar -.->|idioma != es| traducir[traducir<br/>Preservando léxico técnico]
    comparativa -.->|idioma != es| traducir
    otro -.->|idioma != es| traducir

    generar -.->|idioma == es| finalizar[finalizar]
    comparativa -.->|idioma == es| finalizar
    otro -.->|idioma == es| finalizar
    traducir --> finalizar

    finalizar --> __end__([__end__])
```

### Componentes principales

| Capa | Tecnología | Función |
| :--- | :--- | :--- |
| **Orquestación** | LangGraph + LangChain | Grafo híbrido de estados con enrutamiento condicional y agente comparativo. |
| **Inferencia y Embeddings** | Ollama (`llama3.2:3b` + `bge-m3`) | Ejecución local acelerada por GPU (NVIDIA) sin dependencias de APIs externas. |
| **Base Vectorial** | Qdrant | Colecciones independientes: `ficha_completa`, `maridajes`, `recetas` y `good_answers`. |
| **Memoria y Estado** | Redis 8 | Persistencia de historial por sesión y registro de valoraciones para retroalimentación. |
| **Backend API** | FastAPI (`asyncio.Lock`) | Endpoints públicos (`/chat`, `/recetas`, `/feedback`) y administración (`/admin/*`). |
| **Frontend** | HTML5 / CSS3 / JS Vanilla | Interfaz de chat multilingüe, catálogo dinámico de recetas y panel de gestión. |

---

## Estructura del Proyecto

```text
ana-solera/
├── docker-compose.yml       # Orquestación de API, Qdrant, Redis, Ollama y servidor web
├── Dockerfile               # Imagen de la API FastAPI
├── requirements.txt         # Dependencias de Python
├── .env.example             # Plantilla de variables de entorno
├── sumiller/                # Núcleo de la aplicación
│   ├── api.py               # Endpoints REST y autenticación de administración
│   ├── config.py            # Configuración centralizada
│   ├── graph.py             # Definición y compilación del grafo LangGraph
│   ├── nodes.py             # Nodos del grafo (analizar, resolver, recuperar, comparar, traducir...)
│   ├── normalizar.py        # Normalización de texto y detección rápida de idioma
│   ├── prompts.py           # Prompts de sistema, tareas y traducción controlada
│   ├── retrieval.py         # Consultas vectoriales, gestión de colecciones y borrado
│   └── tools.py             # Herramientas del sub-agente comparativo
├── scripts/
│   └── indexar.py           # Parseo estructurado de PDFs e indexación en Qdrant
├── corpus/                  # Carpeta para documentos fuente (.pdf) (excluida de Git)
└── frontend/                # Interfaz web estática
    ├── index.html           # Chat principal con bloqueo de envío y sistema de feedback
    ├── script.js            # Lógica del chat y gestión de sesiones
    ├── styles.css           # Estilos responsivos
    ├── recetario.html       # Vista del recetario
    ├── recetario.js         # Filtrado por tipo de vino y paginación dinámica
    ├── gestion.html         # Panel de administración (subida de PDFs/imágenes y borrado)
    └── img_recetas/         # Imágenes de platos (.jpg) (excluidas de Git)
```

---

## Puesta en Marcha

### 1. Requisitos previos
* **Docker** y **Docker Compose**.
* Drivers **NVIDIA** y `nvidia-container-toolkit` configurados si se ejecuta Ollama con aceleración por GPU.

### 2. Configuración del entorno
Clona el repositorio y crea tu archivo `.env` a partir de la plantilla:

```bash
git clone <URL_DE_TU_REPOSITORIO>
cd ana-solera
cp .env.example .env
```

Edita `.env` y define al menos tu clave de administración (`ADMIN_KEY`) para proteger el panel `/gestion.html`.

### 3. Levantar los servicios y descargar los modelos
```bash
docker compose up -d --build
```

Descarga los modelos necesarios en el contenedor de Ollama:
```bash
docker exec -it ollama ollama pull llama3.2:3b
docker exec -it ollama ollama pull bge-m3:latest
```

### 4. Indexar el corpus documental
Coloca los PDFs estructurados en la carpeta `corpus/` (o súbelos directamente desde el panel web en `http://localhost:3000/gestion.html`) y ejecuta el indexador:

```bash
docker compose exec api python scripts/indexar.py
```

### 5. Accesos disponibles
* **Chat principal:** `http://localhost:3000`
* **Catálogo de recetas:** `http://localhost:3000/recetario.html`
* **Panel de gestión:** `http://localhost:3000/gestion.html`
* **Documentación interactiva API (Swagger):** `http://localhost:8000/docs`

---

## Nota sobre los datos y propiedad intelectual

Este repositorio contiene únicamente el código fuente, la arquitectura agéntica y la interfaz web del proyecto. Por motivos de derechos de autor, los documentos oficiales, fichas técnicas, fotografías y material editorial perteneciente al **Consejo Regulador de las Denominaciones de Origen "Jerez-Xérès-Sherry", "Manzanilla-Sanlúcar de Barrameda" y "Vinagre de Jerez"** no se redistribuyen en este repositorio.

---

## Vista previa de la interfaz

<img width="422" height="826" alt="chat1" src="https://github.com/user-attachments/assets/3f29c01d-19eb-4cc3-aea5-33ac3dd3b740" />
<img width="424" height="826" alt="chat2" src="https://github.com/user-attachments/assets/9be1a564-9fac-4e9f-b0b7-cf4823ad2793" />
<img width="437" height="818" alt="anáforas" src="https://github.com/user-attachments/assets/40b5b8d7-159b-4d65-a236-d17cb27c5c9e" />


### Catálogo y Recetario Dinámico

<img width="430" height="827" alt="recetario" src="https://github.com/user-attachments/assets/109ab9a3-141a-41fc-86b3-38f054c5481d" />

### Asistente Sumiller Multilingüe

<img width="431" height="822" alt="idioma" src="https://github.com/user-attachments/assets/b500f54f-bf12-482d-940d-6e334191cd85" />
<img width="431" height="822" alt="frances" src="https://github.com/user-attachments/assets/24582a95-3597-48bf-99d3-45d62ecde0a4" />




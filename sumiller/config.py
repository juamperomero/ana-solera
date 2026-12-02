import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

MODELO_RAPIDO = os.getenv("MODELO_RAPIDO", "llama3.2:3b")      
MODELO_PRINCIPAL = os.getenv("MODELO_PRINCIPAL", "llama3.2:3b")  
MODELO_EMBEDDINGS = os.getenv("MODELO_EMBEDDINGS", "bge-m3:latest")
NUM_CTX = int(os.getenv("NUM_CTX", "8192"))


COL_MARIDAJES = "maridajes"
COL_FICHAS = "ficha_completa"
COL_RECETAS = "recetas"
COL_BUENAS = os.getenv("COL_BUENAS", "good_answers_v2")  

CONTENT_KEY = "pageContent"
METADATA_KEY = "metadata"


UMBRAL_MARIDAJE = float(os.getenv("UMBRAL_MARIDAJE", "0.40"))
UMBRAL_RECETA = float(os.getenv("UMBRAL_RECETA", "0.40"))
UMBRAL_EJEMPLOS = float(os.getenv("UMBRAL_EJEMPLOS", "0.50"))


MAX_TOKENS_HISTORIAL = int(os.getenv("MAX_TOKENS_HISTORIAL", "1500"))
# Expiración de checkpoints en Redis (en minutos; 10080 = 7 días)
TTL_CHECKPOINT_MIN = int(os.getenv("TTL_CHECKPOINT_MIN", "10080"))

ADMIN_KEY: str = os.getenv("ADMIN_KEY", "anasolera123")
FRONTEND_IMG_DIR: Path = Path(os.getenv("FRONTEND_IMG_DIR", "/app/frontend/img_recetas"))

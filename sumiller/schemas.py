from typing import Literal

from pydantic import BaseModel, Field


Categoria = Literal["MARIDAJE_DIRECTO",
                    "MARIDAJE_INVERSO",
                    "CONSULTA_TECNICA_ATOMICA", 
                    "CONSULTA_TECNICA_COMPARATIVA", 
                    "RECETA", 
                    "OTRO",]


Idioma = Literal["es", "en", "fr", "de", "it", "pt", "nl", "sv", "zh", "ja", "pl"]


class Analisis(BaseModel):
    """Intención y entidades de la consulta del usuario."""

    categoria: Categoria = Field(description="Intención principal del mensaje")
    idioma: Idioma = Field(description="Idioma de la estructura de la frase, no de los nombres propios")
    es_anaforica: bool = Field(description="True si el mensaje no nombra ningun vino, plato o alimento, y depende del contexto previo")
    entidad: str = Field(default="", description="Alimento, plato o vino(s) principal, traducido al español, minúsculas y sin tildes")
    consulta: str = Field(default="", description="Consulta compacta en español para búsqueda vectorial")
    consulta_alt: str = Field(default="", description="Consulta alternativa en español, o cadena vacía")
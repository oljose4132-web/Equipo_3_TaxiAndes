"""Lectura y chunking de la base de conocimiento y de las fichas de lugares.

No depende de ninguna API: se puede probar sin GOOGLE_API_KEY.

- Normativa: un chunk por sección numerada ("4. CARRERA MÍNIMA"), con el
  documento, el número y el título de la sección en la metadata para poder citarla.
- Lugares: un chunk por ficha. ID, LATITUD, LONGITUD y "Fuente coordenada" van a la
  metadata y NO al texto que se embebe (los embeddings no saben de distancias y los
  números solo meterían ruido en la similitud).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Normativa
# ---------------------------------------------------------------------------

_TITULO_SECCION = re.compile(r"^(\d+)\.\s+(.+?)\s*$")


@dataclass
class Seccion:
    archivo: str
    documento: str        # "Tarifario oficial de carreras"
    documento_corto: str  # "Tarifario" — así se cita
    numero: int
    titulo: str           # "CARRERA MÍNIMA"
    cuerpo: str

    @property
    def id(self) -> str:
        return f"{Path(self.archivo).stem}#sec{self.numero}"

    @property
    def cita(self) -> str:
        return f"{self.documento_corto}, sección {self.numero}"

    @property
    def texto(self) -> str:
        """Texto que se embebe: documento + sección + contenido."""
        return f"{self.documento} — Sección {self.numero}. {self.titulo}\n{self.cuerpo}"

    def metadata(self) -> dict:
        return {
            "archivo": self.archivo,
            "documento": self.documento,
            "documento_corto": self.documento_corto,
            "seccion": self.numero,
            "titulo": self.titulo,
            "cita": self.cita,
        }


def _es_titulo(linea: str) -> re.Match | None:
    m = _TITULO_SECCION.match(linea)
    # Los títulos de sección van en mayúsculas; así no se confunde con un
    # renglón del cuerpo que empiece con un número.
    if m and m.group(2) == m.group(2).upper():
        return m
    return None


def leer_normativa(directorio: Path) -> list[Seccion]:
    secciones: list[Seccion] = []
    for ruta in sorted(Path(directorio).glob("*.txt")):
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        # Línea 0: "TAXIANDES COOPERATIVA...", línea 1: nombre del documento.
        documento = lineas[1].strip().capitalize() if len(lineas) > 1 else ruta.stem
        documento_corto = documento.split()[0]
        actual: Seccion | None = None
        for linea in lineas:
            m = _es_titulo(linea)
            if m:
                if actual:
                    secciones.append(actual)
                actual = Seccion(ruta.name, documento, documento_corto,
                                 int(m.group(1)), m.group(2).strip(), "")
            elif actual is not None:
                actual.cuerpo += linea + "\n"
            # Las líneas antes de la sección 1 son la cabecera del documento.
        if actual:
            secciones.append(actual)
    for s in secciones:
        s.cuerpo = s.cuerpo.strip()
    return secciones


# ---------------------------------------------------------------------------
# Fichas de lugares
# ---------------------------------------------------------------------------

CAMPOS_SOLO_METADATA = {"ID", "LATITUD", "LONGITUD", "Fuente coordenada"}

# Prefijo del ID -> categoría. Para MER y FRE se refina con el campo Tipo.
_CATEGORIA_POR_PREFIJO = {
    "TAX": "parada_taxi",
    "MER": "mercado",
    "ATR": "atractivo",
    "PS": "parque",
    "FRE": "lugar_frecuente",
}

_ETIQUETA_CATEGORIA = {
    "parada_taxi": "Parada (estacionamiento autorizado) de taxis",
    "mercado": "Mercado o feria",
    "atractivo": "Atractivo turístico",
    "parque": "Parque o plaza (punto seguro de concentración)",
    "terminal": "Terminal de transporte",
    "aeropuerto": "Aeropuerto",
    "hospital": "Hospital o centro de salud",
    "centro_comercial": "Centro comercial",
    "zona": "Zona o barrio",
    "lugar_frecuente": "Lugar frecuente",
}


@dataclass
class Ficha:
    id: str
    nombre: str
    categoria: str
    lat: float
    lon: float
    archivo: str
    campos: dict[str, str] = field(default_factory=dict)

    @property
    def alias(self) -> list[str]:
        return [a.strip() for a in self.campos.get("Alias", "").split(";") if a.strip()]

    @property
    def texto(self) -> str:
        """Texto que se embebe: tipo de lugar + campos descriptivos, sin coordenadas."""
        lineas = [f"{_ETIQUETA_CATEGORIA[self.categoria]}: {self.nombre}"]
        for clave, valor in self.campos.items():
            if clave in CAMPOS_SOLO_METADATA or clave == "Nombre":
                continue
            lineas.append(f"{clave}: {valor}")
        return "\n".join(lineas)

    def metadata(self) -> dict:
        md = {
            "id": self.id,
            "nombre": self.nombre,
            "categoria": self.categoria,
            "lat": self.lat,
            "lon": self.lon,
            "archivo": self.archivo,
            "direccion": self.campos.get("Dirección")
            or " y ".join(v for v in (self.campos.get("Calle"), self.campos.get("Referencia")) if v),
            "parroquia": self.campos.get("Parroquia", ""),
            "alias": "; ".join(self.alias),
        }
        if "Fuente coordenada" in self.campos:
            md["fuente_coordenada"] = self.campos["Fuente coordenada"]
        return md


def _categoria(prefijo: str, campos: dict[str, str]) -> str:
    categoria = _CATEGORIA_POR_PREFIJO.get(prefijo, "lugar_frecuente")
    if categoria == "lugar_frecuente":
        tipo = campos.get("Tipo", "").lower()
        for clave, cat in (("aeropuerto", "aeropuerto"), ("terminal", "terminal"),
                           ("hospital", "hospital"), ("centro comercial", "centro_comercial"),
                           ("zona", "zona")):
            if clave in tipo:
                return cat
    return categoria


def _nombre(campos: dict[str, str]) -> str:
    if "Nombre" in campos:
        nombre = campos["Nombre"]
        # Los mercados vienen como "América", "Guamaní": se antepone el tipo para que
        # el nombre se entienda solo y coincida con "mercado América".
        if campos["ID"].startswith("MER-") and not re.search(r"mercado|feria", nombre, re.I):
            tipo = "Feria" if campos.get("Tipo", "").lower() == "feria" else "Mercado"
            nombre = f"{tipo} {nombre}"
        return nombre
    # Las paradas de taxi no tienen nombre: se arma con la calle y la referencia.
    calle = campos.get("Calle", "").strip()
    ref = campos.get("Referencia", "").strip()
    if ref.lower().startswith("nomenclatura"):
        ref = ""
    sector = campos.get("Sector", "").strip()
    nombre = f"Parada de taxis {calle}" + (f" y {ref}" if ref else "")
    return nombre + (f" ({sector})" if sector else "")


def leer_fichas(ruta: Path) -> list[Ficha]:
    texto = Path(ruta).read_text(encoding="utf-8")
    bloques = re.split(r"^---\s*$", texto, flags=re.MULTILINE)
    fichas: list[Ficha] = []
    for bloque in bloques[1:]:  # el primer bloque es la cabecera del archivo
        campos: dict[str, str] = {}
        for linea in bloque.strip().splitlines():
            if ": " in linea:
                clave, valor = linea.split(": ", 1)
                campos[clave.strip()] = valor.strip()
        if "LATITUD" not in campos or "LONGITUD" not in campos or "ID" not in campos:
            continue
        prefijo = campos["ID"].split("-")[0]
        fichas.append(Ficha(
            id=campos["ID"],
            nombre=_nombre(campos),
            categoria=_categoria(prefijo, campos),
            lat=float(campos["LATITUD"]),
            lon=float(campos["LONGITUD"]),
            archivo=Path(ruta).name,
            campos=campos,
        ))
    return fichas


def leer_todas_las_fichas(rutas: list[Path]) -> list[Ficha]:
    fichas: list[Ficha] = []
    for ruta in rutas:
        if Path(ruta).exists():
            fichas.extend(leer_fichas(ruta))
    return fichas

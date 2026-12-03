"""Extracción de datos del caso Komatsu (Avance 3).

Fuentes:
- Costeo de importaciones: API del costeo.
- Tipo de cambio diario: API del BCRP.

Todo lo que viene de una API se guarda como instantánea fechada en datos_api/ y se anota en fuentes.json.
La configuración se lee de config.json; la clave de la API del costeo, de una variable de entorno.

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

from datetime import date
from pathlib import Path
import json
import logging
import os
import time

import pandas as pd
import requests

log = logging.getLogger(__name__)

MESES = {"Ene": "01", "Feb": "02", "Mar": "03", "Abr": "04", "May": "05", "Jun": "06",
         "Jul": "07", "Ago": "08", "Set": "09", "Sep": "09", "Oct": "10", "Nov": "11", "Dic": "12"}


# --- Configuración y clave ---
def cargar_config(ruta="config.json"):
    """Lee config.json y convierte las carpetas en Path."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No se encuentra el archivo de configuración: {ruta.resolve()}")
    cfg = json.loads(ruta.read_text(encoding="utf-8"))
    for clave in cfg:
        if clave.startswith("carpeta_"):
            cfg[clave] = Path(cfg[clave])
    return cfg


def cargar_env(ruta=Path(__file__).resolve().parent / ".env"):
    """Lee un archivo .env (líneas NOMBRE=valor) y pasa sus valores al entorno.

    No pisa variables que ya estén definidas. El .env no se sube al repositorio (.gitignore).
    """
    ruta = Path(ruta)
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, valor = (parte.strip() for parte in linea.split("=", 1))
        if valor:
            os.environ.setdefault(nombre, valor.strip("\"'"))


def obtener_clave(nombre_variable):
    """Clave de la API desde el entorno (o el archivo .env) o, en Colab, desde los secretos del cuaderno.

    Si no está en ninguno, se lanza RuntimeError: el proceso lo trata como una API
    que no responde y sigue con la última instantánea.
    """
    cargar_env()
    clave = os.environ.get(nombre_variable)
    if not clave:
        try:
            from google.colab import userdata          # solo existe dentro de Colab
            clave = userdata.get(nombre_variable)
        except Exception:
            clave = None
    if not clave:
        raise RuntimeError(f"No se encontró la clave de la API en la variable de entorno {nombre_variable}")
    return clave


# --- Peticiones ---
def pedir_json(url, params=None, timeout=30, headers=None, intentos=3, pausa=4):
    """GET que devuelve el JSON de la respuesta o un error claro. Reintenta si la API falla.

    Algunas API contestan de vez en cuando con una página de verificación en lugar de datos
    (pasó con el BCRP): un segundo intento, unos segundos después, suele bastar.
    """
    for intento in range(1, intentos + 1):
        try:
            return _pedir_json_una_vez(url, params, timeout, headers)
        except RuntimeError as error:
            if intento == intentos:
                raise
            log.warning("Intento %d de %d sin éxito (%s...). Se reintenta en %d s.", intento, intentos, str(error)[:70], pausa)
            time.sleep(pausa)


def _pedir_json_una_vez(url, params, timeout, headers):
    """Una sola petición.

    El BCRP a veces agrega HTML después del JSON (avisos del servidor). Por eso, si la
    decodificación normal falla, se toma solo el primer objeto JSON del texto.
    """
    try:
        respuesta = requests.get(url, params=params, timeout=timeout, headers=headers)
        respuesta.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(f"La API no respondió en {timeout} s: {url}")
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(f"La API respondió con error {respuesta.status_code}: {url}") from error
    except requests.exceptions.RequestException as error:
        raise RuntimeError(f"No se pudo completar la petición ({type(error).__name__}): {url}") from error

    try:
        return respuesta.json()
    except requests.exceptions.JSONDecodeError:
        try:
            datos, _ = json.JSONDecoder().raw_decode(respuesta.text.lstrip("﻿ \r\n\t"))
            return datos
        except json.JSONDecodeError as error:
            raise RuntimeError(f"La API no devolvió JSON (código {respuesta.status_code}, "
                               f"{respuesta.headers.get('Content-Type')}): {respuesta.text[:200]!r}") from error


# --- Instantáneas ---
def registrar_fuente(carpeta, nombre, url, archivo, filas):
    """Anota en fuentes.json de dónde salió cada instantánea y cuándo se consultó."""
    registro = Path(carpeta) / "fuentes.json"
    fuentes = json.loads(registro.read_text(encoding="utf-8")) if registro.exists() else {}
    fuentes[nombre] = {"url": url, "fecha_consulta": date.today().isoformat(),
                       "archivo": Path(archivo).name, "filas": int(filas)}
    registro.write_text(json.dumps(fuentes, indent=2, ensure_ascii=False), encoding="utf-8")


def ultima_instantanea(carpeta, nombre):
    """Ruta de la instantánea más reciente (nombre_AAAA-MM-DD.csv) o None si no hay ninguna."""
    archivos = sorted(Path(carpeta).glob(f"{nombre}_*.csv"))
    return archivos[-1] if archivos else None


def guardar_instantanea(df, carpeta, nombre, url):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{nombre}_{date.today().isoformat()}.csv"
    df.to_csv(archivo, index=False)
    registrar_fuente(carpeta, nombre, url, archivo, len(df))
    return archivo


# --- Tipo de cambio (BCRP) ---
def obtener_serie_bcrp(url_base, codigo, inicio, fin):
    """Serie diaria del BCRP como DataFrame con columnas fecha y tc."""
    datos = pedir_json(f"{url_base}/{codigo}/json/{inicio}/{fin}")
    serie = pd.DataFrame([{"periodo": p["name"], "valor": p["values"][0]} for p in datos["periods"]])
    partes = serie["periodo"].str.split(".", expand=True)          # "25.Mar.25" -> día, mes, año
    return pd.DataFrame({
        "fecha": pd.to_datetime("20" + partes[2] + "-" + partes[1].map(MESES) + "-" + partes[0]),
        "tc": pd.to_numeric(serie["valor"], errors="coerce"),      # "n.d." -> NaN
    })


def extraer_tipo_cambio(cfg, actualizar=False):
    """Tipo de cambio desde la API del BCRP, con instantánea fechada en datos_api/.

    - Si ya hay instantánea y actualizar=False, se lee la instantánea (no hace falta conexión).
    - Si no, se consulta la API y se guarda la instantánea con la fecha de hoy.
    - Si la API no responde, se usa la última instantánea; si tampoco hay, el proceso se detiene con un error claro.
    """
    b = cfg["bcrp"]
    archivo = ultima_instantanea(cfg["carpeta_api"], "tipo_cambio")
    if actualizar or archivo is None:
        try:
            tc = obtener_serie_bcrp(b["url"], b["serie"], b["inicio"], b["fin"])
            archivo = guardar_instantanea(tc, cfg["carpeta_api"], "tipo_cambio",
                                          f"{b['url']}/{b['serie']}/json/{b['inicio']}/{b['fin']}")
            log.info("%s  consultado en la API del BCRP", archivo.name)
        except RuntimeError as error:
            if archivo is None:
                raise RuntimeError(f"La API del BCRP no respondió y no hay instantánea en {cfg['carpeta_api']}: {error}") from error
            log.warning("La API del BCRP no respondió (%s). Se usa la última instantánea: %s", error, archivo.name)
    else:
        log.info("%s  leído de la instantánea", archivo.name)
    return pd.read_csv(archivo, parse_dates=["fecha"])


# --- Costeo de importaciones ---
def validar_control(df, control, origen):
    """Compara filas y suma de EXW con el total de control; si no cuadran, detiene el proceso."""
    filas, suma = len(df), round(float(df["EXW"].sum()), 2)
    if filas != control["filas"]:
        raise ValueError(f"{origen}: {filas} filas, se esperaban {control['filas']}")
    if abs(suma - control["suma_exw"]) >= 0.01:
        raise ValueError(f"{origen}: Σ EXW {suma}, se esperaba {control['suma_exw']}")
    log.info("%s: %d filas y Σ EXW %.2f cuadran con el control", origen, filas, suma)


def obtener_costeo_api(url_base, clave, mapa_columnas, limite=500, pausa=0.5):
    """Descarga todas las páginas de GET {url_base}/costeo y devuelve las columnas con los nombres del caso."""
    filas, offset = [], 0
    while True:
        pagina = pedir_json(f"{url_base}/costeo", params={"limit": limite, "offset": offset},
                            headers={"X-API-Key": clave})
        filas.extend(pagina["data"])
        offset += limite
        if offset >= pagina["meta"]["total"] or not pagina["data"]:
            break
        time.sleep(pausa)                                  # pausa de cortesía entre páginas
    return pd.DataFrame(filas).rename(columns=mapa_columnas)


def extraer_costeo(cfg, actualizar=False):
    """Costeo crudo desde la API, con instantánea fechada en datos_api/.

    - Si ya hay instantánea y actualizar=False, se lee la instantánea (no hace falta conexión).
    - Si no, se consulta la API, se valida contra su ruta de control y se guarda la instantánea.
    - Si la API no responde, se usa la última instantánea; si tampoco hay, el proceso se detiene con un error claro.
    """
    api = cfg["api_costeo"]
    archivo = ultima_instantanea(cfg["carpeta_api"], "costeo")

    if actualizar or archivo is None:
        try:
            clave = obtener_clave(api["variable_clave"])
            df = obtener_costeo_api(api["url"], clave, api["mapa_columnas"], api["limite_pagina"], api["pausa_s"])
            control = pedir_json(f"{api['url']}/costeo/control", headers={"X-API-Key": clave})
            validar_control(df, control, "API frente a su control")
            archivo = guardar_instantanea(df, cfg["carpeta_api"], "costeo", f"{api['url']}/costeo")
            log.info("%s  consultado en la API del costeo", archivo.name)
        except RuntimeError as error:
            if archivo is None:
                raise RuntimeError(f"La API del costeo no respondió y no hay instantánea en {cfg['carpeta_api']}: {error}") from error
            log.warning("La API del costeo no respondió (%s). Se usa la última instantánea: %s", error, archivo.name)
    else:
        log.info("%s  leído de la instantánea", archivo.name)

    # float_precision="round_trip": lee cada número exactamente como se guardó
    df = pd.read_csv(archivo, parse_dates=["Fecha de Costeo"], float_precision="round_trip")
    validar_control(df, cfg["control_crudo"], "Costeo crudo")
    return df

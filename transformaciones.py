"""Limpieza e integración del caso Komatsu (Avance 3).

Cada función recibe y devuelve un DataFrame, así que todas entran en un Pipeline con FunctionTransformer.

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import logging

import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer

from extraccion import ultima_instantanea

log = logging.getLogger(__name__)

TEXTO = ["Nombre Proveedor", "País", "Vía"]
SOBRANTES = ["Moneda", "Sociedad", "Mes-Año", "Tipo de Carga", "Via_final"]


def limpiar(df, sociedad, tipo_carga, exw_minimo):
    """Limpieza del Avance 2: alcance, columnas sin información, duplicados, texto y tipos.

    Cambio frente al Avance 2: las líneas con gastos > EXW ya NO se excluyen. Esa regla usa los
    gastos, que son el objetivo del modelo; filtrar por ella sería elegir los casos mirando la respuesta.
    Solo se excluye EXW < exw_minimo, que se conoce antes de costear.
    """
    df = df[df["Sociedad"].str.strip().str.upper() == sociedad.upper()]
    df = df[df["Tipo de Carga"].str.strip().str.upper() == tipo_carga.upper()]
    df = df.drop(columns=SOBRANTES).drop_duplicates()
    df = df[df["EXW"] >= exw_minimo].reset_index(drop=True)
    for columna in TEXTO:
        df[columna] = df[columna].str.strip().str.upper()
    df["Familia"] = df["Familia"].astype(str)                      # es un código, no una cantidad
    df["Fecha de Costeo"] = pd.to_datetime(df["Fecha de Costeo"])
    return df


def unir_tipo_cambio(df, carpeta, dias_previos):
    """Agrega tc (del día de costeo) y tc_previo (de dias_previos días antes).

    El BCRP no publica fines de semana ni feriados: se arma un calendario diario y se
    arrastra la última cotización disponible (ffill), como hace el mercado.
    """
    tc = pd.read_csv(ultima_instantanea(carpeta, "tipo_cambio"), parse_dates=["fecha"])
    calendario = pd.date_range(tc["fecha"].min(), max(tc["fecha"].max(), df["Fecha de Costeo"].max()))
    diario = tc.set_index("fecha")["tc"].reindex(calendario).ffill().to_frame()
    diario["tc_previo"] = diario["tc"].shift(dias_previos)
    diario = diario.rename_axis("Fecha de Costeo").reset_index()
    return df.merge(diario, on="Fecha de Costeo", how="left", validate="many_to_one")


def definir_objetivo(df, columnas_gasto, umbral, objetivo="es_cara"):
    """Objetivo: 1 si los gastos de importación superan `umbral` del valor EXW de la línea."""
    df = df.copy()
    df["total_gastos"] = df[columnas_gasto].sum(axis=1)
    df["ratio_gastos"] = df["total_gastos"] / df["EXW"]
    df[objetivo] = (df["ratio_gastos"] > umbral).astype(int)
    return df


def verificar(df, filas, suma_exw, columnas_completas=()):
    """Detiene el proceso si la integración perdió o duplicó filas, o dejó faltantes."""
    if len(df) != filas:
        raise ValueError(f"Integración: se esperaban {filas} filas y hay {len(df)}")
    if abs(df["EXW"].sum() - suma_exw) >= 0.01:
        raise ValueError(f"Integración: Σ EXW {df['EXW'].sum():.2f} no cuadra con el control {suma_exw:.2f}")
    if df.duplicated().any():
        raise ValueError(f"Integración: hay {int(df.duplicated().sum())} filas duplicadas")
    for columna in columnas_completas:
        if df[columna].isna().any():
            raise ValueError(f"Integración: hay {int(df[columna].isna().sum())} faltantes en {columna}")
    log.info("Integración: %d filas y Σ EXW %.2f cuadran con el control; sin duplicados ni faltantes en %s",
             len(df), df["EXW"].sum(), list(columnas_completas))
    return df


def armar_integracion(cfg):
    """Pipeline de integración: del costeo crudo a la tabla lista para modelar."""
    return Pipeline([
        ("limpiar", FunctionTransformer(limpiar, kw_args={
            "sociedad": cfg["sociedad"], "tipo_carga": cfg["tipo_carga"], "exw_minimo": cfg["exw_minimo"]})),
        ("unir_tipo_cambio", FunctionTransformer(unir_tipo_cambio, kw_args={
            "carpeta": cfg["carpeta_api"], "dias_previos": cfg["bcrp"]["dias_previos"]})),
        ("definir_objetivo", FunctionTransformer(definir_objetivo, kw_args={
            "columnas_gasto": cfg["columnas_gasto"], "umbral": cfg["umbral_cara"], "objetivo": cfg["objetivo"]})),
        ("verificar", FunctionTransformer(verificar, kw_args={
            "filas": cfg["control_limpio"]["filas"], "suma_exw": cfg["control_limpio"]["suma_exw"],
            "columnas_completas": ["tc", "tc_previo"]})),
    ])

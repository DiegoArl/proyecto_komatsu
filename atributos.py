"""Atributos del caso Komatsu (Avance 3).

Ninguno usa los componentes de gasto: esos componen el objetivo y serían fuga.

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin


# --- Pasos que NO aprenden de los datos: bastan funciones (FunctionTransformer) ---
def atributos_linea(df):
    df = df.copy()
    df["log_exw"] = np.log1p(df["EXW"])
    return df


def atributos_operacion(df, grupo="Operación"):
    """Tamaño y composición del embarque al que pertenece la línea.

    Agrega dentro de la operación, no sobre toda la muestra: no aprende nada del entrenamiento.
    Condición de uso: la operación debe llegar completa (por eso se valida agrupando por operación).
    """
    df = df.copy()
    exw = df.groupby(grupo)["EXW"]
    total = exw.transform("sum")
    df["log_exw_operacion"] = np.log1p(total)
    df["log_lineas_operacion"] = np.log1p(exw.transform("size"))
    df["participacion_linea"] = df["EXW"] / total
    df["familias_operacion"] = df.groupby(grupo)["Familia"].transform("nunique")
    return df


def atributos_tiempo(df):
    df = df.copy()
    fecha = df["Fecha de Costeo"]
    df["dia_del_mes"] = fecha.dt.day
    df["es_cierre_de_mes"] = ((fecha.dt.days_in_month - fecha.dt.day) < 3).astype(int)   # últimos 3 días
    return df


def atributos_externos(df):
    df = df.copy()
    df["tc_var"] = df["tc"] / df["tc_previo"] - 1          # variación del tipo de cambio en la semana previa
    return df


# --- Pasos que SÍ aprenden de los datos: clases con fit y transform ---
class ExwRelativo(BaseEstimator, TransformerMixin):
    """EXW de la línea relativo a la mediana de su grupo (en logaritmo), aprendida solo con entrenamiento."""

    def __init__(self, grupo="Familia", columna="EXW"):
        self.grupo = grupo
        self.columna = columna

    def fit(self, X, y=None):
        self.medianas_ = X.groupby(self.grupo)[self.columna].median()
        self.global_ = X[self.columna].median()
        return self

    def transform(self, X):
        referencia = X[self.grupo].map(self.medianas_).fillna(self.global_)     # grupo nuevo -> mediana global
        # El nombre de la columna no depende del grupo: así GridSearchCV puede cambiar el grupo
        return X.assign(exw_rel=np.log(X[self.columna] / referencia))


class AgruparRaras(BaseEstimator, TransformerMixin):
    """Junta en una sola categoría los valores con pocos casos en entrenamiento."""

    def __init__(self, columna="País", salida="pais_agrupado", minimo=15, otros="OTROS"):
        self.columna = columna
        self.salida = salida
        self.minimo = minimo
        self.otros = otros

    def fit(self, X, y=None):
        conteo = X[self.columna].value_counts()
        self.frecuentes_ = sorted(conteo[conteo >= self.minimo].index)
        return self

    def transform(self, X):
        valores = X[self.columna]
        conocida = valores.isin(self.frecuentes_) | valores.isna()              # el faltante lo resuelve el imputador
        return X.assign(**{self.salida: valores.where(conocida, self.otros)})

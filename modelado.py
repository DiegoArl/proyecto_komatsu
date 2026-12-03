"""Armado del pipeline de preparación y del modelo del caso Komatsu (Avance 3).

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from atributos import (AgruparRaras, ExwRelativo, atributos_externos, atributos_linea,
                       atributos_operacion, atributos_tiempo)


def asignar_pliegues(y, grupos, pliegues, semilla):
    """Reparte las operaciones en pliegues: cada operación completa en uno solo y clases equilibradas.

    Devuelve un arreglo con el número de pliegue de cada línea. Las operaciones se recorren en
    orden aleatorio y cada una va al pliegue que deja más parejas las cantidades de líneas caras
    y no caras. El orden sale de numpy.random.RandomState, cuya secuencia es fija para una semilla,
    así que el reparto es el mismo en cualquier versión de scikit-learn (StratifiedGroupKFold no lo
    garantiza: su reparto cambió entre versiones).
    """
    lineas = pd.DataFrame({"grupo": np.asarray(grupos), "cara": np.asarray(y)})
    resumen = lineas.groupby("grupo")["cara"].agg(caras="sum", total="size").sort_index()
    resumen["no_caras"] = resumen["total"] - resumen["caras"]
    orden = np.random.RandomState(semilla).permutation(len(resumen))

    conteo = np.zeros((pliegues, 2))                       # por pliegue: [caras, no caras]
    totales = np.maximum(resumen[["caras", "no_caras"]].sum().to_numpy(), 1)
    destino = {}
    for grupo, fila in resumen.iloc[orden].iterrows():
        aporte = fila[["caras", "no_caras"]].to_numpy(dtype=float)
        desbalance = []
        for k in range(pliegues):
            prueba = conteo.copy()
            prueba[k] += aporte
            desbalance.append((prueba / totales).std(axis=0).sum())
        k = int(np.argmin(desbalance))
        conteo[k] += aporte
        destino[grupo] = k
    return lineas["grupo"].map(destino).to_numpy()


def partir_por_grupo(X, y, grupos, proporcion_prueba, semilla):
    """Partición entrenamiento / prueba que no separa las líneas de una misma operación.

    Reparte las operaciones en pliegues y toma como prueba el pliegue cuya proporción de la clase
    se parece más a la del total. La elección mira solo esa proporción, nunca el desempeño de un modelo.
    """
    pliegue = asignar_pliegues(y, grupos, round(1 / proporcion_prueba), semilla)
    y_arr = np.asarray(y)
    elegido = min(np.unique(pliegue), key=lambda k: abs(y_arr[pliegue == k].mean() - y_arr.mean()))
    prueba = pliegue == elegido
    return X[~prueba], X[prueba], y[~prueba], y[prueba], grupos[~prueba], grupos[prueba]


def pliegues_repetidos(y, grupos, pliegues=5, repeticiones=5, semilla=42):
    """Validación cruzada agrupada por operación y repetida con varias semillas.

    Devuelve una lista de (índices de entrenamiento, índices de validación) que se pasa como `cv`.
    Con pocas operaciones, una sola división en 5 partes depende demasiado de qué operación
    grande cae en qué parte; repetirla da un promedio más estable.
    """
    partes = []
    for r in range(repeticiones):
        pliegue = asignar_pliegues(y, grupos, pliegues, semilla + r)
        for k in range(pliegues):
            partes.append((np.flatnonzero(pliegue != k), np.flatnonzero(pliegue == k)))
    return partes


def armar_columnas(categoricas, numericas):
    """ColumnTransformer con un tratamiento por tipo de columna; el resto se descarta."""
    return ColumnTransformer([
        ("cat", Pipeline([
            ("imputar", SimpleImputer(strategy="most_frequent")),
            ("codificar", OneHotEncoder(handle_unknown="ignore", drop="if_binary", sparse_output=False)),
        ]), categoricas),
        ("num", Pipeline([
            ("imputar", SimpleImputer(strategy="median")),
            ("escalar", StandardScaler()),
        ]), numericas),
    ], remainder="drop")


def armar_preparacion(categoricas, numericas, grupo="Operación"):
    """Del DataFrame integrado a la matriz lista para el modelo."""
    return Pipeline([
        ("linea", FunctionTransformer(atributos_linea)),
        ("operacion", FunctionTransformer(atributos_operacion, kw_args={"grupo": grupo})),
        ("tiempo", FunctionTransformer(atributos_tiempo)),
        ("externos", FunctionTransformer(atributos_externos)),
        ("exw_rel", ExwRelativo(grupo="Familia", columna="EXW")),
        ("pais", AgruparRaras(columna="País", salida="pais_agrupado", minimo=15)),
        ("columnas", armar_columnas(categoricas, numericas)),
    ])


def armar_modelo(categoricas, numericas, grupo="Operación", modelo=None):
    """Pipeline completo: preparación + modelo (regresión logística si no se indica otro)."""
    return Pipeline([
        ("preparacion", armar_preparacion(categoricas, numericas, grupo)),
        ("modelo", modelo if modelo is not None else LogisticRegression(max_iter=1000)),
    ])


def guardar_pipeline(pipeline, carpeta, archivo):
    """Guarda el pipeline con joblib y, a su lado, las versiones con que se entrenó."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / archivo
    joblib.dump(pipeline, ruta)
    versiones = {"scikit-learn": sklearn.__version__, "pandas": pd.__version__, "joblib": joblib.__version__}
    (carpeta / "versiones.json").write_text(json.dumps(versiones, indent=2), encoding="utf-8")
    return ruta


def numericas_elegidas(cfg):
    """Lista de atributos numéricos de la variante elegida (sección "modelo" de config.json)."""
    return [columna for grupo in cfg["modelo"]["numericas"] for columna in cfg[grupo]]


def entrenar_final(cfg, X_train, y_train, g_train):
    """Valida la variante elegida contra la línea base y la ajusta con todo el entrenamiento.

    Usa los mismos pliegues agrupados y repetidos para el modelo y para la línea base
    (clase más frecuente, con la misma preparación). Devuelve el pipeline ajustado y un
    diccionario con los puntajes de la validación cruzada.
    """
    categoricas, numericas = cfg["categoricas"], numericas_elegidas(cfg)
    modelo = armar_modelo(categoricas, numericas, cfg["grupo"]).set_params(**cfg["modelo"]["parametros"])
    base = armar_modelo(categoricas, numericas, cfg["grupo"], modelo=DummyClassifier(strategy="most_frequent"))

    cv = pliegues_repetidos(y_train, g_train, cfg["pliegues"], cfg["repeticiones"], cfg["semilla"])
    puntajes = cross_val_score(modelo, X_train, y_train, cv=cv, scoring="accuracy")
    puntajes_base = cross_val_score(base, X_train, y_train, cv=cv, scoring="accuracy")

    modelo.fit(X_train, y_train)
    validacion = {
        "pliegues": len(cv),
        "cv_modelo_media": float(puntajes.mean()), "cv_modelo_desv": float(puntajes.std()),
        "cv_base_media": float(puntajes_base.mean()), "cv_base_desv": float(puntajes_base.std()),
        "pliegues_ganados": int((puntajes > puntajes_base).sum()),
    }
    return modelo, validacion

"""Datos sintéticos compartidos por las pruebas. No usan internet ni las instantáneas de datos_api/."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

GASTOS = ["Flete Internacional (IFRE)", "Almacenamiento (ZALM)"]


def hacer_integrada(operaciones=16, semilla=0):
    """Tabla con la forma del dataset integrado: varias líneas por operación y gastos prorrateados."""
    rng = np.random.default_rng(semilla)
    filas = []
    for i in range(operaciones):
        lineas = int(rng.integers(3, 9))
        factor = 0.03 if i % 2 else 0.18                   # mitad de operaciones baratas, mitad caras
        fecha = pd.Timestamp("2025-04-01") + pd.Timedelta(days=int(rng.integers(0, 29)))
        via = "NA-NORMAL AÉREO" if i % 3 else "NM-NORMAL MARÍTIMO"
        for _ in range(lineas):
            exw = float(rng.uniform(50, 20000))
            filas.append({
                "Operación": f"OP{i:03d}", "Familia": str(rng.choice(["35", "62", "63"])),
                "Nombre Proveedor": "PROVEEDOR", "País": str(rng.choice(["ALEMANIA", "JAPÓN", "CHILE"])),
                "Vía": via, "Fecha de Costeo": fecha, "EXW": exw,
                "tc": 3.70, "tc_previo": 3.68,
                GASTOS[0]: exw * factor, GASTOS[1]: 5.0,
            })
    df = pd.DataFrame(filas)
    df["total_gastos"] = df[GASTOS].sum(axis=1)
    df["ratio_gastos"] = df["total_gastos"] / df["EXW"]
    df["es_cara"] = (df["ratio_gastos"] > 0.10).astype(int)
    return df


@pytest.fixture
def integrada():
    return hacer_integrada()


@pytest.fixture
def cfg_modelo():
    """Lo mínimo de config.json que necesitan las funciones de modelado e insights."""
    return {
        "categoricas": ["Vía", "Familia", "pais_agrupado"],
        "numericas_linea": ["log_exw", "exw_rel"],
        "numericas_operacion": ["log_exw_operacion", "log_lineas_operacion", "participacion_linea",
                                "familias_operacion"],
        "grupo": "Operación", "objetivo": "es_cara", "umbral_cara": 0.10,
        "semilla": 42, "pliegues": 3, "repeticiones": 2,
        "modelo": {"variante": "con_operacion", "numericas": ["numericas_linea", "numericas_operacion"],
                   "parametros": {"preparacion__exw_rel__grupo": "Familia", "preparacion__pais__minimo": 5}},
    }

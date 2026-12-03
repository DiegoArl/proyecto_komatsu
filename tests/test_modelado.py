import warnings

import numpy as np

from conftest import GASTOS
from modelado import asignar_pliegues, entrenar_final, guardar_pipeline, partir_por_grupo

warnings.filterwarnings("ignore", message="Found unknown categories")


def test_asignar_pliegues_no_parte_operaciones_y_es_determinista(integrada):
    y, grupos = integrada["es_cara"], integrada["Operación"]
    pliegues = asignar_pliegues(y, grupos, 4, semilla=7)
    assert (integrada.assign(p=pliegues).groupby("Operación")["p"].nunique() == 1).all()
    assert np.array_equal(pliegues, asignar_pliegues(y, grupos, 4, semilla=7))


def test_partir_por_grupo_separa_operaciones(integrada):
    X, y, g = integrada.drop(columns="es_cara"), integrada["es_cara"], integrada["Operación"]
    _, _, _, _, g_train, g_test = partir_por_grupo(X, y, g, 0.25, semilla=42)
    assert not set(g_train) & set(g_test)
    assert len(g_test) > 0


def test_entrenar_final_valida_contra_la_base_y_no_usa_gastos(integrada, cfg_modelo):
    X, y, g = integrada.drop(columns="es_cara"), integrada["es_cara"], integrada["Operación"]
    modelo, validacion = entrenar_final(cfg_modelo, X, y, g)
    assert validacion["pliegues"] == cfg_modelo["pliegues"] * cfg_modelo["repeticiones"]
    assert 0 <= validacion["cv_base_media"] <= 1

    # Con o sin columnas de gasto, la predicción es la misma: no llegan al modelo
    sin_gastos = X.drop(columns=GASTOS + ["total_gastos", "ratio_gastos"])
    assert np.allclose(modelo.predict_proba(X), modelo.predict_proba(sin_gastos))


def test_guardar_pipeline_deja_versiones(tmp_path, integrada, cfg_modelo):
    X, y, g = integrada.drop(columns="es_cara"), integrada["es_cara"], integrada["Operación"]
    modelo, _ = entrenar_final(cfg_modelo, X, y, g)
    ruta = guardar_pipeline(modelo, tmp_path, "modelo.joblib")
    assert ruta.exists() and (tmp_path / "versiones.json").exists()

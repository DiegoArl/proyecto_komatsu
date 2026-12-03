import numpy as np
import pandas as pd
import pytest

from atributos import AgruparRaras, ExwRelativo, atributos_operacion


def test_exw_relativo_aprende_solo_con_lo_que_recibe_en_fit():
    entrenamiento = pd.DataFrame({"Familia": ["35", "35", "62"], "EXW": [100.0, 300.0, 50.0]})
    nuevas = pd.DataFrame({"Familia": ["35", "99"], "EXW": [200.0, 100.0]})
    paso = ExwRelativo().fit(entrenamiento)
    assert paso.medianas_["35"] == 200.0
    salida = paso.transform(nuevas)
    assert salida["exw_rel"].iloc[0] == pytest.approx(0.0)                       # igual a su mediana
    assert salida["exw_rel"].iloc[1] == pytest.approx(np.log(100.0 / 100.0))     # familia nueva -> mediana global


def test_agrupar_raras_junta_lo_poco_frecuente_y_respeta_faltantes():
    entrenamiento = pd.DataFrame({"País": ["A"] * 5 + ["B"] * 2})
    paso = AgruparRaras(minimo=3).fit(entrenamiento)
    salida = paso.transform(pd.DataFrame({"País": ["A", "B", "C", None]}))
    assert salida["pais_agrupado"].tolist()[:3] == ["A", "OTROS", "OTROS"]
    assert pd.isna(salida["pais_agrupado"].iloc[3])                              # lo resuelve el imputador


def test_atributos_operacion_no_mezcla_operaciones(integrada):
    salida = atributos_operacion(integrada)
    assert salida.groupby("Operación")["participacion_linea"].sum().to_numpy() == pytest.approx(1.0)
    lineas = integrada.groupby("Operación")["EXW"].transform("size")
    assert np.allclose(np.expm1(salida["log_lineas_operacion"]), lineas)


def test_ningun_atributo_usa_los_gastos(integrada):
    """Si los gastos cambian, los atributos de operación no deben cambiar."""
    otra = integrada.assign(total_gastos=0.0, ratio_gastos=0.0)
    columnas = ["log_exw_operacion", "log_lineas_operacion", "participacion_linea", "familias_operacion"]
    pd.testing.assert_frame_equal(atributos_operacion(integrada)[columnas], atributos_operacion(otra)[columnas])

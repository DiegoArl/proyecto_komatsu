import pandas as pd
import pytest

from conftest import GASTOS
from transformaciones import definir_objetivo, limpiar, verificar


def crudo_minimo():
    return pd.DataFrame({
        "Sociedad": ["Komatsu", "Komatsu", "Otra", "Komatsu", "Komatsu"],
        "Tipo de Carga": ["RE-Repuestos", "RE-Repuestos", "RE-Repuestos", "PR-Proyectos", "RE-Repuestos"],
        "Moneda": None, "Mes-Año": "Abr-25", "Via_final": "x",
        "Operación": ["A", "A", "B", "C", "D"], "Familia": [35, 35, 62, 63, 62],
        "Nombre Proveedor": [" prov ", "prov", "prov", "prov", "prov"],
        "País": ["chile ", "chile", "chile", "chile", "chile"], "Vía": ["T", "T", "T", "T", "T"],
        "Fecha de Costeo": ["2025-04-01"] * 5,
        "EXW": [100.0, 0.5, 100.0, 100.0, 10.0],
        GASTOS[0]: [5.0, 1.0, 5.0, 5.0, 50.0],               # la línea D tiene gastos > EXW
    })


def test_limpiar_aplica_alcance_y_minimo_exw():
    df = limpiar(crudo_minimo(), "Komatsu", "RE-Repuestos", exw_minimo=1.0)
    assert list(df["Operación"]) == ["A", "D"]             # fuera: otra sociedad, proyectos, EXW < 1
    assert df["Familia"].dtype == object                    # Familia es un código
    assert df["País"].iloc[0] == "CHILE"                    # texto normalizado


def test_limpiar_conserva_lineas_con_gastos_mayores_al_exw():
    """Decisión del Avance 3: filtrar por gastos sería elegir los casos mirando el objetivo."""
    df = limpiar(crudo_minimo(), "Komatsu", "RE-Repuestos", exw_minimo=1.0)
    assert "D" in set(df["Operación"])


def test_definir_objetivo_usa_umbral_estricto():
    df = pd.DataFrame({"EXW": [100.0, 100.0, 100.0], GASTOS[0]: [5.0, 10.0, 15.0], GASTOS[1]: [0.0, 0.0, 0.0]})
    resultado = definir_objetivo(df, GASTOS, umbral=0.10)
    assert list(resultado["es_cara"]) == [0, 0, 1]          # 10 % exacto no es cara
    assert resultado["ratio_gastos"].tolist() == pytest.approx([0.05, 0.10, 0.15])


def test_verificar_pasa_con_los_controles_correctos(integrada):
    verificar(integrada, len(integrada), integrada["EXW"].sum(), ["tc"])


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda df: df.iloc[1:], "filas"),
    (lambda df: pd.concat([df, df.iloc[[0]]]), "filas"),
])
def test_verificar_detecta_filas_perdidas_o_duplicadas(integrada, cambio, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        verificar(cambio(integrada), len(integrada), integrada["EXW"].sum())


def test_verificar_detecta_faltantes(integrada):
    integrada.loc[0, "tc"] = None
    with pytest.raises(ValueError, match="faltantes en tc"):
        verificar(integrada, len(integrada), integrada["EXW"].sum(), ["tc"])

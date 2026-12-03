import json

import numpy as np
import pandas as pd
import pytest

import extraccion
from conftest import RAIZ


def test_config_del_proyecto_no_tiene_claves():
    cfg = extraccion.cargar_config(RAIZ / "config.json")
    assert "clave" not in cfg["api_costeo"]
    assert cfg["api_costeo"]["variable_clave"] == "KOMATSU_API_KEY"
    assert cfg["carpeta_api"].name == "datos_api"          # las carpetas llegan como Path


def test_cargar_config_inexistente_da_error_claro(tmp_path):
    with pytest.raises(FileNotFoundError, match="configuración"):
        extraccion.cargar_config(tmp_path / "no_existe.json")


def test_obtener_clave_sin_variable(monkeypatch):
    monkeypatch.delenv("CLAVE_DE_PRUEBA", raising=False)
    with pytest.raises(RuntimeError, match="CLAVE_DE_PRUEBA"):
        extraccion.obtener_clave("CLAVE_DE_PRUEBA")


def test_obtener_clave_desde_entorno(monkeypatch):
    monkeypatch.setenv("CLAVE_DE_PRUEBA", "abc")
    assert extraccion.obtener_clave("CLAVE_DE_PRUEBA") == "abc"


def test_serie_bcrp_convierte_fechas_y_nd(monkeypatch):
    respuesta = {"periods": [{"name": "31.Mar.25", "values": ["3.676"]},
                             {"name": "01.Abr.25", "values": ["n.d."]},
                             {"name": "15.Set.25", "values": ["3.550"]}]}
    monkeypatch.setattr(extraccion, "pedir_json", lambda url: respuesta)
    serie = extraccion.obtener_serie_bcrp("https://api", "PD04640PD", "2025-03-31", "2025-09-15")
    assert list(serie["fecha"]) == list(pd.to_datetime(["2025-03-31", "2025-04-01", "2025-09-15"]))
    assert serie["tc"].iloc[0] == pytest.approx(3.676)
    assert np.isnan(serie["tc"].iloc[1])


def test_validar_control_detecta_diferencias():
    df = pd.DataFrame({"EXW": [10.0, 20.0]})
    extraccion.validar_control(df, {"filas": 2, "suma_exw": 30.0}, "prueba")
    with pytest.raises(ValueError, match="filas"):
        extraccion.validar_control(df, {"filas": 3, "suma_exw": 30.0}, "prueba")
    with pytest.raises(ValueError, match="EXW"):
        extraccion.validar_control(df, {"filas": 2, "suma_exw": 31.0}, "prueba")


def test_sin_clave_se_usa_la_ultima_instantanea(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAVE_DE_PRUEBA", raising=False)
    pd.DataFrame({"Fecha de Costeo": ["2025-04-01", "2025-04-02"], "EXW": [1.5, 2.5]}).to_csv(
        tmp_path / "costeo_2026-01-01.csv", index=False)
    cfg = {"carpeta_api": tmp_path, "control_crudo": {"filas": 2, "suma_exw": 4.0},
           "api_costeo": {"url": "https://no.se.usa", "variable_clave": "CLAVE_DE_PRUEBA",
                          "mapa_columnas": {}, "limite_pagina": 500, "pausa_s": 0}}
    df = extraccion.extraer_costeo(cfg, actualizar=True)
    assert len(df) == 2


def test_registrar_fuente_anota_fecha_y_filas(tmp_path):
    extraccion.registrar_fuente(tmp_path, "costeo", "https://x", tmp_path / "costeo_2026-01-01.csv", 7)
    fuentes = json.loads((tmp_path / "fuentes.json").read_text(encoding="utf-8"))
    assert fuentes["costeo"]["filas"] == 7
    assert fuentes["costeo"]["archivo"] == "costeo_2026-01-01.csv"


def test_cargar_env_lee_el_archivo_sin_pisar_el_entorno(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("# comentario\nVAR_A=uno\nVAR_B=\nVAR_C=tres\n", encoding="utf-8")
    monkeypatch.delenv("VAR_A", raising=False)
    monkeypatch.delenv("VAR_B", raising=False)
    monkeypatch.setenv("VAR_C", "ya_estaba")
    extraccion.cargar_env(tmp_path / ".env")
    assert extraccion.os.environ["VAR_A"] == "uno"
    assert "VAR_B" not in extraccion.os.environ          # vacía: no se define
    assert extraccion.os.environ["VAR_C"] == "ya_estaba"
    monkeypatch.delenv("VAR_A")

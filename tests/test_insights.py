import pandas as pd
import pytest

from insights import calcular_hallazgos, exceso_sobre_meta, filtrar_mes, redactar_informe, resumen_mes

METRICAS = {
    "generado": "2026-01-01T00:00:00",
    "validacion": {"pliegues": 25, "cv_modelo_media": 0.7, "cv_modelo_desv": 0.1,
                   "cv_base_media": 0.55, "cv_base_desv": 0.03, "pliegues_ganados": 20},
    "prueba": {"exactitud": 0.72, "auc": 0.85, "base": 0.56, "lineas": 100, "operaciones": 10},
    "fuentes": {"costeo": {"url": "https://x", "fecha_consulta": "2026-01-01", "archivo": "c.csv", "filas": 10}},
}


def tipo_cambio():
    fechas = pd.date_range("2025-03-17", "2025-04-30", freq="D")
    return pd.DataFrame({"fecha": fechas, "tc": [3.65 if f.month == 3 else 3.70 for f in fechas]})


def test_filtrar_mes_da_error_claro():
    df = pd.DataFrame({"Fecha de Costeo": pd.to_datetime(["2025-04-02", "2025-04-20"])})
    assert len(filtrar_mes(df, "2025-04")) == 2
    with pytest.raises(ValueError, match="Meses disponibles: 2025-04"):
        filtrar_mes(df, "2025-05")
    with pytest.raises(ValueError, match="AAAA-MM"):
        filtrar_mes(df, "abril")


def test_exceso_sobre_meta_suma_solo_lo_que_pasa_el_umbral():
    df = pd.DataFrame({"EXW": [100.0, 100.0], "total_gastos": [5.0, 25.0]})
    assert exceso_sobre_meta(df, 0.10) == pytest.approx(15.0)


def test_hallazgos_priorizados_con_cifra_y_comparacion(integrada, cfg_modelo):
    hallazgos = calcular_hallazgos(integrada, tipo_cambio(), METRICAS, cfg_modelo, "2025-04")
    assert [h["prioridad"] for h in hallazgos] == list(range(1, len(hallazgos) + 1))
    assert hallazgos[-1]["id"] == "modelo"
    montos = [h["monto_usd"] for h in hallazgos[:-1]]
    assert montos == sorted(montos, reverse=True)
    for h in hallazgos:
        assert h["cifra"] is not None and h["comparacion"] is not None


def test_hallazgo_tipo_cambio_compara_con_el_mes_anterior(integrada, cfg_modelo):
    hallazgos = {h["id"]: h for h in calcular_hallazgos(integrada, tipo_cambio(), METRICAS, cfg_modelo, "2025-04")}
    assert hallazgos["tipo_cambio"]["cifra"] == pytest.approx(3.70)
    assert hallazgos["tipo_cambio"]["comparacion"] == pytest.approx(3.65)


def test_el_informe_contiene_las_cifras_calculadas(integrada, cfg_modelo):
    hallazgos = calcular_hallazgos(integrada, tipo_cambio(), METRICAS, cfg_modelo, "2025-04")
    resumen = resumen_mes(integrada, "2025-04", cfg_modelo)
    texto = redactar_informe(hallazgos, resumen, METRICAS, cfg_modelo, "2025-04")
    assert f"{resumen['lineas']:,}" in texto
    assert all(h["titulo"] in texto for h in hallazgos)


# --- Resumen redactado por IA: la verificación, con respuestas simuladas (sin conexión) ---
import json

from insights import cifras_disponibles, numeros_en_texto, redactar_resumen, verificar_redaccion

CFG_IA = {"modelo": "modelo-de-prueba", "variable_clave": "CLAVE_IA_INEXISTENTE", "temperatura": 0,
          "tolerancia_cita": 0.01, "max_palabras": 170}


def preparar_caso(integrada, cfg_modelo):
    cfg = {**cfg_modelo, "ia": CFG_IA}
    hallazgos = calcular_hallazgos(integrada, tipo_cambio(), METRICAS, cfg, "2025-04")
    resumen = resumen_mes(integrada, "2025-04", cfg)
    return cfg, hallazgos, resumen, cifras_disponibles(hallazgos, resumen, cfg)


def respuesta(cifras, texto, citas):
    return json.dumps({"resumen": texto, "recomendacion": "Consolidar los pedidos chicos antes de embarcarlos.",
                       "cifras_citadas": [{"hallazgo": h, "campo": c, "valor": cifras[(h, c)]} for h, c in citas]})


def test_numeros_en_texto_lee_miles_decimales_y_porcentajes():
    assert numeros_en_texto("Son 1,248 líneas, 49 % caras, tc 3.704 en 2025-04") == [
        (1248.0, 0, False), (49.0, 0, True), (3.704, 3, False)]


def test_redaccion_correcta_se_acepta(integrada, cfg_modelo):
    cfg, hallazgos, resumen, cifras = preparar_caso(integrada, cfg_modelo)
    texto = f"Se costearon {resumen['lineas']:,} líneas y el {resumen['tasa_caras']:.0%} salió cara."
    texto = texto.replace("%", " %")
    crudo = respuesta(cifras, texto, [("mes", "lineas"), ("mes", "tasa_caras")])
    traza = redactar_resumen(hallazgos, resumen, cfg, generar=lambda prompt: crudo)
    assert traza["usado_ia"] and traza["cifras_verificadas"] == 2
    assert traza["resumen"] == texto


def test_cifra_inventada_se_rechaza_y_se_usa_la_plantilla(integrada, cfg_modelo):
    cfg, hallazgos, resumen, cifras = preparar_caso(integrada, cfg_modelo)
    texto = f"Se costearon {resumen['lineas'] + 7:,} líneas."                 # número que no sale del cálculo
    crudo = respuesta(cifras, texto, [("mes", "lineas")])
    traza = redactar_resumen(hallazgos, resumen, cfg, generar=lambda prompt: crudo)
    assert not traza["usado_ia"]
    assert any("no corresponde" in p for p in traza["problemas"])
    assert "salió cara" in traza["resumen"]                                   # texto de la plantilla


def test_cifra_atribuida_al_hallazgo_equivocado_se_rechaza(integrada, cfg_modelo):
    cfg, hallazgos, resumen, cifras = preparar_caso(integrada, cfg_modelo)
    salida = {"resumen": "x", "recomendacion": "y",
              "cifras_citadas": [{"hallazgo": "via", "campo": "cifra", "valor": cifras[("tamano_embarque", "cifra")]}]}
    problemas = verificar_redaccion(salida, cifras)
    assert problemas and "via.cifra" in problemas[0]


def test_respuesta_que_no_es_json_se_rechaza(integrada, cfg_modelo):
    cfg, hallazgos, resumen, _ = preparar_caso(integrada, cfg_modelo)
    traza = redactar_resumen(hallazgos, resumen, cfg, generar=lambda prompt: "Aquí tiene su resumen: ...")
    assert not traza["usado_ia"] and "JSON" in traza["motivo"]


def test_sin_clave_se_usa_la_plantilla(integrada, cfg_modelo, monkeypatch):
    monkeypatch.delenv("CLAVE_IA_INEXISTENTE", raising=False)
    cfg, hallazgos, resumen, _ = preparar_caso(integrada, cfg_modelo)
    traza = redactar_resumen(hallazgos, resumen, cfg)
    assert not traza["usado_ia"] and "CLAVE_IA_INEXISTENTE" in traza["motivo"]

"""Proceso completo del caso Komatsu: extracción -> integración -> preparación -> modelo guardado.

Uso:
    python preparar.py --config config.json
    python preparar.py --config config.json --sin-actualizar   # usa las instantáneas, sin consultar las API

Salidas:
    datos_api/        instantáneas fechadas de las dos API y fuentes.json
    salida/           dataset_integrado.csv, metricas.json y preparar.log
    modelos/          pipeline_komatsu.joblib, versiones.json y operaciones_prueba.json

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import argparse
import json
import logging
import sys
import warnings
from datetime import datetime
from pathlib import Path

from sklearn.metrics import roc_auc_score

from extraccion import cargar_config, extraer_costeo, extraer_tipo_cambio
from modelado import entrenar_final, guardar_pipeline, partir_por_grupo
from transformaciones import armar_integracion

log = logging.getLogger("preparar")

# Aviso esperado: una familia o país con muy pocos casos puede faltar en un pliegue (se codifica en ceros)
warnings.filterwarnings("ignore", message="Found unknown categories")


def configurar_log(carpeta, archivo):
    """Log en consola y en archivo (se reescribe en cada ejecución)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s  %(levelname)-7s  %(name)s  %(message)s", "%Y-%m-%d %H:%M:%S")
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.handlers.clear()
    for manejador in (logging.StreamHandler(sys.stdout), logging.FileHandler(carpeta / archivo, mode="w", encoding="utf-8")):
        manejador.setFormatter(formato)
        raiz.addHandler(manejador)


def preparar(cfg, actualizar=True):
    """Ejecuta el proceso de principio a fin y devuelve las métricas guardadas en salida/metricas.json."""
    # 1. Extracción
    log.info("1. Extracción (actualizar=%s)", actualizar)
    crudo = extraer_costeo(cfg, actualizar=actualizar)
    tc = extraer_tipo_cambio(cfg, actualizar=actualizar)
    log.info("Costeo crudo: %d filas, %d operaciones · tipo de cambio: %d días (%d sin cotización)",
             len(crudo), crudo["Operación"].nunique(), len(tc), int(tc["tc"].isna().sum()))

    # 2. Integración (limpieza, unión validada con el tipo de cambio, objetivo, verificación)
    log.info("2. Integración")
    integrada = armar_integracion(cfg).fit_transform(crudo)
    ruta_dataset = cfg["carpeta_salida"] / "dataset_integrado.csv"
    integrada.to_csv(ruta_dataset, index=False)
    log.info("Dataset integrado: %d filas, %d operaciones, %.1f %% de líneas caras -> %s",
             len(integrada), integrada["Operación"].nunique(), 100 * integrada[cfg["objetivo"]].mean(), ruta_dataset)

    # 3. Partición por operación
    log.info("3. Partición entrenamiento / prueba por operación")
    y = integrada[cfg["objetivo"]]
    X = integrada.drop(columns=cfg["objetivo"])
    grupos = integrada[cfg["grupo"]]
    X_train, X_test, y_train, y_test, g_train, g_test = partir_por_grupo(
        X, y, grupos, cfg["proporcion_prueba"], cfg["semilla"])
    if set(g_train) & set(g_test):
        raise ValueError("Hay operaciones repartidas entre entrenamiento y prueba")
    log.info("Entrenamiento: %d líneas en %d operaciones · prueba: %d líneas en %d operaciones",
             len(X_train), g_train.nunique(), len(X_test), g_test.nunique())

    # 4. Validación cruzada contra la línea base y ajuste final
    log.info("4. Validación cruzada agrupada (variante %s)", cfg["modelo"]["variante"])
    final, validacion = entrenar_final(cfg, X_train, y_train, g_train)
    log.info("Modelo: %.3f ± %.3f · línea base: %.3f ± %.3f · gana en %d de %d pliegues",
             validacion["cv_modelo_media"], validacion["cv_modelo_desv"], validacion["cv_base_media"],
             validacion["cv_base_desv"], validacion["pliegues_ganados"], validacion["pliegues"])

    # 5. Prueba: se usa una sola vez
    prueba = {
        "exactitud": float(final.score(X_test, y_test)),
        "auc": float(roc_auc_score(y_test, final.predict_proba(X_test)[:, 1])),
        "base": float((y_test == y_train.mode()[0]).mean()),
        "lineas": int(len(X_test)), "operaciones": int(g_test.nunique()),
    }
    log.info("5. Prueba: exactitud %.3f · línea base %.3f · AUC %.3f", prueba["exactitud"], prueba["base"], prueba["auc"])

    # 6. Guardado
    ruta_modelo = guardar_pipeline(final, cfg["carpeta_modelos"], cfg["archivo_modelo"])
    (cfg["carpeta_modelos"] / "operaciones_prueba.json").write_text(
        json.dumps(sorted(g_test.unique()), indent=2), encoding="utf-8")
    log.info("6. Pipeline guardado en %s", ruta_modelo)

    metricas = {
        "generado": datetime.now().isoformat(timespec="seconds"),
        "variante": cfg["modelo"]["variante"],
        "validacion": validacion,
        "prueba": prueba,
        "fuentes": json.loads((cfg["carpeta_api"] / "fuentes.json").read_text(encoding="utf-8")),
    }
    ruta_metricas = cfg["carpeta_salida"] / "metricas.json"
    ruta_metricas.write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Métricas guardadas en %s", ruta_metricas)
    return metricas


def main(argv=None):
    parser = argparse.ArgumentParser(description="Extracción, integración y preparación del caso Komatsu.")
    parser.add_argument("--config", default="config.json", help="ruta del archivo de configuración (por defecto config.json)")
    parser.add_argument("--sin-actualizar", action="store_true",
                        help="no consulta las API: usa las últimas instantáneas de datos_api/")
    args = parser.parse_args(argv)

    try:
        cfg = cargar_config(args.config)
        configurar_log(cfg["carpeta_salida"], "preparar.log")
        log.info("Configuración: %s", Path(args.config).resolve())
        preparar(cfg, actualizar=not args.sin_actualizar)
    except (FileNotFoundError, ValueError, RuntimeError, KeyError) as error:
        log.error("El proceso se detuvo: %s: %s", type(error).__name__, error)
        print(f"\nERROR: {error}", file=sys.stderr)
        return 1
    log.info("Proceso terminado sin errores")
    return 0


if __name__ == "__main__":
    sys.exit(main())

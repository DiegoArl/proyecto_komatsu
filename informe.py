"""Informe automático del caso Komatsu: hallazgos comparados y priorizados de un mes.

Uso (después de preparar.py):
    python informe.py --mes 2025-04
    python informe.py --mes 2025-04 --sin-ia      # resumen con plantilla, sin llamar a la IA

El resumen para gerencia lo redacta Gemini si encuentra la clave GEMINI_API_KEY; el código verifica
cada cifra antes de aceptarlo. Sin clave, sin conexión o si la verificación falla, usa una plantilla.

Salidas en salida/: informe_AAAA-MM.md, hallazgos_AAAA-MM.csv, ia_AAAA-MM.json (prompt, respuesta y
verificación de la IA) e informe.log

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import argparse
import json
import logging
import sys

import pandas as pd

from extraccion import cargar_config, ultima_instantanea
from insights import calcular_hallazgos, redactar_informe, redactar_resumen, resumen_mes, tabla_hallazgos
from preparar import configurar_log

log = logging.getLogger("informe")


def leer_entradas(cfg):
    """Dataset integrado, métricas del modelo e instantánea del tipo de cambio que dejó preparar.py."""
    ruta_dataset = cfg["carpeta_salida"] / "dataset_integrado.csv"
    ruta_metricas = cfg["carpeta_salida"] / "metricas.json"
    for ruta in (ruta_dataset, ruta_metricas):
        if not ruta.exists():
            raise FileNotFoundError(f"No existe {ruta}. Ejecute primero: python preparar.py --config config.json")
    archivo_tc = ultima_instantanea(cfg["carpeta_api"], "tipo_cambio")
    if archivo_tc is None:
        raise FileNotFoundError(f"No hay instantánea del tipo de cambio en {cfg['carpeta_api']}")

    integrada = pd.read_csv(ruta_dataset, parse_dates=["Fecha de Costeo"], dtype={"Familia": str})
    metricas = json.loads(ruta_metricas.read_text(encoding="utf-8"))
    tc = pd.read_csv(archivo_tc, parse_dates=["fecha"])
    log.info("Entradas: %s (%d filas), %s, %s", ruta_dataset, len(integrada), ruta_metricas, archivo_tc)
    return integrada, metricas, tc


def generar_informe(cfg, mes, usar_ia=True):
    integrada, metricas, tc = leer_entradas(cfg)
    hallazgos = calcular_hallazgos(integrada, tc, metricas, cfg, mes)
    resumen = resumen_mes(integrada, mes, cfg)
    log.info("Mes %s: %d líneas, %d operaciones, %.1f %% caras",
             mes, resumen["lineas"], resumen["operaciones"], 100 * resumen["tasa_caras"])
    for h in hallazgos:
        monto = f"{h['monto_usd']:,.0f} USD" if h["monto_usd"] is not None else "—"
        log.info("Hallazgo %d (%s): cifra %.3f frente a %.3f · en juego %s",
                 h["prioridad"], h["id"], h["cifra"], h["comparacion"], monto)

    redaccion = redactar_resumen(hallazgos, resumen, cfg, usar_ia=usar_ia)
    ruta_ia = cfg["carpeta_salida"] / f"ia_{mes}.json"
    ruta_ia.write_text(json.dumps(redaccion, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Traza de la IA: %s", ruta_ia)

    ruta_md = cfg["carpeta_salida"] / f"informe_{mes}.md"
    ruta_md.write_text(redactar_informe(hallazgos, resumen, metricas, cfg, mes, redaccion), encoding="utf-8")
    ruta_csv = cfg["carpeta_salida"] / f"hallazgos_{mes}.csv"
    tabla_hallazgos(hallazgos).to_csv(ruta_csv)
    log.info("Informe: %s · tabla de hallazgos: %s", ruta_md, ruta_csv)
    return ruta_md


def main(argv=None):
    parser = argparse.ArgumentParser(description="Informe automático de hallazgos del caso Komatsu.")
    parser.add_argument("--mes", required=True, help="periodo a informar, en formato AAAA-MM (los datos son de 2025-04)")
    parser.add_argument("--config", default="config.json", help="ruta del archivo de configuración (por defecto config.json)")
    parser.add_argument("--sin-ia", action="store_true", help="redacta el resumen con la plantilla, sin llamar a la IA")
    args = parser.parse_args(argv)

    try:
        cfg = cargar_config(args.config)
        configurar_log(cfg["carpeta_salida"], "informe.log")
        generar_informe(cfg, args.mes, usar_ia=not args.sin_ia)
    except (FileNotFoundError, ValueError, KeyError) as error:
        log.error("El informe se detuvo: %s: %s", type(error).__name__, error)
        print(f"\nERROR: {error}", file=sys.stderr)
        return 1
    log.info("Informe terminado sin errores")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Hallazgos del caso Komatsu para el informe automático.

Cada hallazgo es un diccionario con su cifra, la cifra con que se compara y el monto en juego (USD):
en los segmentos, los gastos que superan la meta del 10 % del EXW; en el tipo de cambio, el efecto de
su variación sobre los gastos. Los hallazgos se ordenan por ese monto; el del modelo va al final
porque es una herramienta, no un monto.

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import pandas as pd


# --- Utilidades ---
def filtrar_mes(df, mes, columna="Fecha de Costeo"):
    """Líneas costeadas en el mes indicado ("AAAA-MM"). Error claro si el mes no está en los datos."""
    try:
        periodo = pd.Period(mes, freq="M")
    except ValueError as error:
        raise ValueError(f"Mes no válido: {mes!r}. Use el formato AAAA-MM, por ejemplo 2025-04") from error
    meses = pd.to_datetime(df[columna]).dt.to_period("M")
    if not (meses == periodo).any():
        disponibles = ", ".join(str(m) for m in sorted(meses.unique()))
        raise ValueError(f"No hay líneas costeadas en {mes}. Meses disponibles: {disponibles}")
    return df[meses == periodo].copy()


def exceso_sobre_meta(df, umbral):
    """Gastos por encima de umbral × EXW, sumados línea por línea (USD)."""
    return float((df["total_gastos"] - umbral * df["EXW"]).clip(lower=0).sum())


def tasa_caras(df, objetivo="es_cara"):
    return float(df[objetivo].mean())


# --- Hallazgos ---
def hallazgo_tamano_embarque(df, umbral, objetivo="es_cara"):
    """Líneas de los embarques más chicos frente a las de los más grandes (cuartiles de EXW por operación)."""
    exw_operacion = df.groupby("Operación")["EXW"].transform("sum")
    cuartil = pd.qcut(exw_operacion.rank(method="dense"), 4, labels=False)
    chicos, grandes = df[cuartil == 0], df[cuartil == 3]
    limite = exw_operacion[cuartil == 0].max()
    return {
        "id": "tamano_embarque",
        "titulo": "Los embarques chicos concentran las líneas caras",
        "cifra": tasa_caras(chicos, objetivo),
        "comparacion": tasa_caras(grandes, objetivo),
        "promedio": tasa_caras(df, objetivo),
        "monto_usd": exceso_sobre_meta(chicos, umbral),
        "texto": (f"En las operaciones del cuartil más chico (EXW total hasta {limite:,.0f} USD) "
                  f"sale cara el {tasa_caras(chicos, objetivo):.0%} de las líneas, frente al "
                  f"{tasa_caras(grandes, objetivo):.0%} en el cuartil más grande y al "
                  f"{tasa_caras(df, objetivo):.0%} del total."),
    }


def hallazgo_via(df, umbral, objetivo="es_cara"):
    """Vía aérea normal frente a marítima normal."""
    aereo = df[df["Vía"].str.contains("NORMAL AÉREO")]
    maritimo = df[df["Vía"].str.contains("MARÍTIMO")]
    factor = lambda d: float(d["total_gastos"].sum() / d["EXW"].sum())
    return {
        "id": "via",
        "titulo": "El aéreo normal es la vía con más líneas caras",
        "cifra": tasa_caras(aereo, objetivo),
        "comparacion": tasa_caras(maritimo, objetivo),
        "promedio": tasa_caras(df, objetivo),
        "monto_usd": exceso_sobre_meta(aereo, umbral),
        "texto": (f"Por aéreo normal viajan {len(aereo):,} de {len(df):,} líneas y sale cara el "
                  f"{tasa_caras(aereo, objetivo):.0%}, frente al {tasa_caras(maritimo, objetivo):.0%} por marítimo. "
                  f"En conjunto, el aéreo normal gasta {factor(aereo):.1%} del EXW y el marítimo "
                  f"{factor(maritimo):.1%}, contra una meta de {umbral:.0%}."),
    }


def hallazgo_lineas_bajo_valor(df, umbral, objetivo="es_cara"):
    """Líneas de poco valor (cuartil inferior de EXW) frente a las de más valor: el peso de los cargos fijos."""
    q1, q3 = df["EXW"].quantile([0.25, 0.75])
    bajas, altas = df[df["EXW"] <= q1], df[df["EXW"] >= q3]
    return {
        "id": "lineas_bajo_valor",
        "titulo": "Los cargos fijos castigan a las líneas de poco valor",
        "cifra": tasa_caras(bajas, objetivo),
        "comparacion": tasa_caras(altas, objetivo),
        "promedio": tasa_caras(df, objetivo),
        "monto_usd": exceso_sobre_meta(bajas, umbral),
        "texto": (f"Las líneas con EXW de hasta {q1:,.0f} USD (el cuarto de menor valor) salen caras en un "
                  f"{tasa_caras(bajas, objetivo):.0%}, frente al {tasa_caras(altas, objetivo):.0%} de las de "
                  f"{q3:,.0f} USD o más. Flete interno de origen y almacenamiento son montos por línea."),
    }


def hallazgo_tipo_cambio(df, tc, mes):
    """Gastos del mes en soles con el tipo de cambio del mes frente al del mes anterior (BCRP)."""
    periodo = pd.Period(mes, freq="M")
    meses_tc = tc["fecha"].dt.to_period("M")
    tc_mes = float(tc.loc[meses_tc == periodo, "tc"].mean())
    tc_anterior = float(tc.loc[meses_tc == periodo - 1, "tc"].mean())
    gastos_usd = float(df["total_gastos"].sum())
    diferencia_pen = gastos_usd * (tc_mes - tc_anterior)
    return {
        "id": "tipo_cambio",
        "titulo": "El sol más débil encareció el gasto en soles",
        "cifra": tc_mes,
        "comparacion": tc_anterior,
        "promedio": None,
        "monto_usd": abs(diferencia_pen) / tc_mes,
        "texto": (f"El tipo de cambio venta promedió S/ {tc_mes:.3f} por dólar en {periodo}, frente a "
                  f"S/ {tc_anterior:.3f} en {periodo - 1} (BCRP). Sobre {gastos_usd:,.0f} USD de gastos de "
                  f"importación, la diferencia equivale a S/ {diferencia_pen:+,.0f} "
                  f"({tc_mes / tc_anterior - 1:+.1%}), sin que cambie un solo dólar de gasto."),
    }


def hallazgo_modelo(metricas):
    """Desempeño del pipeline frente a la línea base (validación cruzada y prueba)."""
    v, p = metricas["validacion"], metricas["prueba"]
    return {
        "id": "modelo",
        "titulo": "El modelo anticipa mejor que decir siempre «no es cara», con incertidumbre",
        "cifra": p["exactitud"],
        "comparacion": p["base"],
        "promedio": None,
        "monto_usd": None,
        "texto": (f"En validación cruzada agrupada por operación acierta {v['cv_modelo_media']:.0%} "
                  f"± {v['cv_modelo_desv']:.0%}, frente a {v['cv_base_media']:.0%} de la línea base, y gana en "
                  f"{v['pliegues_ganados']} de {v['pliegues']} pliegues. En {p['operaciones']} operaciones que "
                  f"no vio acierta {p['exactitud']:.0%} frente a {p['base']:.0%} (AUC {p['auc']:.2f})."),
    }


def calcular_hallazgos(integrada, tc, metricas, cfg, mes):
    """Todos los hallazgos del mes, priorizados por monto en juego (el del modelo, al final)."""
    df = filtrar_mes(integrada, mes)
    umbral, objetivo = cfg["umbral_cara"], cfg["objetivo"]
    hallazgos = [
        hallazgo_tamano_embarque(df, umbral, objetivo),
        hallazgo_via(df, umbral, objetivo),
        hallazgo_lineas_bajo_valor(df, umbral, objetivo),
        hallazgo_tipo_cambio(df, tc, mes),
    ]
    hallazgos.sort(key=lambda h: h["monto_usd"], reverse=True)
    hallazgos.append(hallazgo_modelo(metricas))
    for prioridad, h in enumerate(hallazgos, start=1):
        h["prioridad"] = prioridad
    return hallazgos


# --- Informe ---
def resumen_mes(integrada, mes, cfg):
    df = filtrar_mes(integrada, mes)
    return {
        "lineas": len(df), "operaciones": int(df["Operación"].nunique()),
        "exw_usd": float(df["EXW"].sum()), "gastos_usd": float(df["total_gastos"].sum()),
        "tasa_caras": tasa_caras(df, cfg["objetivo"]),
        "exceso_usd": exceso_sobre_meta(df, cfg["umbral_cara"]),
    }


def redactar_informe(hallazgos, resumen, metricas, cfg, mes):
    """Informe en Markdown, con las cifras tal como las calculan las funciones de este módulo."""
    fuentes = metricas["fuentes"]
    lineas = [
        f"# Informe automático · Costo de importación de repuestos · {mes}",
        "",
        f"*Generado por informe.py a partir de `salida/dataset_integrado.csv` y `salida/metricas.json` "
        f"({metricas['generado']}).*",
        "",
        "## Pregunta",
        "",
        f"¿Se puede anticipar, antes de costear, si una línea de repuestos tendrá gastos de importación "
        f"mayores al {cfg['umbral_cara']:.0%} de su valor EXW?",
        "",
        "## El mes en cifras",
        "",
        "| Indicador | Valor |",
        "|---|---|",
        f"| Líneas costeadas | {resumen['lineas']:,} |",
        f"| Operaciones (embarques) | {resumen['operaciones']:,} |",
        f"| EXW total | {resumen['exw_usd']:,.0f} USD |",
        f"| Gastos de importación | {resumen['gastos_usd']:,.0f} USD ({resumen['gastos_usd'] / resumen['exw_usd']:.1%} del EXW) |",
        f"| Líneas caras (gastos > {cfg['umbral_cara']:.0%} del EXW) | {resumen['tasa_caras']:.1%} |",
        f"| Gastos por encima de la meta, línea por línea | {resumen['exceso_usd']:,.0f} USD |",
        "",
        "## Hallazgos, por prioridad",
        "",
        "La prioridad la da el monto en juego, en USD: en los segmentos, los gastos que superan la meta del "
        "10 % del EXW; en el tipo de cambio, el efecto de su variación. El modelo va al final: es una herramienta.",
        "",
    ]
    for h in hallazgos:
        monto = f" · **En juego:** {h['monto_usd']:,.0f} USD" if h["monto_usd"] is not None else ""
        lineas += [f"### {h['prioridad']}. {h['titulo']}", "", h["texto"] + monto, ""]
    lineas += [
        "## Limitaciones",
        "",
        "- Un solo mes de costeo (80 operaciones): no hay estacionalidad ni variación real del tipo de cambio.",
        "- Los gastos se prorratean por operación: cuando el modelo se equivoca con un embarque, falla en casi todas sus líneas.",
        "- Faltan peso, volumen e incoterm, los determinantes directos del flete.",
        "",
        "## Fuentes",
        "",
    ]
    for nombre, f in fuentes.items():
        lineas.append(f"- **{nombre}**: {f['url']} · consultada el {f['fecha_consulta']} · {f['filas']:,} filas ({f['archivo']})")
    return "\n".join(lineas) + "\n"


def tabla_hallazgos(hallazgos):
    """Los hallazgos como DataFrame, para guardarlos en CSV o mostrarlos en el notebook."""
    columnas = ["prioridad", "id", "titulo", "cifra", "comparacion", "promedio", "monto_usd"]
    return pd.DataFrame(hallazgos)[columnas].set_index("prioridad")

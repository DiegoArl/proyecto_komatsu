"""Hallazgos del caso Komatsu para el informe automático.

Cada hallazgo es un diccionario con su cifra, la cifra con que se compara y el monto en juego (USD):
en los segmentos, los gastos que superan la meta del 10 % del EXW; en el tipo de cambio, el efecto de
su variación sobre los gastos. Los hallazgos se ordenan por ese monto; el del modelo va al final
porque es una herramienta, no un monto.

El resumen para gerencia lo puede redactar un modelo de IA (Gemini). La IA recibe solo las cifras ya
calculadas y debe devolver, junto al texto, la lista de cifras que usó y de qué hallazgo sale cada una.
El código comprueba que cada cifra citada coincida con la calculada y que cada número del texto esté
citado. Si algo no cuadra, o no hay clave o conexión, el resumen sale de una plantilla.

Fundamentos de Programación (662701) · Universidad de Lima, Escuela de Posgrado
"""

import json
import logging
import re

import pandas as pd

log = logging.getLogger(__name__)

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


# --- Resumen redactado por IA, con verificación de cifras ---
DESCRIPCION_CAMPOS = {
    "tamano_embarque": {"cifra": "proporción de líneas caras en los embarques del cuartil más chico (0 a 1)",
                        "comparacion": "proporción de líneas caras en los embarques del cuartil más grande (0 a 1)",
                        "promedio": "proporción de líneas caras en todo el mes (0 a 1)",
                        "monto_usd": "gastos por encima de la meta en los embarques chicos (USD)"},
    "via": {"cifra": "proporción de líneas caras por aéreo normal (0 a 1)",
            "comparacion": "proporción de líneas caras por marítimo (0 a 1)",
            "promedio": "proporción de líneas caras en todo el mes (0 a 1)",
            "monto_usd": "gastos por encima de la meta en las líneas por aéreo normal (USD)"},
    "lineas_bajo_valor": {"cifra": "proporción de líneas caras entre las de menor valor EXW (0 a 1)",
                          "comparacion": "proporción de líneas caras entre las de mayor valor EXW (0 a 1)",
                          "promedio": "proporción de líneas caras en todo el mes (0 a 1)",
                          "monto_usd": "gastos por encima de la meta en las líneas de menor valor (USD)"},
    "tipo_cambio": {"cifra": "tipo de cambio venta promedio del mes (soles por dólar)",
                    "comparacion": "tipo de cambio venta promedio del mes anterior (soles por dólar)",
                    "monto_usd": "efecto de la variación del tipo de cambio sobre los gastos, expresado en USD"},
    "modelo": {"cifra": "exactitud del modelo en operaciones que no vio (0 a 1)",
               "comparacion": "exactitud de la línea base, que dice siempre «no es cara» (0 a 1)"},
    "mes": {"lineas": "líneas costeadas en el mes", "operaciones": "operaciones (embarques) del mes",
            "exw_usd": "valor EXW total del mes (USD)", "gastos_usd": "gastos de importación del mes (USD)",
            "tasa_caras": "proporción de líneas caras del mes (0 a 1)",
            "exceso_usd": "gastos por encima de la meta en todo el mes (USD)",
            "umbral": "meta: gastos de hasta esta proporción del EXW (0 a 1)"},
}


def cifras_disponibles(hallazgos, resumen, cfg):
    """Todas las cifras que la IA puede usar, como {(hallazgo, campo): valor}."""
    cifras = {("mes", campo): float(resumen[campo])
              for campo in ("lineas", "operaciones", "exw_usd", "gastos_usd", "tasa_caras", "exceso_usd")}
    cifras[("mes", "umbral")] = float(cfg["umbral_cara"])
    for h in hallazgos:
        for campo in DESCRIPCION_CAMPOS[h["id"]]:
            if h.get(campo) is not None:
                cifras[(h["id"], campo)] = float(h[campo])
    return cifras


def armar_prompt(hallazgos, cifras, cfg):
    """Instrucciones y datos para la IA. Solo viajan cifras agregadas, ninguna línea del costeo."""
    datos = [{"hallazgo": h, "campo": c, "valor": round(v, 4), "descripcion": DESCRIPCION_CAMPOS[h][c]}
             for (h, c), v in cifras.items()]
    titulos = [{"prioridad": h["prioridad"], "hallazgo": h["id"], "titulo": h["titulo"]} for h in hallazgos]
    return f"""Eres analista de comercio exterior de Komatsu Perú. Redacta para la gerencia el resumen del
informe mensual sobre el costo de importación de repuestos. Una línea es "cara" si sus gastos de
importación superan el {cfg['umbral_cara']:.0%} de su valor EXW.

Hallazgos, en orden de prioridad:
{json.dumps(titulos, ensure_ascii=False, indent=1)}

Cifras calculadas (las únicas que puedes usar):
{json.dumps(datos, ensure_ascii=False, indent=1)}

Reglas:
- Usa solo cifras de la lista. No calcules cifras nuevas (ni diferencias, ni sumas, ni cocientes).
- Las proporciones van de 0 a 1: escríbelas como porcentaje entero seguido de " %" (0.487 -> "49 %").
- Montos en USD sin decimales y con coma de miles (93337.46 -> "93,337 USD"). Tipo de cambio con tres decimales.
- No escribas ningún otro número: ni fechas, ni años, ni conteos de hallazgos, ni números ordinales.
- "resumen": un párrafo de 70 a 110 palabras, en español, sin saludo. Cuenta qué pasó y por qué importa:
  céntrate en los dos o tres hallazgos de mayor prioridad y usa como máximo ocho cifras. No enumeres todas.
- "recomendacion": una acción concreta para la gerencia, de 20 a 40 palabras.
- "cifras_citadas": cada cifra que aparece en tus dos textos, con su hallazgo, su campo y su valor tal como está en la lista.

Responde solo con un objeto JSON: {{"resumen": "...", "recomendacion": "...", "cifras_citadas": [{{"hallazgo": "...", "campo": "...", "valor": 0.0}}]}}"""


PATRON_NUMERO = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(\s?%)?")
PATRON_FECHA = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")


def numeros_en_texto(texto):
    """Números escritos en el texto: (valor, decimales, es_porcentaje). Las fechas AAAA-MM no cuentan."""
    texto = PATRON_FECHA.sub(" ", texto)
    numeros = []
    for entero, decimales, porcentaje in PATRON_NUMERO.findall(texto):
        valor = float(entero.replace(",", "") + (f".{decimales}" if decimales else ""))
        numeros.append((valor, len(decimales), bool(porcentaje)))
    return numeros


def coincide(numero, valor):
    """¿El número escrito es la cifra redondeada? Los porcentajes se comparan con valor × 100."""
    escrito, decimales, es_porcentaje = numero
    referencia = valor * 100 if es_porcentaje else valor
    return abs(escrito - referencia) <= 0.5 * 10 ** -decimales + 1e-9


def interpretar_respuesta(crudo):
    """El JSON de la IA, con sus tres campos. ValueError si no tiene la forma pedida."""
    texto = crudo.strip()
    if texto.startswith("```"):                                  # algunos modelos envuelven el JSON en ```json
        texto = texto.strip("`").removeprefix("json").strip()
    try:
        salida = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"La IA no devolvió JSON válido: {crudo[:120]!r}") from error
    for campo, tipo in (("resumen", str), ("recomendacion", str), ("cifras_citadas", list)):
        if not isinstance(salida.get(campo), tipo) or not salida[campo]:
            raise ValueError(f"La respuesta de la IA no trae el campo {campo!r}")
    return salida


def verificar_redaccion(salida, cifras, tolerancia=0.01, max_palabras=170):
    """Lista de problemas de la redacción de la IA; vacía si todas las cifras cuadran.

    1. Cada cifra citada existe en ese hallazgo y su valor coincide con el calculado.
    2. Cada número escrito en los textos corresponde a una cifra citada (redondeo incluido).
    3. Los textos no exceden el largo pedido.
    """
    problemas, citadas = [], []
    for cita in salida["cifras_citadas"]:
        clave = (cita.get("hallazgo"), cita.get("campo"))
        try:
            valor_citado = float(cita.get("valor"))
        except (TypeError, ValueError):
            problemas.append(f"Cita sin valor numérico: {cita}")
            continue
        if clave not in cifras:
            problemas.append(f"Cita una cifra que no existe: {clave[0]}.{clave[1]}")
        elif abs(valor_citado - cifras[clave]) > tolerancia * max(abs(cifras[clave]), 1e-9):
            problemas.append(f"{clave[0]}.{clave[1]}: cita {valor_citado}, el cálculo da {cifras[clave]:.4f}")
        else:
            citadas.append(cifras[clave])

    texto = salida["resumen"] + " " + salida["recomendacion"]
    for numero in numeros_en_texto(texto):
        if not any(coincide(numero, valor) for valor in citadas):
            problemas.append(f"El número {numero[0]:g}{' %' if numero[2] else ''} del texto no corresponde a ninguna cifra citada")

    palabras = len(texto.split())
    if palabras > max_palabras:
        problemas.append(f"El texto tiene {palabras} palabras (máximo {max_palabras})")
    return problemas


def generador_gemini(cfg_ia):
    """Función prompt -> texto que llama a Gemini. RuntimeError si no hay clave."""
    from extraccion import obtener_clave
    clave = obtener_clave(cfg_ia["variable_clave"])
    from google import genai
    from google.genai import types

    cliente = genai.Client(api_key=clave)
    configuracion = types.GenerateContentConfig(temperature=cfg_ia["temperatura"], response_mime_type="application/json")

    def generar(prompt):
        return cliente.models.generate_content(model=cfg_ia["modelo"], contents=prompt, config=configuracion).text
    return generar


def resumen_plantilla(hallazgos, resumen):
    """Resumen y recomendación sin IA, armados con las mismas cifras."""
    primero, segundo = hallazgos[0], hallazgos[1]
    texto = (f"En el mes se costearon {resumen['lineas']:,} líneas en {resumen['operaciones']:,} embarques, y el "
             f"{resumen['tasa_caras']:.0%} salió cara. Los gastos por encima de la meta suman "
             f"{resumen['exceso_usd']:,.0f} USD. Lo más importante: {primero['titulo'].lower()} "
             f"({primero['monto_usd']:,.0f} USD en juego) y {segundo['titulo'].lower()} "
             f"({segundo['monto_usd']:,.0f} USD en juego).")
    recomendacion = ("Antes de embarcar, revisar los pedidos chicos que viajarían por aéreo normal: consolidarlos "
                     "con otros pedidos o pasarlos a marítimo cuando el plazo lo permita.")
    return texto, recomendacion


def redactar_resumen(hallazgos, resumen, cfg, usar_ia=True, generar=None):
    """Resumen para gerencia: el de la IA si pasa la verificación; si no, el de la plantilla.

    `generar` permite inyectar otra función prompt -> texto (en las pruebas, una respuesta fija).
    Devuelve un diccionario con el texto final y la traza completa (prompt, respuesta, verificación).
    """
    cfg_ia = cfg.get("ia", {})                                    # sin sección "ia" solo hay plantilla
    cifras = cifras_disponibles(hallazgos, resumen, cfg)
    traza = {"modelo": cfg_ia.get("modelo"), "usado_ia": False, "motivo": None, "prompt": None,
             "respuesta": None, "problemas": [], "cifras_verificadas": 0}

    if usar_ia and cfg_ia:
        traza["prompt"] = armar_prompt(hallazgos, cifras, cfg)
        try:
            generar = generar or generador_gemini(cfg_ia)
            traza["respuesta"] = generar(traza["prompt"])
            salida = interpretar_respuesta(traza["respuesta"])
            traza["problemas"] = verificar_redaccion(salida, cifras, cfg_ia["tolerancia_cita"], cfg_ia["max_palabras"])
            if traza["problemas"]:
                traza["motivo"] = f"la verificación encontró {len(traza['problemas'])} problema(s)"
            else:
                traza.update(usado_ia=True, cifras_verificadas=len(salida["cifras_citadas"]),
                             resumen=salida["resumen"], recomendacion=salida["recomendacion"])
        except RuntimeError as error:                             # sin clave
            traza["motivo"] = str(error)
        except ValueError as error:                               # respuesta sin la forma pedida
            traza["motivo"] = str(error)
        except Exception as error:                                # errores de la API o de la conexión
            traza["motivo"] = f"error al llamar a la IA ({type(error).__name__}): {str(error)[:150]}"
    else:
        traza["motivo"] = "desactivada con --sin-ia" if cfg_ia else "sin sección 'ia' en la configuración"

    if not traza["usado_ia"]:
        traza["resumen"], traza["recomendacion"] = resumen_plantilla(hallazgos, resumen)
        log.warning("Resumen con plantilla: %s", traza["motivo"])
        for problema in traza["problemas"]:
            log.warning("  %s", problema)
    else:
        log.info("Resumen redactado por IA (%s): %d cifras verificadas", cfg_ia["modelo"], traza["cifras_verificadas"])
    return traza


# --- Informe ---
def resumen_mes(integrada, mes, cfg):
    df = filtrar_mes(integrada, mes)
    return {
        "lineas": len(df), "operaciones": int(df["Operación"].nunique()),
        "exw_usd": float(df["EXW"].sum()), "gastos_usd": float(df["total_gastos"].sum()),
        "tasa_caras": tasa_caras(df, cfg["objetivo"]),
        "exceso_usd": exceso_sobre_meta(df, cfg["umbral_cara"]),
    }


def redactar_informe(hallazgos, resumen, metricas, cfg, mes, redaccion=None):
    """Informe en Markdown, con las cifras tal como las calculan las funciones de este módulo.

    `redaccion` es el resultado de redactar_resumen; si no se pasa, el resumen sale de la plantilla.
    """
    fuentes = metricas["fuentes"]
    if redaccion is None:
        redaccion = redactar_resumen(hallazgos, resumen, cfg, usar_ia=False)
    if redaccion["usado_ia"]:
        origen = (f"*Redactado por IA ({redaccion['modelo']}). Las {redaccion['cifras_verificadas']} cifras "
                  f"citadas se verificaron contra los cálculos de `insights.py`.*")
    else:
        origen = f"*Redactado con plantilla (IA no usada: {redaccion['motivo']}).*"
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
        "## Resumen para gerencia",
        "",
        redaccion["resumen"],
        "",
        f"**Recomendación.** {redaccion['recomendacion']}",
        "",
        origen,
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

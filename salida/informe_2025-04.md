# Informe automático · Costo de importación de repuestos · 2025-04

*Generado por informe.py a partir de `salida/dataset_integrado.csv` y `salida/metricas.json` (2026-12-03T00:11:14).*

## Pregunta

¿Se puede anticipar, antes de costear, si una línea de repuestos tendrá gastos de importación mayores al 10% de su valor EXW?

## Resumen para gerencia

Durante el mes, Komatsu Perú gestionó 80 operaciones con 1,248 líneas costeadas, alcanzando un valor EXW de 7,988,579 USD y 553,913 USD en gastos de importación. Se define como línea cara aquella cuyos gastos superan el 10 % de su valor EXW. La proporción de líneas caras del mes fue 43 %. El hallazgo principal indica que el aéreo normal es la vía con más líneas caras, registrando una proporción de 49 %, lo que generó 93,337 USD en exceso sobre la meta. Asimismo, los embarques chicos concentran las líneas caras con una proporción de 79 %.

**Recomendación.** La gerencia debe optimizar la consolidación de cargas para evitar los embarques chicos y restringir el uso de la vía aérea normal, reduciendo así el elevado exceso de gastos en la importación de repuestos.

*Redactado por IA (gemini-3.5-flash-lite). Las 9 cifras citadas se verificaron contra los cálculos de `insights.py`.*

## El mes en cifras

| Indicador | Valor |
|---|---|
| Líneas costeadas | 1,248 |
| Operaciones (embarques) | 80 |
| EXW total | 7,988,579 USD |
| Gastos de importación | 553,913 USD (6.9% del EXW) |
| Líneas caras (gastos > 10% del EXW) | 42.9% |
| Gastos por encima de la meta, línea por línea | 109,067 USD |

## Hallazgos, por prioridad

La prioridad la da el monto en juego, en USD: en los segmentos, los gastos que superan la meta del 10 % del EXW; en el tipo de cambio, el efecto de su variación. El modelo va al final: es una herramienta.

### 1. El aéreo normal es la vía con más líneas caras

Por aéreo normal viajan 1,056 de 1,248 líneas y sale cara el 49%, frente al 11% por marítimo. En conjunto, el aéreo normal gasta 9.6% del EXW y el marítimo 3.5%, contra una meta de 10%. · **En juego:** 93,337 USD

### 2. Los embarques chicos concentran las líneas caras

En las operaciones del cuartil más chico (EXW total hasta 56,558 USD) sale cara el 79% de las líneas, frente al 14% en el cuartil más grande y al 43% del total. · **En juego:** 67,829 USD

### 3. El sol más débil encareció el gasto en soles

El tipo de cambio venta promedió S/ 3.704 por dólar en 2025-04, frente a S/ 3.646 en 2025-03 (BCRP). Sobre 553,913 USD de gastos de importación, la diferencia equivale a S/ +32,122 (+1.6%), sin que cambie un solo dólar de gasto. · **En juego:** 8,672 USD

### 4. Los cargos fijos castigan a las líneas de poco valor

Las líneas con EXW de hasta 262 USD (el cuarto de menor valor) salen caras en un 55%, frente al 18% de las de 4,890 USD o más. Flete interno de origen y almacenamiento son montos por línea. · **En juego:** 4,792 USD

### 5. El modelo anticipa mejor que decir siempre «no es cara», con incertidumbre

En validación cruzada agrupada por operación acierta 72% ± 14%, frente a 57% de la línea base, y gana en 22 de 25 pliegues. En 17 operaciones que no vio acierta 73% frente a 57% (AUC 0.88).

## Limitaciones

- Un solo mes de costeo (80 operaciones): no hay estacionalidad ni variación real del tipo de cambio.
- Los gastos se prorratean por operación: cuando el modelo se equivoca con un embarque, falla en casi todas sus líneas.
- Faltan peso, volumen e incoterm, los determinantes directos del flete.

## Fuentes

- **costeo**: https://komatsu.aerion.fyi/v1/costeo · consultada el 2026-12-03 · 1,291 filas (costeo_2026-12-03.csv)
- **tipo_cambio**: https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PD04640PD/json/2025-03-17/2025-04-30 · consultada el 2026-12-03 · 33 filas (tipo_cambio_2026-12-03.csv)

# Caso Komatsu: costo de importación de repuestos

Proyecto final integrador · Fundamentos de Programación (662701) · Maestría en Ciencia de Datos para los Negocios · Universidad de Lima

## Integrantes

- Arias Lora, Diego Andre
- Mori Santiago, Deysi Vanesa
- Coral Sánchez, Cristian Daniel
- Gutierrez Sanchez, Mario Alonso

## Pregunta de negocio

Antes de costear una importación, ¿se puede anticipar si una línea de repuestos saldrá **cara**, es decir, con gastos de importación mayores al 10 % de su valor EXW?

**Decisión que apoya:** qué pedidos conviene consolidar o reprogramar antes de embarcarlos, para que sus líneas no carguen gastos desproporcionados (fletes y cargos fijos por línea).

## Proceso

```mermaid
flowchart LR
    A[API del costeo<br/>komatsu.aerion.fyi] --> C[Instantáneas fechadas<br/>datos_api/]
    B[API del BCRP<br/>tipo de cambio] --> C
    C --> D[Integración<br/>limpieza · unión validada · objetivo · controles]
    D --> E[Preparación y modelo<br/>pipeline scikit-learn · validación agrupada]
    E --> F[modelos/<br/>pipeline .joblib]
    D --> G[Informe automático<br/>hallazgos priorizados]
    E --> G
```

| Paso | Módulo | Qué hace |
|---|---|---|
| Extracción | `extraccion.py` | Consulta las dos API, valida contra el total de control y guarda una instantánea fechada. Si una API no responde, usa la última instantánea |
| Integración | `transformaciones.py` | Limpieza, unión con el tipo de cambio (`validate="many_to_one"`), objetivo `es_cara` y verificación de filas y totales |
| Atributos | `atributos.py` | Atributos de línea, operación, tiempo y tipo de cambio; transformadores propios `ExwRelativo` y `AgruparRaras` |
| Modelo | `modelado.py` | Partición y validación cruzada por operación, línea base, entrenamiento final y guardado |
| Hallazgos | `insights.py` | Hallazgos con cifra, comparación y monto en juego, ordenados por prioridad |

## Instalación y ejecución

### Google Colab (sesión nueva)

1. Abra un cuaderno nuevo en Colab.
2. Agregue la clave de la API del costeo en **Secretos** (el ícono de llave del panel izquierdo): nombre `KOMATSU_API_KEY`, valor: la clave que viene en el informe ejecutivo. Active el acceso del cuaderno al secreto.
3. Ejecute, en este orden:

```
!git clone <URL del repositorio>
%cd <carpeta del repositorio>
!pip install -r requirements.txt
```

```python
import os
from google.colab import userdata
os.environ["KOMATSU_API_KEY"] = userdata.get("KOMATSU_API_KEY")   # los scripts la leen del entorno
```

```
!python preparar.py --config config.json
!python informe.py --mes 2025-04
!python -m pytest -q
```

Si `pip` avisa que hay que reiniciar la sesión (cambia la versión de numpy o pandas), reiníciela y continúe desde `%cd`.

4. Para el notebook: abra `informe.ipynb` desde la carpeta del repositorio y use *Entorno de ejecución → Reiniciar sesión y ejecutar todo*.

### En una computadora (Python 3.11)

```
pip install -r requirements.txt
copy .env.example .env          (en macOS o Linux: cp .env.example .env)
```

Abra `.env` y pegue la clave después de `KOMATSU_API_KEY=`. Luego:

```
python preparar.py --config config.json
python informe.py --mes 2025-04
python -m pytest -q
```

### Parámetros

| Script | Parámetro | Descripción |
|---|---|---|
| `preparar.py` | `--config` | Archivo de configuración (por defecto `config.json`) |
| `preparar.py` | `--sin-actualizar` | No consulta las API: usa las últimas instantáneas de `datos_api/` |
| `informe.py` | `--mes` | Periodo a informar, en formato `AAAA-MM`. Los datos del caso son de `2025-04`; otro mes da un error que lista los disponibles |
| `informe.py` | `--config` | Archivo de configuración (por defecto `config.json`) |

**Sin clave o sin conexión** el proceso no se detiene: avisa en el log y sigue con la última instantánea de `datos_api/`, que viene en el repositorio.

## Configuración y claves

Todo lo que se puede cambiar sin tocar el código está en `config.json`: direcciones de las API, carpetas, reglas de limpieza, totales de control, umbral, semilla, listas de columnas y la variante del modelo.

La única clave es la de la API del costeo (solo lectura). **No está en el código ni en `config.json`.** Se lee, en este orden, de:

1. la variable de entorno `KOMATSU_API_KEY`;
2. el archivo `.env` en la carpeta del proyecto (no se sube al repositorio: está en `.gitignore`; el modelo es `.env.example`);
3. los secretos de Colab (`google.colab.userdata`), cuando se ejecuta dentro de un cuaderno.

La clave se entrega aparte, en el informe ejecutivo. La API del BCRP no usa clave.

## Qué produce cada script

| Script | Salida | Contenido |
|---|---|---|
| `preparar.py` | `datos_api/costeo_AAAA-MM-DD.csv` | Instantánea del costeo, con la fecha de consulta |
| | `datos_api/tipo_cambio_AAAA-MM-DD.csv` | Instantánea del tipo de cambio, con la fecha de consulta |
| | `datos_api/fuentes.json` | Dirección, fecha de consulta, archivo y filas de cada instantánea |
| | `salida/dataset_integrado.csv` | Tabla integrada y verificada (1 248 líneas, 80 operaciones) |
| | `salida/metricas.json` | Validación cruzada, línea base y resultado en la prueba |
| | `salida/preparar.log` | Log del proceso con las cifras de control (filas y Σ EXW) |
| | `modelos/pipeline_komatsu.joblib` | Pipeline completo entrenado (preparación + modelo) |
| | `modelos/versiones.json`, `modelos/operaciones_prueba.json` | Versiones de las bibliotecas y operaciones reservadas para la prueba |
| `informe.py` | `salida/informe_AAAA-MM.md` | Informe automático: el mes en cifras, hallazgos priorizados, limitaciones y fuentes |
| | `salida/hallazgos_AAAA-MM.csv` | Hallazgos con cifra, comparación y monto en juego |
| | `salida/informe.log` | Log del informe |
| `pytest` | — | 29 pruebas sobre extracción, integración, atributos, modelado e insights (sin conexión) |

## Contenido del repositorio

| Archivo o carpeta | Contenido |
|---|---|
| `informe.ipynb` | Notebook de informe: importa los módulos y explica el caso, las decisiones y los resultados con gráficos |
| `preparar.py`, `informe.py` | Scripts del proceso |
| `extraccion.py`, `transformaciones.py`, `atributos.py`, `modelado.py`, `insights.py` | Módulos |
| `config.json` | Configuración (sin claves) |
| `tests/` | Pruebas con pytest |
| `datos_api/` | Instantáneas fechadas de las dos API |
| `modelos/`, `salida/` | Pipeline guardado; dataset integrado, métricas, informe y logs |
| `registro_ia.md` | Registro de uso de IA |
| `docs/` | Informe ejecutivo y diapositivas (PDF) |

Los datos propios del caso (el costeo de importaciones) se obtienen de la API del costeo, por eso no hay una carpeta `datos/`: sus instantáneas están en `datos_api/`.

## Fuentes

| Fuente | Dirección | Fecha de consulta | Condiciones de uso |
|---|---|---|---|
| Costeo de importaciones Komatsu, repuestos, abril 2025 (API) | https://komatsu.aerion.fyi/v1/costeo · control: `/v1/costeo/control` | La de cada ejecución, en `datos_api/fuentes.json` (última: 2026-12-03) | Datos del caso, de uso académico. Clave de solo lectura |
| BCRP, serie `PD04640PD`: tipo de cambio venta, sistema bancario SBS (S/ por US$) | https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PD04640PD/json/2025-03-17/2025-04-30 | La de cada ejecución, en `datos_api/fuentes.json` (última: 2026-12-03) | Datos públicos del Banco Central de Reserva del Perú; se cita la fuente |

## Uso de IA

Ver `registro_ia.md`.

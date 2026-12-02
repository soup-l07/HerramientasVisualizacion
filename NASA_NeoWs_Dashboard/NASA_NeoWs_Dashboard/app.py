
import os
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

# --------------------------------------------------
# CONFIGURACION GENERAL
# --------------------------------------------------

st.set_page_config(
    page_title="NASA NeoWs | Explorador de asteroides",
    page_icon="☄️",
    layout="wide"
)

API_URL = "https://api.nasa.gov/neo/rest/v1/feed"

# Paleta de colores de la actividad
GRIS = "#B9C3D1"
AZUL = "#1C4C9A"
NARANJA = "#E69F00"
CELESTE = "#56B4E9"
VERDE = "#009E73"
AZUL_SECUNDARIO = "#0072B2"

# Obtener API KEY
api_key = os.getenv("NASA_API_KEY", "")

try:
    api_key = api_key or st.secrets.get("NASA_API_KEY", "")
except Exception:
    pass

api_key = api_key or "DEMO_KEY"

# --------------------------------------------------
# ESTILOS
# --------------------------------------------------

st.markdown(
    """
    <style>
    .main {
        background-color: #F7F9FC;
    }
    h1, h2, h3 {
        color: #1C4C9A;
    }
    </style>
    """,
    unsafe_allow_html=True
)

st.title("☄️ Explorador de asteroides cercanos a la Tierra")
st.caption(
    "Análisis interactivo de objetos cercanos a la Tierra "
    "mediante NASA Open APIs — Near Earth Object Web Service."
)

st.info(
    "Se analizan aproximadamente 90 días de observaciones "
    "mediante consultas consecutivas a NASA NeoWs."
)

# --------------------------------------------------
# CONSULTA Y LIMPIEZA DE DATOS
# --------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def consultar(inicio, fin, key):

    fecha_actual = date.fromisoformat(inicio)
    fecha_final = date.fromisoformat(fin)

    registros = []
    total_api = 0

    while fecha_actual <= fecha_final:

        fin_bloque = min(
            fecha_actual + timedelta(days=6),
            fecha_final
        )

        response = requests.get(
            API_URL,
            params={
                "start_date": fecha_actual.isoformat(),
                "end_date": fin_bloque.isoformat(),
                "api_key": key
            },
            timeout=30
        )

        if response.status_code == 401:
            raise RuntimeError(
                "La llave de NASA no es válida."
            )

        if response.status_code == 403:
            raise RuntimeError(
                "NASA rechazó la solicitud. Revisa tu API key."
            )

        if response.status_code == 429:
            raise RuntimeError(
                "Se alcanzó el límite de solicitudes de NASA."
            )

        response.raise_for_status()

        payload = response.json()

        total_api += payload.get("element_count", 0)

        for fecha, objetos in payload.get(
            "near_earth_objects", {}
        ).items():

            for obj in objetos:

                aproximaciones = obj.get(
                    "close_approach_data", []
                )

                if not aproximaciones:
                    continue

                approach = aproximaciones[0]

                metros = obj.get(
                    "estimated_diameter", {}
                ).get("meters", {})

                velocidad = approach.get(
                    "relative_velocity", {}
                )

                distancia = approach.get(
                    "miss_distance", {}
                )

                dmin = metros.get(
                    "estimated_diameter_min"
                )

                dmax = metros.get(
                    "estimated_diameter_max"
                )

                registros.append({
                    "id": obj.get("id"),
                    "nombre": obj.get("name", "Sin nombre"),
                    "fecha": approach.get(
                        "close_approach_date", fecha
                    ),
                    "diametro_min_m": dmin,
                    "diametro_max_m": dmax,
                    "diametro_promedio_m": (
                        (dmin + dmax) / 2
                        if dmin is not None and dmax is not None
                        else None
                    ),
                    "velocidad_kmh": pd.to_numeric(
                        velocidad.get("kilometers_per_hour"),
                        errors="coerce"
                    ),
                    "distancia_km": pd.to_numeric(
                        distancia.get("kilometers"),
                        errors="coerce"
                    ),
                    "potencialmente_peligroso": bool(
                        obj.get(
                            "is_potentially_hazardous_asteroid",
                            False
                        )
                    ),
                    "orbita": approach.get(
                        "orbiting_body", "No disponible"
                    ),
                    "url_nasa": obj.get("nasa_jpl_url", "")
                })

        fecha_actual = fin_bloque + timedelta(days=1)

    df = pd.DataFrame(registros)

    if not df.empty:

        df["fecha"] = pd.to_datetime(
            df["fecha"], errors="coerce"
        )

        df = df.drop_duplicates(
            subset=["id", "fecha"]
        )

    return df, total_api


# --------------------------------------------------
# BARRA LATERAL Y FILTROS
# --------------------------------------------------

with st.sidebar:

    st.header("⚙️ Panel de filtros")

    hoy = date.today()

    fecha_fin = st.date_input(
        "Fecha final",
        value=hoy,
        min_value=hoy - timedelta(days=365),
        max_value=hoy
    )

    fecha_inicio = st.date_input(
        "Fecha inicial",
        value=hoy - timedelta(days=89),
        min_value=hoy - timedelta(days=365),
        max_value=hoy
    )

    peligrosos = st.checkbox(
        "Mostrar solo asteroides potencialmente peligrosos",
        value=False
    )

    diametro_maximo = st.slider(
        "Diámetro máximo (metros)",
        min_value=1,
        max_value=1000,
        value=1000
    )

    st.divider()

    st.caption("Fuente: NASA Open APIs")
    st.caption("Servicio: NeoWs")


if fecha_inicio > fecha_fin:

    st.error(
        "La fecha inicial debe ser anterior a la fecha final."
    )
    st.stop()

if (fecha_fin - fecha_inicio).days > 89:

    st.error(
        "Selecciona un periodo máximo de 90 días."
    )
    st.stop()


# --------------------------------------------------
# CARGA DE INFORMACION
# --------------------------------------------------

try:

    with st.spinner(
        "Consultando NASA NeoWs y procesando asteroides..."
    ):

        df, total_api = consultar(
            fecha_inicio.isoformat(),
            fecha_fin.isoformat(),
            api_key
        )

except requests.exceptions.Timeout:

    st.error(
        "La solicitud a NASA tardó demasiado. Intenta nuevamente."
    )
    st.stop()

except requests.exceptions.RequestException as error:

    st.error(
        f"No fue posible consultar NASA: {error}"
    )
    st.stop()

except (RuntimeError, ValueError) as error:

    st.error(str(error))
    st.stop()


if df.empty:

    st.warning(
        "No se encontraron asteroides para el periodo seleccionado."
    )
    st.stop()


# --------------------------------------------------
# APLICACION DE FILTROS
# --------------------------------------------------

vista = df.copy()

if peligrosos:

    vista = vista[
        vista["potencialmente_peligroso"]
    ]

vista = vista[
    vista["diametro_max_m"].fillna(0) <= diametro_maximo
]

if vista.empty:

    st.warning(
        "No existen registros que coincidan con los filtros seleccionados."
    )
    st.stop()


# --------------------------------------------------
# METRICAS PRINCIPALES
# --------------------------------------------------

st.subheader("📊 Resumen general")

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Asteroides detectados",
    f"{len(vista):,}"
)

c2.metric(
    "Potencialmente peligrosos",
    f"{int(vista['potencialmente_peligroso'].sum()):,}"
)

diametro = vista["diametro_max_m"].max()

c3.metric(
    "Mayor diámetro estimado",
    f"{diametro:,.2f} m" if pd.notna(diametro) else "N/D"
)

velocidad = vista["velocidad_kmh"].max()

c4.metric(
    "Mayor velocidad registrada",
    f"{velocidad:,.0f} km/h"
    if pd.notna(velocidad) else "N/D"
)

st.caption(
    f"Periodo: {fecha_inicio:%d/%m/%Y} al "
    f"{fecha_fin:%d/%m/%Y} | "
    f"Registros únicos: {len(df):,} | "
    f"Elementos reportados por la API: {total_api:,}"
)

st.divider()


# --------------------------------------------------
# GRAFICA 1: COMPARACION POR FECHA
# --------------------------------------------------

st.subheader(
    "1. Los encuentros de asteroides varían según la fecha"
)

por_fecha = (
    vista.groupby("fecha")
    .size()
    .reset_index(name="cantidad")
)

fig1 = px.bar(
    por_fecha,
    x="fecha",
    y="cantidad",
    color_discrete_sequence=[AZUL],
    labels={
        "fecha": "Fecha de aproximación",
        "cantidad": "Cantidad de asteroides"
    }
)

fig1.update_layout(
    plot_bgcolor="white",
    paper_bgcolor="white"
)

st.plotly_chart(fig1, use_container_width=True)


# --------------------------------------------------
# GRAFICA 2: DISTRIBUCION DE DIAMETROS
# --------------------------------------------------

st.subheader(
    "2. La mayoría de los asteroides presenta diámetros reducidos"
)

diametros = vista.dropna(
    subset=["diametro_promedio_m"]
)

fig2 = px.histogram(
    diametros,
    x="diametro_promedio_m",
    nbins=25,
    color_discrete_sequence=[NARANJA],
    labels={
        "diametro_promedio_m": "Diámetro promedio estimado (m)",
        "count": "Cantidad de asteroides"
    }
)

fig2.update_layout(
    plot_bgcolor="white",
    paper_bgcolor="white"
)

st.plotly_chart(fig2, use_container_width=True)


# --------------------------------------------------
# GRAFICA 3: RELACION ENTRE VELOCIDAD Y DISTANCIA
# --------------------------------------------------

st.subheader(
    "3. La velocidad y la distancia muestran la distribución de aproximaciones"
)

dispersion = vista.dropna(
    subset=["velocidad_kmh", "distancia_km"]
)

if not dispersion.empty:

    fig3 = px.scatter(
        dispersion,
        x="distancia_km",
        y="velocidad_kmh",
        color="potencialmente_peligroso",
        size="diametro_promedio_m",
        hover_name="nombre",
        color_discrete_map={
            False: CELESTE,
            True: NARANJA
        },
        labels={
            "distancia_km": "Distancia de aproximación (km)",
            "velocidad_kmh": "Velocidad relativa (km/h)",
            "potencialmente_peligroso": "Potencialmente peligroso"
        }
    )

    fig3.update_layout(
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    st.plotly_chart(fig3, use_container_width=True)

else:

    st.info(
        "No existen suficientes datos para esta gráfica."
    )


# --------------------------------------------------
# GRAFICA 4: PROPORCION DE ASTEROIDES PELIGROSOS
# --------------------------------------------------

st.subheader(
    "4. Proporción de asteroides clasificados como potencialmente peligrosos"
)

conteo_peligro = (
    vista["potencialmente_peligroso"]
    .value_counts()
    .reset_index()
)

conteo_peligro.columns = [
    "clasificacion",
    "cantidad"
]

conteo_peligro["clasificacion"] = (
    conteo_peligro["clasificacion"]
    .map({
        True: "Potencialmente peligrosos",
        False: "No potencialmente peligrosos"
    })
)

fig4 = px.pie(
    conteo_peligro,
    names="clasificacion",
    values="cantidad",
    hole=0.4,
    color="clasificacion",
    color_discrete_map={
        "Potencialmente peligrosos": NARANJA,
        "No potencialmente peligrosos": VERDE
    }
)

fig4.update_traces(
    textposition="inside",
    textinfo="percent+label"
)

st.plotly_chart(fig4, use_container_width=True)


# --------------------------------------------------
# TABLA DE DATOS
# --------------------------------------------------

st.divider()

st.subheader("📋 Tabla de asteroides")

columnas = [
    "nombre",
    "fecha",
    "diametro_min_m",
    "diametro_max_m",
    "velocidad_kmh",
    "distancia_km",
    "potencialmente_peligroso",
    "orbita"
]

tabla = vista[columnas].rename(
    columns={
        "nombre": "Asteroide",
        "fecha": "Fecha de aproximación",
        "diametro_min_m": "Diámetro mínimo (m)",
        "diametro_max_m": "Diámetro máximo (m)",
        "velocidad_kmh": "Velocidad (km/h)",
        "distancia_km": "Distancia (km)",
        "potencialmente_peligroso": "Potencialmente peligroso",
        "orbita": "Cuerpo orbital"
    }
)

st.dataframe(
    tabla,
    use_container_width=True,
    hide_index=True
)


# --------------------------------------------------
# DESCARGA DE DATOS
# --------------------------------------------------

csv = vista.to_csv(
    index=False
).encode("utf-8-sig")

st.download_button(
    "⬇️ Descargar datos en CSV",
    data=csv,
    file_name=(
        f"nasa_neows_{fecha_inicio}_{fecha_fin}.csv"
    ),
    mime="text/csv"
)

st.caption(
    "Fuente: NASA/JPL mediante NASA Open APIs — "
    "Near Earth Object Web Service (NeoWs)."
)

import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
import streamlit as st


GRIS = "#B9C3D1"
AZUL = "#1C4C9A"

URL_PELICULAS = "https://api.themoviedb.org/3/discover/movie"
URL_GENEROS = "https://api.themoviedb.org/3/genre/movie/list"
PAGINAS = 30

st.set_page_config(page_title="Tablero TMDB", layout="wide")


class ErrorApi(Exception):
    pass


def leer_token():
    try:
        token = st.secrets["tmdb_token"]
    except Exception:
        return None
    token = str(token).strip()
    if token == "" or token == "AQUI_VA_TU_TOKEN":
        return None
    return token


def pedir(url, token, params):
    encabezados = {"Authorization": "Bearer " + token}
    try:
        respuesta = requests.get(url, headers=encabezados, params=params, timeout=20)
    except requests.exceptions.RequestException:
        raise ErrorApi("No se pudo conectar con TMDB. Revisa tu internet o intenta mas tarde.")

    if respuesta.status_code == 401:
        raise ErrorApi("TMDB rechazo el token (error 401). Revisa que sea el API Read Access Token.")
    if respuesta.status_code == 429:
        raise ErrorApi("Se paso el limite de peticiones de TMDB (error 429). Espera un momento y recarga.")
    if respuesta.status_code != 200:
        raise ErrorApi("TMDB respondio con error " + str(respuesta.status_code) + ".")

    try:
        return respuesta.json()
    except ValueError:
        raise ErrorApi("TMDB no devolvio JSON.")


@st.cache_data(ttl=86400, show_spinner=False)
def traer_peliculas(token):
    generos = pedir(URL_GENEROS, token, {"language": "es-MX"})["genres"]
    nombres = {}
    for g in generos:
        nombres[g["id"]] = g["name"]

    parametros = {
        "primary_release_date.gte": "2010-01-01",
        "primary_release_date.lte": "2024-12-31",
        "sort_by": "popularity.desc",
        "vote_count.gte": 100,
        "include_adult": "false",
        "language": "es-MX",
    }

    filas = []
    for pagina in range(1, PAGINAS + 1):
        parametros["page"] = pagina
        datos = pedir(URL_PELICULAS, token, parametros)
        for p in datos.get("results", []):
            if len(p.get("genre_ids", [])) > 0:
                genero = nombres.get(p["genre_ids"][0])
            else:
                genero = None
            filas.append({
                "titulo": p.get("title"),
                "estreno": p.get("release_date"),
                "calificacion": p.get("vote_average"),
                "votos": p.get("vote_count"),
                "genero": genero,
            })
        time.sleep(0.25)

    return pd.DataFrame(filas)


def limpiar(df):
    df = df.drop_duplicates(subset="titulo")
    df["calificacion"] = pd.to_numeric(df["calificacion"], errors="coerce")
    df["votos"] = pd.to_numeric(df["votos"], errors="coerce")
    df["estreno"] = pd.to_datetime(df["estreno"], errors="coerce")
    df = df.dropna()
    df = df[df["calificacion"] > 0]
    df["anio"] = df["estreno"].dt.year.astype(int)
    return df


st.title("Peliculas populares de 2010 a 2024")
st.caption("Datos en vivo de la API de TMDB · peliculas con al menos 100 votos")

token = leer_token()
if token is None:
    st.error("Falta el token de TMDB. Agregalo en .streamlit/secrets.toml (o en Secrets de Streamlit Cloud) asi: tmdb_token = \"tu-token\"")
    st.stop()

try:
    with st.spinner("Consultando TMDB..."):
        crudo = traer_peliculas(token)
except ErrorApi as e:
    st.error(str(e))
    st.stop()
except Exception:
    st.error("La respuesta de TMDB vino con una forma que no se esperaba. Intenta recargar mas tarde.")
    st.stop()

if len(crudo) == 0:
    st.error("TMDB no regreso peliculas.")
    st.stop()

df = limpiar(crudo)


with st.sidebar:
    st.header("Filtros")
    anios = st.slider("Estreno entre", 2010, 2024, (2010, 2024))
    elegidos = st.multiselect("Genero", sorted(df["genero"].unique()), placeholder="Todos los generos")
    votos_min = st.number_input("Votos minimos", min_value=100, value=100, step=500)
    st.caption("Fuente: TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB.")

f = df[df["anio"].between(anios[0], anios[1]) & (df["votos"] >= votos_min)]
if len(elegidos) > 0:
    f = f[f["genero"].isin(elegidos)]

if len(f) == 0:
    st.warning("No hay peliculas con esos filtros. Prueba con otro rango, otro genero o menos votos minimos.")
    st.stop()


c1, c2, c3, c4 = st.columns(4)
c1.metric("Peliculas", len(f))
c2.metric("Calificacion promedio", f"{f['calificacion'].mean():.2f}")
c3.metric("Mediana de votos", f"{f['votos'].median():,.0f}")
c4.metric("Genero mas comun", f["genero"].value_counts().index[0])

st.divider()

izq1, der1 = st.columns(2)
izq2, der2 = st.columns(2)


with izq1:
    mediana = f["calificacion"].median()
    bajas = int((f["calificacion"] < 5).sum())
    st.subheader(f"La mitad de las peliculas tiene {mediana:.1f} puntos o mas")
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.hist(f["calificacion"], bins=20, color=GRIS, edgecolor="white")
    ax.axvline(mediana, color=AZUL, linewidth=2)
    ax.text(mediana, ax.get_ylim()[1] * 0.95, f" mediana {mediana:.1f}", color=AZUL, va="top")
    ax.set_xlabel("Calificacion (puntos, de 0 a 10)")
    ax.set_ylabel("Numero de peliculas")
    ax.spines[["top", "right"]].set_visible(False)
    st.pyplot(fig)
    plt.close(fig)
    if bajas == 1:
        st.caption("Solo 1 pelicula queda abajo de 5 puntos.")
    else:
        st.caption(f"{bajas} peliculas quedan abajo de 5 puntos.")


with der1:
    top = f["genero"].value_counts().head(8).index
    por_genero = f[f["genero"].isin(top)].groupby("genero")["calificacion"].median().sort_values()
    mejor = por_genero.index[-1]
    st.subheader(f"{mejor} es el genero mejor calificado ({por_genero.iloc[-1]:.1f} puntos)")
    colores = [GRIS] * len(por_genero)
    colores[-1] = AZUL
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.barh(por_genero.index, por_genero.values, color=colores)
    for i, valor in enumerate(por_genero.values):
        ax.text(valor + 0.1, i, f"{valor:.1f}", va="center")
    ax.set_xlim(0, 10)
    ax.set_xlabel("Calificacion mediana (puntos, de 0 a 10)")
    ax.set_ylabel("Genero")
    ax.spines[["top", "right"]].set_visible(False)
    st.pyplot(fig)
    plt.close(fig)
    st.caption("Se muestran los 8 generos con mas peliculas dentro de los filtros.")


with izq2:
    if len(f) >= 10:
        r = np.corrcoef(np.log10(f["votos"]), f["calificacion"])[0, 1]
        if r >= 0.3:
            titulo = f"Las peliculas con mas votos suelen estar mejor calificadas (r = {r:.2f})"
        elif r <= -0.3:
            titulo = f"Las peliculas con mas votos suelen estar peor calificadas (r = {r:.2f})"
        else:
            titulo = f"Tener mas votos casi no cambia la calificacion (r = {r:.2f})"
    else:
        titulo = "Hay muy pocas peliculas para ver si votos y calificacion se relacionan"
    st.subheader(titulo)
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.scatter(f["votos"], f["calificacion"], s=15, color=AZUL, alpha=0.5)
    ax.set_xscale("log")
    ax.set_xlabel("Numero de votos (escala logaritmica)")
    ax.set_ylabel("Calificacion (puntos, de 0 a 10)")
    ax.spines[["top", "right"]].set_visible(False)
    st.pyplot(fig)
    plt.close(fig)


with der2:
    por_anio = f.groupby("anio")["calificacion"].mean()
    primero = por_anio.iloc[0]
    ultimo = por_anio.iloc[-1]
    if len(por_anio) < 2:
        titulo = f"Solo hay peliculas de {por_anio.index[0]}: promedio de {primero:.1f} puntos"
    elif ultimo - primero >= 0.1:
        titulo = f"La calificacion promedio subio de {primero:.1f} en {por_anio.index[0]} a {ultimo:.1f} en {por_anio.index[-1]}"
    elif primero - ultimo >= 0.1:
        titulo = f"La calificacion promedio bajo de {primero:.1f} en {por_anio.index[0]} a {ultimo:.1f} en {por_anio.index[-1]}"
    else:
        titulo = f"La calificacion promedio se mantuvo cerca de {ultimo:.1f} puntos"
    st.subheader(titulo)
    promedio = f["calificacion"].mean()
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.axhline(promedio, color=GRIS, linestyle="--")
    ax.text(por_anio.index[0], promedio - 0.4, f"promedio general {promedio:.1f}", color="#555555", va="top")
    ax.plot(por_anio.index, por_anio.values, color=AZUL, marker="o", linewidth=2)
    ax.set_ylim(0, 10)
    ax.set_xticks(por_anio.index)
    ax.tick_params(axis="x", rotation=45)
    ax.set_xlabel("Año de estreno")
    ax.set_ylabel("Calificacion promedio (puntos, de 0 a 10)")
    ax.spines[["top", "right"]].set_visible(False)
    st.pyplot(fig)
    plt.close(fig)


with st.expander("Ver los datos filtrados"):
    st.dataframe(f.drop(columns="anio"), hide_index=True)

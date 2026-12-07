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

import streamlit as st
import pandas as pd
from streamlit_calendar import calendar
import datetime

# --- CONFIGURACIÓN INICIAL ---
st.set_page_config(page_title="Monitor de Vacaciones", layout="wide", page_icon="📅")

# --- 1. FUNCIÓN DE LIMPIEZA Y CARGA (BLINDADA) ---
@st.cache_data(show_spinner=False)
# --- REEMPLAZA ESTA FUNCIÓN ENTERA ---
@st.cache_data(show_spinner=False)
def cargar_datos(archivo):
    try:
        # 1. DETECCIÓN INTELIGENTE DE FORMATO
        nombre_archivo = archivo.name.lower()
        
        if nombre_archivo.endswith('.xlsx'):
            # Es un Excel real
            df = pd.read_excel(archivo)
        else:
            # Es un CSV (o txt). Usamos 'sep=None' y 'engine=python' para que 
            # Python adivine si usa comas (,) o punto y coma (;)
            # Probamos codificación 'latin-1' que es la estándar de Excel en español
            try:
                df = pd.read_csv(archivo, sep=None, engine='python', encoding='latin-1')
            except:
                # Si falla, intentamos utf-8
                archivo.seek(0)
                df = pd.read_csv(archivo, sep=None, engine='python', encoding='utf-8')

        # 2. LIMPIEZA DE COLUMNAS
        # Convertimos todo a mayúsculas y quitamos espacios vacíos
        df.columns = df.columns.astype(str).str.strip().str.upper()

        # 3. VERIFICACIÓN DE ESTRUCTURA
        # Buscamos columnas clave
        col_nombre = next((c for c in df.columns if "NOMBRE" in c or "APELLIDO" in c), None)
        col_area = next((c for c in df.columns if "AREA" in c or "ÁREA" in c), None)

        if not col_nombre or not col_area:
            st.error(f"⚠️ Columnas encontradas: {list(df.columns)}")
            return None, "No encuentro las columnas 'NOMBRES' o 'AREA'. Revisa la lista arriba."

        # 4. PROCESAMIENTO DE FECHAS (Wide -> Long)
        cols_inicio = [c for c in df.columns if "FECHA" in c and "INICIO" in c]
        
        datos_procesados = []

        for col_ini in cols_inicio:
            idx = df.columns.get_loc(col_ini)
            
            # Asumimos que la columna siguiente es el FIN
            if idx + 1 < len(df.columns):
                col_fin = df.columns[idx + 1]
                
                sub_df = df[[col_nombre, col_area, col_ini, col_fin]].copy()
                sub_df.columns = ['Nombre', 'Area', 'Inicio', 'Fin']
                
                # Conversión robusta de fechas (Maneja "30 al 31", guiones, etc.)
                sub_df['Inicio'] = pd.to_datetime(sub_df['Inicio'], errors='coerce', dayfirst=True)
                sub_df['Fin'] = pd.to_datetime(sub_df['Fin'], errors='coerce', dayfirst=True)
                
                sub_df = sub_df.dropna(subset=['Inicio', 'Fin'])
                datos_procesados.append(sub_df)

        if not datos_procesados:
            return None, "El archivo se leyó, pero no encontré fechas válidas. Verifica el formato de fecha (DD/MM/YYYY)."

        df_final = pd.concat(datos_procesados, ignore_index=True)
        df_final['id_vac'] = df_final.index
        
        return df_final, None

    except Exception as e:
        return None, f"Error leyendo el archivo: {str(e)}"

# --- 2. MOTOR DE CONFLICTOS (VECTORIZADO) ---
@st.cache_data(show_spinner=False)
def detectar_cruces(df):
    if df.empty: return df

    # Hacemos un cruce de la tabla consigo misma (Self-Join) por ÁREA
    merged = pd.merge(df, df, on='Area', suffixes=('', '_comp'))
    
    # Filtros para detectar choque:
    # 1. Distinto ID de vacación (no compararse consigo mismo)
    # 2. Distinto Nombre (opcional, pero ayuda a ver cruces entre compañeros)
    # 3. Solapamiento de fechas: (Inicio A <= Fin B) y (Fin A >= Inicio B)
    conflictos = merged[
        (merged['id_vac'] != merged['id_vac_comp']) &
        (merged['Nombre'] != merged['Nombre_comp']) &
        (merged['Inicio'] <= merged['Fin_comp']) & 
        (merged['Fin'] >= merged['Inicio_comp'])
    ]
    
    ids_conflictivos = conflictos['id_vac'].unique()
    
    # Asignar colores
    df['Color'] = '#28a745' # Verde (OK)
    df['Estado'] = 'OK'
    
    if len(ids_conflictivos) > 0:
        mask = df['id_vac'].isin(ids_conflictivos)
        df.loc[mask, 'Color'] = '#dc3545' # Rojo (Alerta)
        df.loc[mask, 'Estado'] = 'CONFLICTO'
        
    return df

# --- 3. INTERFAZ GRÁFICA (FRONTEND) ---
st.title("🗓️ Tablero de Vacaciones de Operaciones")

with st.sidebar:
    st.header("Carga de Datos")
    archivo = st.file_uploader("BD_Reporte.csv", type=["csv", "xlsx"])
    
    df_vista = pd.DataFrame()
    filtro_area = "Todas"
    
    if archivo:
        df_long, error = cargar_datos(archivo)
        
        if error:
            st.error(error)
        else:
            df_calculado = detectar_cruces(df_long)
            st.success("✅ Datos procesados correctamente")
            
            # Selector de Área
            areas_disponibles = sorted(df_calculado['Area'].unique())
            filtro_area = st.selectbox("Filtrar por Área:", ["Todas"] + areas_disponibles)
            
            # Aplicar filtro
            if filtro_area == "Todas":
                df_vista = df_calculado
            else:
                df_vista = df_calculado[df_calculado['Area'] == filtro_area]

# Panel Principal
if not df_vista.empty:
    # Métricas
    kpi1, kpi2, kpi3 = st.columns(3)
    kpi1.metric("Personas", df_vista['Nombre'].nunique())
    
    conflictos_qty = df_vista[df_vista['Estado'] == 'CONFLICTO']['Nombre'].nunique()
    kpi2.metric("Personas con Cruces", conflictos_qty, delta_color="inverse")
    
    # Calendario
    st.subheader(f"Calendario Visual - {filtro_area}")
    
    eventos = []
    for row in df_vista.itertuples():
        eventos.append({
            "title": f"{row.Nombre}",
            "start": row.Inicio.strftime("%Y-%m-%d"),
            "end": (row.Fin + datetime.timedelta(days=1)).strftime("%Y-%m-%d"), # FullCalendar necesita +1 día para mostrar barra completa
            "backgroundColor": row.Color,
            "borderColor": row.Color
        })
        
    opciones_cal = {
        "headerToolbar": {"left": "today prev,next", "center": "title", "right": "multiMonthYear,dayGridMonth"},
        "initialView": "multiMonthYear",
        "height": "650px"
    }
    
    calendar(events=eventos, options=opciones_cal, key="mi_calendario")

    # Tabla Detallada
    with st.expander("Ver Tabla de Datos"):
        st.dataframe(df_vista[['Nombre', 'Area', 'Inicio', 'Fin', 'Estado']], use_container_width=True)

elif archivo is None:
    st.info("👈 Sube el archivo 'BD_Reporte.xlsx - 2026.csv' para comenzar.")
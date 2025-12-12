import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import numpy as np
from io import BytesIO

# --- CONFIGURACIÓN Y CONSTANTES ---

st.set_page_config(layout="wide", page_title="Visor CSM - Multi-Estructura")
st.markdown("""<style>.main { background-color: #0e1107; color: white; } h1 { color: #4F8BF9; }</style>""", unsafe_allow_html=True)

G = 9.81 # m/s^2 (Aceleración de la gravedad)
SHEET_CAPACITY = 'Curva Reporte' 
SHEET_SPECTRUM = 'Response Spectrum' 

# --- 1. FUNCIÓN DE CARGA Y PROCESAMIENTO DE DATOS ---
# (Esta función permanece igual ya que solo procesa un archivo a la vez)

def process_file_data(uploaded_file):
    """
    Carga, limpia y procesa los datos de un archivo Excel. 
    Retorna un diccionario con los datos listos para graficar o levanta un error.
    """
    try:
        # Usamos BytesIO para leer el archivo subido en memoria
        # Aseguramos que el puntero esté al inicio si se leyó antes (importante para Streamlit)
        uploaded_file.seek(0) 
        xls = pd.ExcelFile(BytesIO(uploaded_file.read()))
        
        # --- A. Cargar Curva de Capacidad y Datos del PP ---
        if SHEET_CAPACITY not in xls.sheet_names:
            raise ValueError(f"Falta la hoja requerida: '{SHEET_CAPACITY}'")
            
        cap_df = xls.parse(SHEET_CAPACITY)
        cap_df.columns = cap_df.columns.str.strip()
        
        pp_row = cap_df.iloc[0]
        pp_sd = pd.to_numeric(pp_row.get('PP_Sd'), errors='coerce')
        pp_sa = pd.to_numeric(pp_row.get('PP_Sa'), errors='coerce')
        T_secant = pd.to_numeric(pp_row.get('T_secant'), errors='coerce')

        required_cols = ['Sd', 'Sa']
        capacity_curve = cap_df[required_cols].apply(pd.to_numeric, errors='coerce').dropna().reset_index(drop=True)

        # --- B. Cargar Espectro Elástico y Convertir a (Sd, Sa) ---
        if SHEET_SPECTRUM not in xls.sheet_names:
            raise ValueError(f"Falta la hoja requerida: '{SHEET_SPECTRUM}'")
            
        spect_df = xls.parse(SHEET_SPECTRUM)
        spect_df.columns = spect_df.columns.str.strip()
        
        spect_df = spect_df.rename(columns={'Period': 'T', 'Value': 'Sa'}).apply(pd.to_numeric, errors='coerce').dropna()
        
        # Conversión: Sd = Sa * (T^2 / (4*pi^2)) * G
        spect_df['T_eff'] = spect_df['T'].apply(lambda t: t if t > 0 else 1e-6)
        spect_df['Sd'] = spect_df['Sa'] * (spect_df['T_eff']**2 / (4 * np.pi**2)) * G
        spectrum_sd_sa = spect_df[['Sd', 'Sa']]
        
        # --- C. Verificación Final ---
        if pp_sd is None or T_secant is None or capacity_curve.empty or spectrum_sd_sa.empty:
             raise ValueError("Datos clave (PP_Sd, T_secant, o curvas) faltantes o inválidos en el Excel.")
             
        return {
            'pp_sd': pp_sd,
            'pp_sa': pp_sa,
            'T_secant': T_secant,
            'capacity': capacity_curve,
            'spectrum_sd_sa': spectrum_sd_sa
        }
        
    except Exception as e:
        # Re-lanza la excepción con un mensaje claro
        raise Exception(f"Error: {e}")


# --- 2. FUNCIÓN DE VISUALIZACIÓN ESTÁTICA ---

def plot_static_csm(data, structure_name):
    # (Esta función es la misma que ya teníamos)
    df_cap = data['capacity']
    df_spec = data['spectrum_sd_sa']
    pp_sd = data['pp_sd']
    pp_sa = data['pp_sa']
    t_secant = data['T_secant']
    
    fig = go.Figure()
    
    # 1. Espectro de Demanda (Elástico) - Morado
    fig.add_trace(go.Scatter(x=df_spec['Sd'], y=df_spec['Sa'], mode='lines', 
                             name='Espectro de Demanda (Elástico)', 
                             line=dict(color='purple', width=2)))

    # 2. Curva de Capacidad - Verde (Línea + Marcadores de los Pasos)
    fig.add_trace(go.Scatter(x=df_cap['Sd'], y=df_cap['Sa'], mode='lines+markers', 
                             name=f'Curva de Capacidad ({structure_name})', 
                             line=dict(color='green', width=3),
                             marker=dict(size=4, color='green')))

    # 3. Period Line (Línea Secante) - Cyan/Punteada
    
    if t_secant > 0 and pp_sd > 0:
        max_sd_plot = max(df_cap['Sd'].max(), df_spec['Sd'].max()) * 1.1
        R_secant = (t_secant**2) / (4 * np.pi**2)
        sa_final = max_sd_plot / (R_secant * G)
        
        fig.add_trace(go.Scatter(
            x=[0, max_sd_plot], y=[0, sa_final], 
            mode='lines', 
            name=f'Period Line (Tsec={t_secant:.3f}s)', 
            line=dict(color='cyan', width=2, dash='dash')
        ))

    # 4. Punto de Desempeño (PP) - Rojo (Marcado en sus coordenadas exactas)
    fig.add_trace(go.Scatter(
        x=[pp_sd], y=[pp_sa], 
        mode='markers', 
        name='Punto de Desempeño (PP) - Interpolado', 
        marker=dict(size=16, color='red', symbol='circle', line=dict(width=3, color='white'))
    ))
    
    # Estilo y Ejes
    max_sd_plot = max(df_cap['Sd'].max(), df_spec['Sd'].max()) * 1.1 
    max_sa_plot = df_spec['Sa'].max() * 1.1
    
    fig.update_layout(
        title=f"Espectro de Capacidad - Estructura: {structure_name}",
        xaxis_title="Desplazamiento Espectral $S_d$ (m)", 
        yaxis_title="Aceleración Espectral $S_a$ (g)", 
        template="plotly_dark", 
        height=650,
        xaxis=dict(range=[0, max_sd_plot]),
        yaxis=dict(range=[0, max_sa_plot])
    )
    return fig

# --- 3. LÓGICA PRINCIPAL (MAIN) ---

def main():
    st.title("Visor de Espectro de Capacidad (CSM)")
    
    # Inicializar el estado de la sesión para almacenar estructuras
    if 'structures' not in st.session_state:
        st.session_state['structures'] = {}
        
    st.sidebar.header("Cargar Estructuras")
    st.sidebar.markdown("""
    Sube uno o varios archivos Excel de tu análisis pushover. Se acumularán automáticamente.
    """)
    
    # *** CAMBIO CLAVE AQUÍ: accept_multiple_files=True ***
    uploaded_files = st.sidebar.file_uploader(
        "Subir Archivos Excel", 
        type=['xlsx'], 
        accept_multiple_files=True, 
        key="file_uploader"
    )

    # Manejar la carga de múltiples archivos
    if uploaded_files:
        
        # Usamos un contenedor para mostrar los mensajes de carga de forma organizada
        with st.sidebar.status("Procesando archivos...", expanded=True) as status:
            
            # 1. Iterar sobre la lista de archivos subidos
            for uploaded_file in uploaded_files:
                file_name = uploaded_file.name
                
                # Para evitar recargar archivos idénticos: 
                # Leemos el contenido para obtener un hash único del archivo
                file_content = uploaded_file.read() 
                uploaded_file.seek(0) # Resetear el puntero para la lectura de Pandas
                file_hash = hash(file_content)

                # Verificar si ya está cargado y no ha cambiado
                if file_name in st.session_state['structures'] and st.session_state['structures'][file_name]['hash'] == file_hash:
                    st.sidebar.caption(f"✅ '{file_name}' ya estaba cargado (sin cambios).")
                    continue

                try:
                    status.update(label=f"Procesando '{file_name}'...")
                    # 2. Procesar el archivo
                    data = process_file_data(uploaded_file)
                    
                    # 3. Almacenar en el estado de la sesión
                    st.session_state['structures'][file_name] = {
                        'data': data,
                        'hash': file_hash
                    }
                    st.sidebar.caption(f"✨ Estructura '{file_name}' cargada exitosamente.")
                
                except Exception as e:
                    st.sidebar.error(f"❌ Error con '{file_name}': {e}")
            
            status.update(label="Proceso de carga completado.", state="complete", expanded=False)


    # --- Selector de Estructuras ---
    
    if st.session_state['structures']:
        structure_keys = sorted(list(st.session_state['structures'].keys()))
        
        st.sidebar.header("Bloques Cargados")
        
        # En el selectbox, el valor predeterminado debe ser una clave válida si existe
        default_index = 0
        
        selected_key = st.sidebar.selectbox(
            "Selecciona la estructura a visualizar:",
            structure_keys,
            index=default_index,
            key="selector_estructura"
        )

        # Mostrar los datos y el gráfico de la estructura seleccionada
        if selected_key:
            selected_structure = st.session_state['structures'][selected_key]['data']
            
            # Gráfico principal
            st.plotly_chart(plot_static_csm(selected_structure, selected_key), use_container_width=True)
            

            # Tabla de Parámetros
            st.subheader(f"Parámetros de Desempeño: {selected_key}")
            data_pp = selected_structure
            table_data = {
                'Parámetro': ['$S_{d, PP}$', '$S_{a, PP}$', '$T_{secant}$', 'Pasos en Curva'],
                'Valor': [
                    f"{data_pp['pp_sd']:.5f} m", 
                    f"{data_pp['pp_sa']:.5f} g", 
                    f"{data_pp['T_secant']:.3f} s",
                    f"{len(data_pp['capacity'])}"
                ]
            }
            st.table(pd.DataFrame(table_data))
            
    else:
        st.info("Sube uno o varios archivos Excel para comenzar. Los archivos se acumularán en el menú lateral.")


if __name__ == "__main__":
    main()

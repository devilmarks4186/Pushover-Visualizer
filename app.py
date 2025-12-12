import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import numpy as np

# --- CONFIGURACIÓN Y CONSTANTES ---

st.set_page_config(layout="wide", page_title="Visor CSM Estático")
st.markdown("""<style>.main { background-color: #0e1107; color: white; } h1 { color: #4F8BF9; }</style>""", unsafe_allow_html=True)

G = 9.81 # m/s^2 (Aceleración de la gravedad)
SHEET_CAPACITY = 'Curva Reporte' 
SHEET_SPECTRUM = 'Response Spectrum' 

# --- 1. FUNCIÓN DE CARGA Y PROCESAMIENTO DE DATOS ---

@st.cache_data(show_spinner="Cargando datos de Excel y realizando conversiones...")
def load_and_process_data(uploaded_file):
    """
    Carga datos de las hojas especificadas, limpia los nombres de las columnas, 
    y realiza la conversión del espectro elástico de (T, Sa) a (Sd, Sa).
    Funciona para cualquier número de pasos.
    """
    try:
        xls = pd.ExcelFile(uploaded_file)
        data = {}

        # A. Cargar Curva de Capacidad y Datos del PP
        if SHEET_CAPACITY in xls.sheet_names:
            cap_df = xls.parse(SHEET_CAPACITY)
            
            # 1. FIX CRUCIAL: Limpiar nombres de columnas para evitar errores de espacios
            cap_df.columns = cap_df.columns.str.strip()
            
            # 2. Extraer datos del Punto de Desempeño (desde la primera fila, que contiene los valores interpolados)
            pp_row = cap_df.iloc[0]
            data['pp_sd'] = pd.to_numeric(pp_row['PP_Sd'], errors='coerce')
            data['pp_sa'] = pd.to_numeric(pp_row['PP_Sa'], errors='coerce')
            data['T_secant'] = pd.to_numeric(pp_row['T_secant'], errors='coerce')

            # 3. Extraer la Curva de Capacidad (Sd, Sa) - LEE TODAS LAS FILAS DE MANERA FLEXIBLE
            required_cols = ['Sd', 'Sa']
            capacity_curve = cap_df[required_cols].apply(pd.to_numeric, errors='coerce').dropna().reset_index(drop=True)
            data['capacity'] = capacity_curve
        else:
            raise ValueError(f"Falta la hoja requerida: '{SHEET_CAPACITY}'")
        
        # B. Cargar Espectro Elástico y Convertir a (Sd, Sa)
        if SHEET_SPECTRUM in xls.sheet_names:
            spect_df = xls.parse(SHEET_SPECTRUM)
            spect_df.columns = spect_df.columns.str.strip()
            
            spect_df = spect_df.rename(columns={'Period': 'T', 'Value': 'Sa'}).apply(pd.to_numeric, errors='coerce').dropna()
            
            # Conversión: Sd = Sa * (T^2 / (4*pi^2)) * G
            spect_df['T_eff'] = spect_df['T'].apply(lambda t: t if t > 0 else 1e-6)
            spect_df['Sd'] = spect_df['Sa'] * (spect_df['T_eff']**2 / (4 * np.pi**2)) * G
            data['spectrum_sd_sa'] = spect_df[['Sd', 'Sa']]
        else:
            raise ValueError(f"Falta la hoja requerida: '{SHEET_SPECTRUM}'")
        
        # C. Verificar que los datos clave existen
        if data['pp_sd'] is None or data['T_secant'] is None or data['capacity'].empty or data['spectrum_sd_sa'].empty:
             raise ValueError("Datos clave (PP_Sd, T_secant, o curvas) faltantes o inválidos en el Excel.")
             
        return data
        
    except Exception as e:
        st.error(f"Error al procesar el archivo. Revise el nombre de las hojas y las columnas. Detalle: {e}")
        return None

# --- 2. FUNCIÓN DE VISUALIZACIÓN ESTÁTICA ---

def plot_static_csm(data):
    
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
                             name='Curva de Capacidad (Pasos)', 
                             line=dict(color='green', width=3),
                             marker=dict(size=4, color='green'))) # Muestra todos los pasos discretos

    # 3. Period Line (Línea Secante) - Cyan/Punteada
    
    if t_secant > 0 and pp_sd > 0:
        # Extensión del gráfico
        max_sd_plot = max(df_cap['Sd'].max(), df_spec['Sd'].max()) * 1.1
        
        # Pendiente de la línea radial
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
        title="Gráfico Estático del Espectro de Capacidad (CSM)",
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
    st.title("Visualización Estática del Espectro de Capacidad")
    st.sidebar.subheader("Carga de Archivo")
    st.sidebar.markdown("""
    **Estructura Requerida del Excel:**
    1. Hoja **`Curva Reporte`**: Columnas `Sd`, `Sa`, `PP_Sd`, `PP_Sa`, `T_secant`.
    2. Hoja **`Response Spectrum`**: Columnas `Period`, `Value` (Sa).
    
    *El código procesa cualquier número de pasos y marca el PP interpolado.*
    """)
    
    uploaded_file = st.sidebar.file_uploader("Sube tu archivo Excel", type=['xlsx'])
    
    if uploaded_file is not None:
        data = load_and_process_data(uploaded_file)
        
        if data is not None:
            # Muestra el gráfico
            st.plotly_chart(plot_static_csm(data), use_container_width=True)
            

            st.subheader("Parámetros de Desempeño")
            table_data = {
                'Parámetro': ['$S_{d, PP}$', '$S_{a, PP}$', '$T_{secant}$'],
                'Valor': [f"{data['pp_sd']:.5f} m", f"{data['pp_sa']:.5f} g", f"{data['T_secant']:.3f} s"]
            }
            st.table(pd.DataFrame(table_data))
        
if __name__ == "__main__":
    main()
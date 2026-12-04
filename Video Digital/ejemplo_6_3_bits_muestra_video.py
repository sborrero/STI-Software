import streamlit as st
import numpy as np

st.set_page_config(
    page_title="Bits por muestra - Vídeo digital",
    page_icon="🎞️",
    layout="centered"
)

st.title("Ejemplo visual interactivo")
st.caption("Cuantificación de la luminancia de un píxel")

# Controles
bits = st.slider(
    "Bits por muestra",
    min_value=1,
    max_value=8,
    value=3,
    step=1,
    help="Número de bits utilizados para codificar el valor de luminancia."
)

niveles = 2 ** bits

st.caption(f"{niveles} niveles disponibles")

st.divider()

luminancia = st.slider(
    "Valor original de luminancia",
    min_value=0.0,
    max_value=1.0,
    value=0.388,
    step=0.001,
    format="%.3f",
    help="Valor normalizado: 0 representa negro y 1 representa blanco."
)

# Cuantificación uniforme entre 0 y 1, incluyendo ambos extremos.
indice = int(np.rint(luminancia * (niveles - 1)))
valor_cuantificado = indice / (niveles - 1)
error = valor_cuantificado - luminancia

col1, col2 = st.columns(2)
with col1:
    st.caption("Valor cuantificado")
    st.subheader(f"{valor_cuantificado:.3f}")
with col2:
    st.caption("Error de cuantificación")
    st.subheader(f"{error:+.3f}")

st.markdown("**Niveles disponibles**")

# Representación de los niveles como parches de gris.
# Cada nivel corresponde a un valor de luminancia entre negro y blanco.
columnas = st.columns(niveles, gap="small")
for i, columna in enumerate(columnas):
    valor = i / (niveles - 1)
    gris = round(valor * 255)
    borde = "3px solid #e63946" if i == indice else "1px solid #888888"
    with columna:
        st.markdown(
            f"""
            <div style="
                height: 34px;
                width: 100%;
                background: rgb({gris},{gris},{gris});
                border: {borde};
                border-radius: 5px;
                box-sizing: border-box;">
            </div>
            <div style="text-align:center; font-size:0.78rem; margin-top:5px;">
                {valor:.2f}
            </div>
            """,
            unsafe_allow_html=True
        )

st.caption(
    "El nivel seleccionado es el más próximo al valor original, "
    "utilizando cuantificación uniforme."
)

with st.expander("Ver explicación y cálculo"):
    st.latex(r"N = 2^n")
    st.write(f"Con {bits} bits:")
    st.latex(fr"N = 2^{bits} = {niveles}\ \text{{niveles}}")
    st.write(
        f"El valor original ({luminancia:.3f}) se aproxima al nivel "
        f"{indice}, cuyo valor normalizado es {valor_cuantificado:.3f}."
    )
    st.latex(
        fr"E = Y_q - Y = {valor_cuantificado:.3f} - {luminancia:.3f}"
        fr" = {error:+.3f}"
    )

st.info(
    "Recuerda: los bits por muestra determinan cuántos niveles de luminancia "
    "podemos representar. No determinan cuántos píxeles tiene la imagen."
)

import streamlit as st

st.set_page_config(page_title="Calculadora de vídeo digital", page_icon="🎬", layout="wide")
st.title("Calculadora de vídeo digital")
st.caption("Bitrate · almacenamiento · submuestreo de crominancia · compresión")
st.info("Resultados teóricos. No se incluyen audio, cabeceras, metadatos ni sobrecargas de transporte.")

st.header("1. Parámetros de la señal")
c1, c2, c3 = st.columns(3)
with c1:
    preset = st.selectbox("Resolución", [
        "SD PAL (720 × 576)", "HD 720p (1280 × 720)",
        "Full HD (1920 × 1080)", "UHD 4K (3840 × 2160)", "Personalizada"
    ], index=2)
    dims = {
        "SD PAL (720 × 576)": (720, 576),
        "HD 720p (1280 × 720)": (1280, 720),
        "Full HD (1920 × 1080)": (1920, 1080),
        "UHD 4K (3840 × 2160)": (3840, 2160)
    }
    if preset == "Personalizada":
        h = st.number_input("Píxeles horizontales", 1, 20000, 1920)
        v = st.number_input("Píxeles verticales", 1, 20000, 1080)
    else:
        h, v = dims[preset]
        st.write(f"**Dimensiones:** {h} × {v}")
with c2:
    fps = st.selectbox("Frecuencia (fps)", [24, 25, 30, 50, 60], index=1)
    depth = st.selectbox("Bits por componente/muestra", [8, 10, 12, 16], index=0)
with c3:
    model = st.selectbox("Modelo de color", ["YCbCr", "RGB"])
    if model == "YCbCr":
        subs = st.selectbox("Submuestreo", ["4:4:4", "4:2:2", "4:2:0"], index=2)
        samples_per_pixel = {"4:4:4": 3, "4:2:2": 2, "4:2:0": 1.5}[subs]
        explanation = {
            "4:4:4": "3 muestras por píxel de media: Y, Cb y Cr a igual resolución.",
            "4:2:2": "2 muestras por píxel de media: 4 Y + 2 Cb + 2 Cr por cada 4 píxeles.",
            "4:2:0": "1,5 muestras por píxel de media: 4 Y + 1 Cb + 1 Cr por cada 4 píxeles."
        }[subs]
    else:
        subs = "No aplica"
        samples_per_pixel = 3
        explanation = "RGB almacena una muestra R, una G y una B por píxel."

bpp = samples_per_pixel * depth
pixels_frame = h * v
raw_rate = pixels_frame * fps * bpp
raw_bytes_second = raw_rate / 8
st.caption(explanation)

# ---------------------------------------------------------------------
# Visualización didáctica del submuestreo de crominancia
# ---------------------------------------------------------------------
def chroma_sampling_svg(mode):
    """Dibuja una matriz ilustrativa de 8 x 4 píxeles."""
    cols, rows = 8, 4
    cell_w, cell_h = 88, 76
    left, top = 18, 18
    width, height = left * 2 + cols * cell_w, top * 2 + rows * cell_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" aria-label="Matriz de 8 por 4 píxeles con muestras Y, Cb y Cr">'
    ]

    # Cada celda representa un píxel y conserva su muestra de luminancia Y.
    for row in range(rows):
        for col in range(cols):
            x = left + col * cell_w
            y = top + row * cell_h
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" '
                'fill="#f3f4f6" stroke="#64748b" stroke-width="1.5" />'
            )
            parts.append(
                f'<text x="{x + cell_w/2}" y="{y + 27}" text-anchor="middle" '
                'font-size="17" font-weight="bold" fill="#111827">Y</text>'
            )

    # La posición de los puntos es esquemática; la ubicación exacta depende
    # de la convención de siting de crominancia del sistema.
    if mode == "4:4:4":
        for row in range(rows):
            for col in range(cols):
                cx = left + col * cell_w + cell_w / 2
                cy = top + row * cell_h + 53
                for px, color in ((cx - 10, "#2563eb"), (cx + 10, "#dc6b19")):
                    parts.append(
                        f'<circle cx="{px}" cy="{cy}" r="8" fill="{color}" '
                        'stroke="white" stroke-width="1.5"/>'
                    )
    elif mode == "4:2:2":
        for row in range(rows):
            for pair in range(0, cols, 2):
                cx = left + (pair + 1) * cell_w
                cy = top + row * cell_h + 53
                for px, color in ((cx - 10, "#2563eb"), (cx + 10, "#dc6b19")):
                    parts.append(
                        f'<circle cx="{px}" cy="{cy}" r="8" fill="{color}" '
                        'stroke="white" stroke-width="1.5"/>'
                    )
    elif mode == "4:2:0":
        for row in range(0, rows, 2):
            for pair in range(0, cols, 2):
                cx = left + (pair + 1) * cell_w
                cy = top + (row + 1) * cell_h
                for px, color in ((cx - 10, "#2563eb"), (cx + 10, "#dc6b19")):
                    parts.append(
                        f'<circle cx="{px}" cy="{cy}" r="9" fill="{color}" '
                        'stroke="white" stroke-width="1.5"/>'
                    )

    parts.append("</svg>")
    return "".join(parts)


st.subheader("Visualización del submuestreo")
if model == "YCbCr":
    st.markdown(
        "Cada rectángulo representa **un píxel**. La letra **Y** aparece en todos "
        "porque la luminancia mantiene la resolución completa. Los puntos azules "
        "representan muestras **Cb** y los naranjas muestras **Cr**."
    )
    st.markdown(chroma_sampling_svg(subs), unsafe_allow_html=True)
    chroma_counts = {
        "4:4:4": "32 muestras Cb y 32 Cr: una pareja cromática por píxel.",
        "4:2:2": "16 muestras Cb y 16 Cr: una pareja cromática por cada dos píxeles horizontales.",
        "4:2:0": "8 muestras Cb y 8 Cr: una pareja cromática por cada bloque de 2 × 2 píxeles."
    }
    st.info(chroma_counts[subs])
    st.caption(
        "Esquema didáctico de 8 × 4 píxeles. La posición exacta de las muestras "
        "cromáticas puede variar según la convención de muestreo utilizada."
    )
else:
    st.info(
        "En RGB cada píxel tiene sus propias muestras R, G y B. "
        "La visualización de submuestreo YCbCr no se aplica a esta selección."
    )

def dec_bytes(n):
    units = [("B", 1), ("kB", 1e3), ("MB", 1e6), ("GB", 1e9), ("TB", 1e12)]
    unit, scale = units[0]
    for u, s in units:
        if n >= s:
            unit, scale = u, s
    return f"{n / scale:,.3f} {unit}".replace(",", "X").replace(".", ",").replace("X", ".")

def bin_bytes(n):
    units = [("B", 1), ("KiB", 1024), ("MiB", 1024**2), ("GiB", 1024**3), ("TiB", 1024**4)]
    unit, scale = units[0]
    for u, s in units:
        if n >= s:
            unit, scale = u, s
    return f"{n / scale:,.3f} {unit}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt(n, decimals=2):
    return f"{n:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")

st.header("2. Bitrate sin comprimir")
a, b, c, d = st.columns(4)
a.metric("Bits por píxel", f"{bpp:g} bpp")
b.metric("Bitrate", f"{fmt(raw_rate / 1e6, 3)} Mbit/s")
c.metric("Equivalente", f"{fmt(raw_rate / 1e9, 4)} Gbit/s")
d.metric("Caudal", dec_bytes(raw_bytes_second) + "/s")
with st.expander("Ver fórmula"):
    st.latex(r"R = H \times V \times fps \times bpp")
    st.write(f"{h} × {v} × {fps} × {bpp:g} = {fmt(raw_rate, 0)} bit/s")

st.divider()
st.header("3. Almacenamiento")
t1, t2, t3 = st.columns(3)
with t1:
    hours = st.number_input("Horas", 0, 9999, 1)
with t2:
    minutes = st.number_input("Minutos", 0, 59, 0)
with t3:
    seconds = st.number_input("Segundos", 0, 59, 0)
duration = hours * 3600 + minutes * 60 + seconds
raw_size = raw_bytes_second * duration
if duration:
    x, y, z = st.columns(3)
    x.metric("Tamaño decimal", dec_bytes(raw_size))
    y.metric("Tamaño binario", bin_bytes(raw_size))
    z.metric("Duración", f"{hours:02d}:{minutes:02d}:{seconds:02d}")
else:
    st.warning("Introduce una duración mayor que cero.")

st.divider()
st.header("4. Simulación matemática de compresión")
st.warning("Se aplica un factor matemático. No se ejecuta H.264, H.265, AV1 ni otro códec real; tampoco se predice la calidad visual.")
factor = st.number_input("Factor de compresión (por ejemplo, 50 significa 50:1)", 1.0, 10000.0, 50.0, 1.0)
compressed_rate = raw_rate / factor
compressed_size = raw_size / factor
p, q, r = st.columns(3)
p.metric("Bitrate resultante", f"{fmt(compressed_rate / 1e6, 3)} Mbit/s")
q.metric("Tamaño resultante", dec_bytes(compressed_size) if duration else "—")
r.metric("Reducción", f"{fmt((1 - 1 / factor) * 100, 2)} %")
with st.expander("Ver cálculo"):
    st.latex(r"R_c = \frac{R_{original}}{F_c}")
    st.write(f"{fmt(raw_rate, 0)} / {factor:g} = {fmt(compressed_rate, 0)} bit/s")

st.divider()
st.header("5. ¿Qué factor necesito para que quepa en un soporte?")
capacity_gb = st.number_input("Capacidad disponible (GB decimales)", 0.001, 100000.0, 4.7, 0.1)
if duration:
    capacity = capacity_gb * 1e9
    needed = raw_size / capacity
    if needed <= 1:
        st.success(f"El vídeo sin comprimir ya cabe: ocupa {dec_bytes(raw_size)}.")
    else:
        st.write(f"Se necesita como mínimo un factor teórico de **{needed:.2f}:1**.")
        st.caption("Conviene dejar margen para audio, contenedor, metadatos y otros datos del archivo.")

st.caption("MB y GB son unidades decimales. MiB y GiB son unidades binarias. El cálculo de YCbCr supone muestreo uniforme y empaquetado ideal, sin sobrecargas.")

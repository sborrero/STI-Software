import io
import numpy as np
import streamlit as st
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw

st.set_page_config(page_title="Laboratorio de televisión STI", page_icon="📺", layout="wide")
st.title("📺 Laboratorio de televisión STI")
st.caption("Versión 0.6 · Luminancia, crominancia, barrido automático y análisis frecuencial")
st.info("Modelo didáctico de vídeo. La pestaña frecuencial es conceptual: no reproduce una norma de televisión ni la codificación PAL.")


def test_image():
    w, h = 700, 420
    im = Image.new("RGB", (w, h), (20, 20, 20))
    d = ImageDraw.Draw(im)
    bars = [(255,255,255),(255,255,0),(0,255,255),(0,255,0),(255,0,255),(255,0,0),(0,0,255)]
    for i, color in enumerate(bars):
        x0, x1 = i*w//len(bars), (i+1)*w//len(bars)
        d.rectangle((x0, 0, x1, 245), fill=color)
    for i in range(14):
        level = int(255*i/13)
        d.rectangle((i*w//14,260,(i+1)*w//14,335), fill=(level,level,level))
    patches = [(0,0,0),(32,32,32),(128,128,128),(255,255,255),(255,128,0),(0,128,255),(128,0,128)]
    for i, color in enumerate(patches):
        d.rectangle((i*w//len(patches),350,(i+1)*w//len(patches),h), fill=color)
    return im


def ycbcr_bt601(rgb):
    a = rgb.astype(np.float32)
    r, g, b = a[...,0], a[...,1], a[...,2]
    y = 0.299*r + 0.587*g + 0.114*b
    cb = 128 - 0.168736*r - 0.331264*g + 0.5*b
    cr = 128 + 0.5*r - 0.418688*g - 0.081312*b
    return y, cb, cr

with st.sidebar:
    st.header("Imagen de trabajo")
    upload = st.file_uploader("Carga una imagen JPG o PNG", type=["jpg","jpeg","png"])
    if upload:
        try:
            original = Image.open(io.BytesIO(upload.getvalue())).convert("RGB")
        except Exception:
            st.error("No se pudo abrir la imagen.")
            original = test_image()
    else:
        original = test_image()
        st.caption("Se utiliza una carta de ajuste de prueba.")

rgb = np.asarray(original, dtype=np.uint8)
h, w, _ = rgb.shape
Y, Cb, Cr = ycbcr_bt601(rgb)

# Pestañas
t1, t2, t3, t4, t5 = st.tabs([
    "1 · Luminancia", "2 · Crominancia", "3 · Barrido P/I", "4 · Señal de vídeo", "5 · Frecuencias Y/C"
])

with t1:
    st.header("Luminancia: brillo y detalle")
    st.write("La luminancia representa la información de brillo. Usamos la combinación clásica BT.601:")
    st.latex(r"Y=0{,}299R+0{,}587G+0{,}114B")
    a, b = st.columns(2)
    a.image(original, caption="Imagen RGB original", width="stretch")
    b.image(np.clip(Y,0,255).astype(np.uint8), caption="Componente Y (escala de grises)", width="stretch")
    c, d = st.columns(2)
    brillo = c.slider("Desplazamiento de brillo", -100, 100, 0, 5)
    contraste = d.slider("Contraste", 0.0, 2.0, 1.0, 0.05)
    mod = np.clip((Y-127.5)*contraste+127.5+brillo,0,255).astype(np.uint8)
    st.image(mod, caption="Luminancia modificada", width="stretch")
    fig, ax = plt.subplots()
    ax.hist(Y.ravel(), bins=32, range=(0,255))
    ax.set(xlabel="Nivel Y", ylabel="Número de píxeles", title="Histograma de luminancia", xlim=(0,255))
    st.pyplot(fig); plt.close(fig)
    st.write(f"Luminancia media: **{np.mean(Y):.1f}/255** · Mínima: **{np.min(Y):.1f}** · Máxima: **{np.max(Y):.1f}**")

with t2:
    st.header("Crominancia: información de color")
    st.write("Cb y Cr representan diferencias de color respecto a la luminancia. Se visualizan centradas en gris medio.")
    st.latex(r"Cb=128-0{,}168736R-0{,}331264G+0{,}5B")
    st.latex(r"Cr=128+0{,}5R-0{,}418688G-0{,}081312B")
    c1,c2,c3 = st.columns(3)
    c1.image(np.clip(Y,0,255).astype(np.uint8), caption="Y · Luminancia", width="stretch")
    c2.image(np.clip(Cb,0,255).astype(np.uint8), caption="Cb · Diferencia azul", width="stretch")
    c3.image(np.clip(Cr,0,255).astype(np.uint8), caption="Cr · Diferencia roja", width="stretch")
    sat = st.slider("Factor de crominancia", 0.0, 1.5, 1.0, 0.05)
    cb, cr = (Cb-128)*sat, (Cr-128)*sat
    rr = Y + 1.402*cr
    gg = Y - 0.344136*cb - 0.714136*cr
    bb = Y + 1.772*cb
    recon = np.clip(np.stack([rr,gg,bb],axis=-1),0,255).astype(np.uint8)
    st.image(recon, caption="Imagen reconstruida", width="stretch")
    if sat == 0: st.success("Crominancia cero: queda la luminancia en escala de grises.")
    elif sat < 1: st.info("Se reduce la información de color, mientras se conserva buena parte del detalle.")
    elif sat > 1: st.warning("Se aumenta la saturación del color.")
    st.caption("Modelo digital YCbCr BT.601 simplificado; no es una simulación de PAL analógico.")

with t3:
    st.header("Barrido: exploración progresiva y entrelazada")
    st.write("En progresivo se recorren todas las líneas consecutivamente. En entrelazado se exploran primero las impares, se conservan y después se completa la imagen con las pares. Al terminar el cuadro, se borra y comienza una nueva exploración.")
    n = st.slider("Número de líneas de la imagen simulada", 10, 300, 50, 10, key="scan_n")
    mode = st.radio("Tipo de barrido", ["Progresivo", "Entrelazado"], horizontal=True, key="scan_mode")
    speed = st.select_slider("Velocidad", options=[0.08,0.15,0.3,0.5,0.8], value=0.3,
                             format_func=lambda x: {0.08:"Muy rápida",0.15:"Rápida",0.3:"Normal",0.5:"Lenta",0.8:"Muy lenta"}[x])
    auto_scan = st.toggle("Reproducción automática", value=False, key="auto_scan")
    scan_w = min(720, max(180, int(w*n/h)))
    scan_arr = np.asarray(original.resize((scan_w,n), Image.Resampling.BILINEAR)).copy()

    # Estado: fase 1 = barrido completo/progresivo; fases 1 y 2 = campos impar y par.
    if st.session_state.get("scan_mode_prev") != mode or st.session_state.get("scan_n_prev") != n:
        st.session_state.scan_phase = 1
        st.session_state.scan_pos = 1
        st.session_state.scan_mode_prev = mode
        st.session_state.scan_n_prev = n

    if mode == "Progresivo":
        rows = np.arange(n)
        phase_total = 1
        phase_label = "Cuadro progresivo"
    else:
        # Índices 0,2,4... corresponden a líneas visibles 1,3,5... (impares).
        rows = np.arange(0,n,2) if st.session_state.scan_phase == 1 else np.arange(1,n,2)
        phase_total = 2
        phase_label = "Campo 1 · líneas impares" if st.session_state.scan_phase == 1 else "Campo 2 · líneas pares"
    total = len(rows)
    st.session_state.scan_pos = min(max(1, st.session_state.scan_pos), total)

    @st.fragment(run_every=speed if auto_scan else None)
    def scan_animation():
        def advance_one_step():
            if mode == "Progresivo":
                if st.session_state.scan_pos >= total:
                    st.session_state.scan_pos = 1  # nuevo cuadro: vuelve a empezar desde imagen borrada
                else:
                    st.session_state.scan_pos += 1
            else:
                if st.session_state.scan_pos < total:
                    st.session_state.scan_pos += 1
                elif st.session_state.scan_phase == 1:
                    st.session_state.scan_phase = 2
                    st.session_state.scan_pos = 1
                else:
                    # Fin del campo par: el siguiente paso inicia un cuadro nuevo,
                    # borrando visualmente el anterior y comenzando por las impares.
                    st.session_state.scan_phase = 1
                    st.session_state.scan_pos = 1

        if auto_scan:
            advance_one_step()
        cprev, cslider, cnext = st.columns([1,5,1])
        if cprev.button("◀ Anterior", key="scan_prev"):
            if st.session_state.scan_pos > 1:
                st.session_state.scan_pos -= 1
            elif mode == "Entrelazado" and st.session_state.scan_phase == 2:
                st.session_state.scan_phase = 1
                st.session_state.scan_pos = len(np.arange(0,n,2))
            else:
                st.session_state.scan_pos = 1
        if cnext.button("Siguiente ▶", key="scan_next"):
            advance_one_step()

        # Recalcular filas por si se acaba de cambiar de campo con los botones.
        if mode == "Entrelazado":
            rows_now = np.arange(0,n,2) if st.session_state.scan_phase == 1 else np.arange(1,n,2)
            label_now = "Campo 1 · líneas impares" if st.session_state.scan_phase == 1 else "Campo 2 · líneas pares"
        else:
            rows_now = np.arange(n)
            label_now = "Cuadro progresivo"
        total_now = len(rows_now)
        st.session_state.scan_pos = min(max(1, st.session_state.scan_pos), total_now)
        pos = cslider.slider("Avance dentro del barrido", 1, total_now, key="scan_pos")

        # Al empezar el campo impar se muestra una pantalla borrada.
        # Al empezar el campo par se mantienen todas las impares ya exploradas.
        visible = (scan_arr*0.10).astype(np.uint8)
        if mode == "Entrelazado" and st.session_state.scan_phase == 2:
            odd_rows = np.arange(0,n,2)
            visible[odd_rows,:,:] = scan_arr[odd_rows,:,:]
        visible[rows_now[:pos-1],:,:] = scan_arr[rows_now[:pos-1],:,:]
        current = int(rows_now[pos-1])
        visible[current,:,:] = [255,35,35]
        st.image(visible, caption=f"{label_now}: línea visible {current+1} de {n}", width="stretch")
        st.progress(pos/total_now, text=f"Líneas recorridas en esta fase: {pos}/{total_now}")
        a,b,c = st.columns(3)
        a.metric("Completadas en fase", pos-1)
        b.metric("Línea actual", current+1)
        c.metric("Pendientes", total_now-pos)
        if mode == "Progresivo":
            st.info("Se recorren todas las líneas: 1, 2, 3, 4… Al terminar, el cuadro se borra y comienza de nuevo.")
        elif st.session_state.scan_phase == 1:
            st.info("Campo 1: se barren las líneas impares. Al terminar, se conservan y comienza el barrido de las pares.")
        else:
            st.info("Campo 2: se barren las líneas pares mientras permanecen visibles las impares. Al terminar se completa el cuadro; el siguiente ciclo lo borra y vuelve a empezar por las impares.")
    scan_animation()
    st.caption("Modelo didáctico de dos campos: impares → pares → borrado del cuadro → nuevas impares. No representa el intervalo temporal real ni las temporizaciones de una norma de televisión.")
    st.subheader("Efecto de reducir la resolución vertical")
    low = st.slider("Número de líneas para reconstruir la imagen", 10, 300, 50, 10, key="low_lines")
    low_im = original.resize((max(80,int(w*low/h)),low), Image.Resampling.NEAREST)
    st.image(low_im.resize((w,h),Image.Resampling.NEAREST), caption=f"Imagen reconstruida con {low} líneas", width="stretch")

with t4:
    st.header("Señal de vídeo: de la línea de imagen a la forma de onda")
    st.write("La gráfica corresponde a la luminancia de la línea horizontal seleccionada, precedida por sincronismo y borrado simplificados.")
    speed_sig = st.select_slider("Velocidad de la señal", options=[0.08,0.15,0.3,0.5,0.8], value=0.3,
                                 format_func=lambda x: {0.08:"Muy rápida",0.15:"Rápida",0.3:"Normal",0.5:"Lenta",0.8:"Muy lenta"}[x], key="signal_speed")
    auto_sig = st.toggle("Exploración automática de la señal", value=False, key="signal_auto")
    if "signal_line" not in st.session_state: st.session_state.signal_line = max(1,h//2)

    @st.fragment(run_every=speed_sig if auto_sig else None)
    def active_video_line():
        if auto_sig:
            st.session_state.signal_line = 1 if st.session_state.signal_line >= h else st.session_state.signal_line+1
        cprev,cslider,cnext = st.columns([1,5,1])
        if cprev.button("◀ Anterior", key="sig_prev"):
            st.session_state.signal_line = max(1,st.session_state.signal_line-1)
        if cnext.button("Siguiente ▶", key="sig_next"):
            st.session_state.signal_line = min(h,st.session_state.signal_line+1)
        line_no = cslider.slider("Línea explorada",1,h,key="signal_line")
        marked = original.copy(); ImageDraw.Draw(marked).line((0,line_no-1,w-1,line_no-1),fill=(255,0,0),width=max(1,h//180))
        left,right = st.columns([1,1.25])
        left.image(marked,caption=f"Línea {line_no} resaltada",width="stretch")
        line_y = Y[line_no-1,:]
        sync_n=max(16,int(w*0.07)); porch_n=max(10,int(w*0.05))
        sync_level,blank_level=0.02,0.30
        active=blank_level+(1.0-blank_level)*(line_y/255.0)
        wave=np.concatenate([np.full(sync_n,sync_level),np.full(porch_n,blank_level),active,np.full(porch_n,blank_level)])
        x=np.arange(len(wave))
        fig,ax=plt.subplots(figsize=(9,3.4)); ax.plot(x,wave,linewidth=1.35)
        ax.axvspan(0,sync_n,alpha=.16,label="Sincronismo horizontal")
        ax.axvspan(sync_n,sync_n+porch_n,alpha=.12,label="Borrado / pórtico")
        ax.axvspan(sync_n+porch_n,sync_n+porch_n+w,alpha=.08,label="Vídeo activo")
        ax.axvspan(sync_n+porch_n+w,len(wave),alpha=.12,label="Borrado posterior")
        ax.set(xlabel="Recorrido horizontal (muestras)",ylabel="Nivel normalizado",ylim=(-.05,1.08),title=f"Señal de luminancia de la línea {line_no}")
        ax.set_yticks([sync_level,blank_level,1.0],["Sincronismo","Negro","Blanco"]); ax.grid(True,alpha=.22); ax.legend(loc="upper right",fontsize=7,ncol=2)
        right.pyplot(fig); plt.close(fig)
        st.progress(line_no/h,text=f"Línea {line_no}/{h}")
        st.caption("La forma de onda muestra Y (luminancia). Los colores distintos pueden producir niveles Y distintos, pero aquí no se representa todavía la crominancia.")
    active_video_line()
    st.warning("Modelo conceptual: niveles normalizados y tiempos no normalizados. No representa una norma de televisión ni PAL.")

with t5:
    st.header("Componentes de frecuencia: luminancia y crominancia")
    st.write("Observa cómo la crominancia puede modularse sobre una portadora situada en una zona de frecuencias distinta de la mayor parte de la información de luminancia.")
    st.warning("Modelo conceptual en frecuencia espacial. No representa PAL, NTSC ni una señal de emisión real.")
    line_no = st.slider("Línea de imagen para construir la señal", 0, h-1, h//2, key="freq_line")
    carrier = st.slider("Frecuencia central ilustrativa de crominancia (ciclos/píxel)",0.15,0.45,0.30,0.01)
    chroma_gain = st.slider("Amplitud de crominancia",0.0,0.8,0.35,0.05)
    x = np.arange(w, dtype=float)
    y_signal = Y[line_no].astype(float)/255.0
    cb_line = (Cb[line_no].astype(float)-128)/127.5
    cr_line = (Cr[line_no].astype(float)-128)/127.5
    envelope = np.clip(np.sqrt(cb_line**2 + cr_line**2),0,1)
    phase = np.arctan2(cr_line,cb_line)
    chroma = chroma_gain*envelope*np.cos(2*np.pi*carrier*x + phase)
    composite = y_signal + chroma

    def spectrum(sig):
        win=np.hanning(len(sig))
        spec=np.abs(np.fft.rfft((sig-np.mean(sig))*win))
        freq=np.fft.rfftfreq(len(sig),d=1.0)
        return freq,spec
    fy,sy=spectrum(y_signal); fc,sc=spectrum(chroma); fm,sm=spectrum(composite)
    norm=max(float(sy.max()),float(sc.max()),float(sm.max()),1e-12)
    c1,c2,c3=st.columns(3)
    c1.metric("Línea seleccionada",line_no+1)
    c2.metric("Portadora ilustrativa",f"{carrier:.2f} ciclos/píxel")
    c3.metric("Amplitud C",f"{chroma_gain:.2f}")
    fig,ax=plt.subplots(figsize=(10,4))
    ax.plot(fy,sy/norm,label="Y · luminancia",linewidth=1.8)
    ax.plot(fc,sc/norm,label="C · crominancia modulada",linewidth=1.5)
    ax.plot(fm,sm/norm,label="Y + C · combinación",linewidth=1.5,alpha=.9)
    ax.axvline(carrier,color="black",linestyle="--",alpha=.45,label="Frecuencia portadora")
    ax.set(xlabel="Frecuencia espacial (ciclos/píxel)",ylabel="Amplitud relativa común",title="Espectro de las componentes a lo largo de una línea")
    ax.set_xlim(0,0.5); ax.set_ylim(bottom=0); ax.grid(True,alpha=.22); ax.legend()
    st.pyplot(fig); plt.close(fig)

    st.subheader("Señales en el dominio espacial (recorrido de izquierda a derecha)")
    st.caption("Las tres gráficas comparten el mismo eje horizontal para distinguir cada componente.")
    fig2,axs=plt.subplots(3,1,figsize=(10,7),sharex=True)
    axs[0].step(x,y_signal,where="mid",label="Y · luminancia",linewidth=1.7)
    axs[0].set_ylabel("Y (0–1)"); axs[0].set_ylim(-0.05,1.05); axs[0].legend(loc="upper right"); axs[0].grid(True,alpha=.22)
    axs[1].plot(x,chroma,label="C modulada",linewidth=1.0)
    axs[1].set_ylabel("C"); axs[1].legend(loc="upper right"); axs[1].grid(True,alpha=.22)
    axs[2].plot(x,composite,label="Y + C",linewidth=1.1)
    axs[2].set_ylabel("Y + C"); axs[2].set_xlabel("Posición horizontal (píxel)"); axs[2].legend(loc="upper right"); axs[2].grid(True,alpha=.22)
    fig2.suptitle("Señales en el dominio espacial: componentes y suma")
    fig2.tight_layout()
    st.pyplot(fig2); plt.close(fig2)
    st.markdown("**Qué debe observar el alumno**")
    st.markdown("- Y varía entre negro (0) y blanco (1).\\n- C es una oscilación de alta frecuencia cuya amplitud depende de la información de color.\\n- Y + C es la suma de ambas componentes. Si sus bandas están suficientemente separadas, pueden recuperarse mediante filtrado.")
    st.caption("El eje es frecuencia espacial a lo largo de una línea de imagen, no MHz ni frecuencia temporal de una señal de antena. La portadora se elige para visualizar el concepto y no corresponde a una norma concreta.")

st.divider()
st.subheader("Reto rápido")
q=st.selectbox("Si reducimos el factor de crominancia a cero, ¿qué ocurre?",["Elige una respuesta","Desaparece la imagen completa","La imagen queda en escala de grises","Aumenta la resolución vertical","Desaparece el sincronismo horizontal"])
if q=="La imagen queda en escala de grises": st.success("¡Correcto! Se conserva Y y se elimina la información de color.")
elif q!="Elige una respuesta": st.error("No es correcto. Prueba a poner el factor de crominancia a cero y observa el resultado.")

# Digitalización de señales de vídeo

Material didáctico del módulo de **Sistemas de Telecomunicaciones e Informáticos (STI)**. Este directorio reúne los apuntes y simuladores interactivos para estudiar la digitalización de imágenes y señales de vídeo.

## Material vigente

| Archivo | Descripción |
|---|---|
| [Digitalizacion del vídeo_v1_2.pdf](Digitalizacion%20del%20v%C3%ADdeo_v1_2.pdf) | Versión vigente de los apuntes. Incluye los fundamentos de digitalización, cuantificación, bitrate y representación del color mediante RGB y YCbCr, con submuestreo 4:4:4, 4:2:2 y 4:2:0. |
| [ejemplo_6_3_bits_muestra_video.py](ejemplo_6_3_bits_muestra_video.py) | Simulador visual de cuantificación de la luminancia de un píxel. |
| [calculadora_video_bitrate.py](calculadora_video_bitrate.py) | Calculadora interactiva de bitrate, almacenamiento, submuestreo de crominancia y compresión matemática. |

## Contenidos de los apuntes

- Formación de la imagen digital y concepto de píxel.
- Resolución y muestreo espacial.
- Muestreo temporal, fotogramas y frecuencia de imagen.
- Cuantificación, niveles y bits por muestra.
- Profundidad de color.
- Codificación binaria y cálculo de bitrate.
- Almacenamiento de vídeo sin comprimir.
- Modelos de color RGB y YCbCr.
- Submuestreo de crominancia 4:4:4, 4:2:2 y 4:2:0.

## Simuladores

### 1. Cuantificación de la luminancia de un píxel

Archivo: `ejemplo_6_3_bits_muestra_video.py`

Permite seleccionar los bits por muestra, modificar la luminancia original y observar los niveles de gris disponibles, el valor cuantificado y el error de cuantificación.

### 2. Calculadora de vídeo digital

Archivo: `calculadora_video_bitrate.py`

Permite configurar:

- Resolución de imagen y frecuencia de fotogramas.
- Modelo de color RGB o YCbCr.
- Submuestreo YCbCr 4:4:4, 4:2:2 o 4:2:0.
- Profundidad de 8, 10, 12 o 16 bits por componente/muestra.
- Duración del vídeo para calcular su almacenamiento.
- Factor matemático de compresión y capacidad del soporte de destino.

**Nota:** la compresión de esta calculadora es una simulación matemática mediante un factor. No ejecuta códecs reales como H.264, H.265 o AV1 ni estima la calidad visual resultante. Los cálculos de bitrate y almacenamiento son teóricos y no incluyen audio, cabeceras, metadatos ni sobrecargas de transporte.

## Instalación y ejecución

Se necesita Python. Instala las dependencias:

```bash
pip install streamlit numpy
```

Ejecuta el simulador de cuantificación:

```bash
streamlit run ejemplo_6_3_bits_muestra_video.py
```

Ejecuta la calculadora:

```bash
streamlit run calculadora_video_bitrate.py
```

## Organización y versiones

Se mantiene en este directorio una única versión vigente de los apuntes: `Digitalizacion del vídeo_v1_2.pdf`. Las versiones anteriores se retiran del directorio para evitar confusiones.

---

**Material didáctico de STI — Digitalización de señales de vídeo**

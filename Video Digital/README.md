# Digitalización de señales de vídeo

Este directorio contiene los apuntes y los programas de simulación utilizados para estudiar los fundamentos de la digitalización de señales de vídeo en el módulo de **Sistemas de Telecomunicaciones e Informáticos (STI)**.

El material combina explicaciones teóricas, ejemplos numéricos y herramientas interactivas desarrolladas en Python para facilitar la comprensión de los distintos procesos que intervienen en la digitalización de una imagen y una señal de vídeo.

## Contenido del directorio

| Archivo | Descripción |
|---|---|
| `Digitalizacion del vídeo_v1.pdf` | Primera versión de los apuntes sobre digitalización de señales de vídeo. |
| `ejemplo_6_3_bits_muestra_video.py` | Simulador interactivo de cuantificación de la luminancia de un píxel. |
 
## Contenidos de los apuntes

La primera versión aborda los siguientes conceptos:

1. **De la imagen real a la imagen digital**
   - Formación de una imagen.
   - Concepto de píxel.
   - Resolución espacial.

2. **Muestreo espacial**
   - Representación mediante una matriz de píxeles.
   - Relación entre resolución y cantidad de información.
   - Submuestreo y aliasing espacial.

3. **Muestreo temporal**
   - Fotogramas y frecuencia de imagen (fps).
   - Relación entre frecuencia y duración de cada fotograma.

4. **Cantidad de información de un vídeo**
   - Cálculo de muestras espaciales por segundo.

5. **Cuantificación de la imagen digital**
   - Niveles de cuantificación.
   - Relación entre bits por muestra y número de niveles.
   - Cuantificación de una escala de grises.
   - Error de cuantificación.
   - Profundidad de color RGB.

## Simuladores

### Cuantificación de la luminancia de un píxel

Archivo: `ejemplo_6_3_bits_muestra_video.py`

Aplicación interactiva desarrollada con Streamlit que permite:

- Seleccionar el número de bits por muestra.
- Observar el número de niveles de cuantificación disponibles.
- Modificar el valor original de luminancia.
- Visualizar el nivel de gris asignado.
- Calcular el error de cuantificación.

El objetivo es mostrar de forma visual cómo influye la resolución en bits en la representación de los niveles de luminancia.

### Ejecución

Se necesita Python y las bibliotecas Streamlit y NumPy.

Instalación de dependencias:

```bash
pip install streamlit numpy
```

Ejecución del simulador:

```bash
streamlit run ejemplo_6_3_bits_muestra_video.py
```

## Próximos contenidos

Los apuntes se completarán progresivamente incorporando nuevos apartados:

- Codificación binaria de las muestras.
- Cálculo del bitrate de vídeo sin comprimir.
- Influencia de la resolución, la frecuencia de fotogramas y la profundidad de color en el volumen de información.
- Compresión de vídeo.
- Conceptos fundamentales de códecs y formatos de vídeo.

Se añadirán nuevos ejemplos y simuladores conforme se desarrollen estos contenidos.

---

**Material didáctico de STI — Digitalización de señales de vídeo**


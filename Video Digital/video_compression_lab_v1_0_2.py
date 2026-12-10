# -*- coding: utf-8 -*-
from pathlib import Path
import io
import os
import re
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog
import cv2
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw

VERSION = "1.0.1"
st.set_page_config(page_title="Video Compression Lab STI", page_icon="🎞️", layout="wide")
st.title("Video Compression Lab STI")
st.caption(f"Versión {VERSION} · Laboratorio didáctico y comparación real de códecs")
st.info("Las pestañas didácticas se complementan con codificación real mediante FFmpeg. La disponibilidad de cada códec depende de los codificadores instalados.")

def choose_video_file():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    name = filedialog.askopenfilename(
        title="Seleccionar vídeo",
        filetypes=[("Vídeos", "*.mp4 *.mov *.mkv *.avi *.webm *.mpeg *.mpg *.ts *.m4v"),
                   ("Todos los archivos", "*.*")]
    )
    root.destroy()
    return name

def block_matching(frame_a, frame_b, block_size=16, radius=8, max_width=960):
    h0, w0 = frame_a.shape[:2]
    scale = min(1.0, max_width / float(w0))
    if scale < 1:
        size = (int(round(w0 * scale)), int(round(h0 * scale)))
        a = cv2.resize(frame_a, size, interpolation=cv2.INTER_AREA)
        b = cv2.resize(frame_b, size, interpolation=cv2.INTER_AREA)
    else:
        a, b = frame_a.copy(), frame_b.copy()

    ga = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    gb = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY)
    h, w = ga.shape
    bs, rad = int(block_size), int(radius)
    padded = cv2.copyMakeBorder(ga, rad, rad, rad, rad, cv2.BORDER_REPLICATE)
    predicted = np.zeros_like(b)
    vectors = []
    residual_values = []

    for y in range(0, h - bs + 1, bs):
        for x in range(0, w - bs + 1, bs):
            template = gb[y:y+bs, x:x+bs]
            search = padded[y:y+bs+2*rad, x:x+bs+2*rad]
            _, _, min_loc, _ = cv2.minMaxLoc(
                cv2.matchTemplate(search, template, cv2.TM_SQDIFF_NORMED)
            )
            px = max(0, min(w-bs, x-rad+min_loc[0]))
            py = max(0, min(h-bs, y-rad+min_loc[1]))
            matched = a[py:py+bs, px:px+bs]
            current = b[y:y+bs, x:x+bs]
            predicted[y:y+bs, x:x+bs] = matched
            err = cv2.absdiff(cv2.cvtColor(current, cv2.COLOR_RGB2GRAY),
                              cv2.cvtColor(matched, cv2.COLOR_RGB2GRAY))
            residual_values.append(float(np.mean(err)))
            vectors.append((x, y, x-px, y-py))

    arrows = b.copy()
    for x, y, dx, dy in vectors:
        if dx or dy:
            start = (x-dx+bs//2, y-dy+bs//2)
            end = (x+bs//2, y+bs//2)
            cv2.arrowedLine(arrows, start, end, (255, 40, 40), 1, tipLength=0.25)

    residual = cv2.absdiff(b, predicted)
    mean_motion = float(np.mean([np.hypot(v[2], v[3]) for v in vectors])) if vectors else 0.0
    return {
        "arrows": arrows, "predicted": predicted, "residual": residual,
        "blocks": len(vectors), "mean_motion": mean_motion,
        "mean_residual": float(np.mean(cv2.cvtColor(residual, cv2.COLOR_RGB2GRAY))),
        "nonzero": sum(1 for v in vectors if v[2] or v[3]),
        "size": (w, h), "scale": scale
    }



def build_p_frame(reference, current, block_size=16, radius=12, quant_step=1, max_width=960):
    """
    Demostración didáctica de una imagen P:
    1) predice cada bloque de B buscando una zona en A;
    2) calcula residual con signo B - predicción;
    3) cuantifica el residual de forma simplificada;
    4) reconstruye predicción + residual cuantificado.
    """
    h0, w0 = reference.shape[:2]
    scale = min(1.0, max_width / float(w0))
    if scale < 1.0:
        size = (int(round(w0 * scale)), int(round(h0 * scale)))
        a = cv2.resize(reference, size, interpolation=cv2.INTER_AREA)
        b = cv2.resize(current, size, interpolation=cv2.INTER_AREA)
    else:
        a, b = reference.copy(), current.copy()

    ga = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    gb = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY)
    h, w = ga.shape
    bs, rad = int(block_size), int(radius)

    prediction = np.zeros_like(b)
    vector_view = b.copy()
    vectors = []
    residual_blocks = []

    for y in range(0, h, bs):
        for x in range(0, w, bs):
            bh = min(bs, h-y)
            bw = min(bs, w-x)
            template = gb[y:y+bh, x:x+bw]

            # Search window in reference A, clipped at image borders.
            sx0, sy0 = max(0, x-rad), max(0, y-rad)
            sx1, sy1 = min(w, x+bw+rad), min(h, y+bh+rad)
            search = ga[sy0:sy1, sx0:sx1]

            if search.shape[0] < bh or search.shape[1] < bw:
                px, py, score = x, y, 1.0
            else:
                match = cv2.matchTemplate(search, template, cv2.TM_SQDIFF_NORMED)
                score, _, loc, _ = cv2.minMaxLoc(match)
                px, py = sx0 + loc[0], sy0 + loc[1]

            prediction[y:y+bh, x:x+bw] = a[py:py+bh, px:px+bw]
            dx, dy = x-px, y-py
            vectors.append((x, y, dx, dy, float(score)))
            if dx or dy:
                cv2.arrowedLine(vector_view,
                                (int(px+bw//2), int(py+bh//2)),
                                (int(x+bw//2), int(y+bh//2)),
                                (255, 40, 40), 1, tipLength=0.25)

    # Signed residual: preserve sign so prediction + residual reconstructs B.
    residual = b.astype(np.int16) - prediction.astype(np.int16)
    step = max(1, int(quant_step))
    quantized = np.clip(np.round(residual / step) * step, -255, 255).astype(np.int16)
    reconstructed = np.clip(prediction.astype(np.int16) + quantized, 0, 255).astype(np.uint8)
    error = cv2.absdiff(b, reconstructed)
    residual_vis = np.clip(np.abs(residual).astype(np.uint16) * 3, 0, 255).astype(np.uint8)

    mse = float(np.mean((b.astype(np.float32)-reconstructed.astype(np.float32))**2))
    psnr = float("inf") if mse == 0 else 10.0 * np.log10((255.0**2)/mse)
    motion_mean = float(np.mean([np.hypot(v[2], v[3]) for v in vectors])) if vectors else 0.0

    return {
        "reference": a, "current": b, "prediction": prediction,
        "vectors": vector_view, "residual": residual_vis,
        "quantized_residual": quantized, "reconstructed": reconstructed,
        "error": error, "motion_mean": motion_mean,
        "residual_mean": float(np.mean(np.abs(residual))),
        "psnr": psnr, "mse": mse, "blocks": len(vectors),
        "size": (w, h), "scale": scale, "quant_step": step
    }


def track_one_block(frames, start_x, start_y, block_size=16, radius=12,
                    delay_ms=350, start_frame=0):
    """Sigue un bloque desde el fotograma indicado y dibuja su vector de desplazamiento."""
    start_frame = max(0, min(int(start_frame), len(frames) - 1))
    selected_frames = frames[start_frame:]
    original_w = selected_frames[0].shape[1]
    scale = min(1.0, 960 / float(original_w))
    work_w = int(round(selected_frames[0].shape[1] * scale))
    work_h = int(round(selected_frames[0].shape[0] * scale))
    resized = [
        cv2.resize(f, (work_w, work_h), interpolation=cv2.INTER_AREA)
        if scale < 1 else f.copy()
        for f in selected_frames
    ]
    gray = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in resized]
    bs, rad = int(block_size), int(radius)
    x = max(0, min(int(start_x), work_w - bs))
    y = max(0, min(int(start_y), work_h - bs))
    positions, scores, animation, vectors = [], [], [], []

    for i, frame in enumerate(resized):
        positions.append((x, y))
        canvas = frame.copy()

        # Draw the motion vector from the previous block centre to the current one.
        if i > 0:
            prev_x, prev_y = positions[i-1]
            prev_c = (prev_x + bs//2, prev_y + bs//2)
            curr_c = (x + bs//2, y + bs//2)
            dx, dy = x - prev_x, y - prev_y
            vectors.append((dx, dy))
            # Draw a fixed-length, high-contrast arrow so even small movements are visible.
            # The arrow indicates direction; dx/dy printed below retain the real pixel displacement.
            vx, vy = dx * scale, dy * scale
            magnitude = float(np.hypot(vx, vy))
            if magnitude > 0:
                display_length = 110.0
                end_x = int(round(prev_c[0] + (vx / magnitude) * display_length))
                end_y = int(round(prev_c[1] + (vy / magnitude) * display_length))
                end_x = max(5, min(work_w-6, end_x))
                end_y = max(5, min(work_h-6, end_y))
                cv2.arrowedLine(canvas, prev_c, (end_x, end_y), (0, 0, 0), 11,
                                tipLength=0.30, line_type=cv2.LINE_AA)
                cv2.arrowedLine(canvas, prev_c, (end_x, end_y), (0, 255, 255), 6,
                                tipLength=0.30, line_type=cv2.LINE_AA)
            vector_label = f"Movimiento real: dx={dx:+d}, dy={dy:+d} px"
            cv2.putText(canvas, vector_label, (12, 52), cv2.FONT_HERSHEY_SIMPLEX,
                        .55, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(canvas, vector_label, (12, 52), cv2.FONT_HERSHEY_SIMPLEX,
                        .55, (255, 255, 255), 1, cv2.LINE_AA)

        cv2.rectangle(canvas, (x, y), (x + bs - 1, y + bs - 1), (255, 35, 35), 2)
        cv2.drawMarker(canvas, (x + bs//2, y + bs//2), (255, 230, 30),
                       cv2.MARKER_CROSS, 12, 2)
        label = f"Frame {start_frame+i+1}/{len(frames)}  block ({x},{y})"
        cv2.putText(canvas, label, (12, 25), cv2.FONT_HERSHEY_SIMPLEX, .6,
                    (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(canvas, label, (12, 25), cv2.FONT_HERSHEY_SIMPLEX, .6,
                    (255, 255, 255), 1, cv2.LINE_AA)
        animation.append(Image.fromarray(canvas))

        if i == len(resized) - 1:
            break

        template = gray[i][y:y+bs, x:x+bs]
        x0, y0 = max(0, x-rad), max(0, y-rad)
        x1, y1 = min(work_w, x+bs+rad), min(work_h, y+bs+rad)
        search = gray[i+1][y0:y1, x0:x1]
        if template.shape != (bs, bs) or search.shape[0] < bs or search.shape[1] < bs:
            scores.append(1.0)
            continue
        result = cv2.matchTemplate(search, template, cv2.TM_SQDIFF_NORMED)
        score, _, loc, _ = cv2.minMaxLoc(result)
        x = max(0, min(work_w-bs, x0+loc[0]))
        y = max(0, min(work_h-bs, y0+loc[1]))
        scores.append(float(score))

    buf = io.BytesIO()
    animation[0].save(buf, format="GIF", save_all=True, append_images=animation[1:],
                      duration=int(delay_ms), loop=0, optimize=True)
    steps = [float(np.hypot(v[0], v[1])) for v in vectors]
    return {
        "gif": buf.getvalue(), "positions": positions, "scores": scores,
        "vectors": vectors,
        "mean_step": float(np.mean(steps)) if steps else 0.0,
        "distance": float(sum(steps)), "size": (work_w, work_h),
        "start_frame": start_frame
    }


def run_ffmpeg_comparison(source, start_seconds, duration_seconds, crf_values):
    """Encode the same source segment with real libx264 at several CRF values."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("No se encuentran ffmpeg y/o ffprobe en PATH. Instala FFmpeg y reinicia PowerShell/Streamlit.")

    results = []
    temp_root = tempfile.mkdtemp(prefix="video_compression_sti_")
    for crf in crf_values:
        target = os.path.join(temp_root, f"h264_crf_{crf}.mp4")
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
               "-i", source, "-ss", str(start_seconds), "-t", str(duration_seconds),
               "-an", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", target]
        enc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if enc.returncode != 0 or not os.path.exists(target):
            raise RuntimeError(f"Falló la codificación CRF {crf}: {(enc.stderr or enc.stdout)[-1800:]}")

        probe_cmd = [ffprobe, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height,r_frame_rate,duration:format=duration,size,bit_rate",
                     "-of", "json", target]
        probe = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=60)
        import json
        metadata = json.loads(probe.stdout or "{}")
        fmt = metadata.get("format", {})
        actual_duration = float(fmt.get("duration", duration_seconds) or duration_seconds)
        size_bytes = os.path.getsize(target)

        # Compare decoded H.264 output against the corresponding source segment.
        psnr_cmd = [ffmpeg, "-hide_banner", "-i", target, "-i", source,
                    "-filter_complex",
                    f"[1:v]trim=start={start_seconds}:duration={duration_seconds},setpts=PTS-STARTPTS[ref];"
                    f"[0:v]setpts=PTS-STARTPTS[dist];[ref][dist]psnr",
                    "-an", "-f", "null", "-"]
        psnr_run = subprocess.run(psnr_cmd, capture_output=True, text=True, timeout=600)
        log = (psnr_run.stderr or "") + (psnr_run.stdout or "")
        matches = re.findall(r"å¹³å‡|average:([0-9.]+)", log)
        psnr = float(matches[-1]) if matches else None
        with open(target, "rb") as f:
            video_bytes = f.read()
        results.append({
            "crf": crf, "size_bytes": size_bytes,
            "size_mb": size_bytes / (1024*1024),
            "bitrate_kbps": (size_bytes*8/actual_duration/1000) if actual_duration else 0,
            "duration": actual_duration, "psnr": psnr,
            "data": video_bytes, "filename": f"h264_crf_{crf}.mp4",
            "psnr_log": log[-1200:]
        })

    return results


def detect_ffmpeg_encoders():
    """Devuelve los codificadores disponibles en la compilación local de FFmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return set()
    run = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30
    )
    output = (run.stdout or "") + (run.stderr or "")
    return set(re.findall(r"^\s*[A-Z\.]{6}\s+([A-Za-z0-9_-]+)", output, flags=re.MULTILINE))


def _parse_quality_metric(log, metric):
    """Extrae PSNR medio o SSIM global de la salida de FFmpeg."""
    if metric == "psnr":
        matches = re.findall(r"average:\s*([0-9.]+)", log)
    else:
        matches = re.findall(r"\bAll:\s*([0-9.]+)", log)
    try:
        return float(matches[-1]) if matches else None
    except (ValueError, IndexError):
        return None


def run_ffmpeg_codec_comparison(source, start_seconds, duration_seconds,
                                selected_codecs, selected_levels):
    """
    Codifica el mismo fragmento con varios códecs y niveles de calidad.
    Los números CRF/CQ son específicos de cada codificador y no equivalen entre sí.
    """
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("No se encuentran ffmpeg y/o ffprobe en PATH.")

    # Niveles orientativos por codificador. No son equivalencias de calidad entre códecs.
    profiles = {
        "H.264": {
            "encoder": "libx264", "option": ["-preset", "medium", "-crf"],
            "values": {"Alta": 18, "Media": 23, "Compresión alta": 28}
        },
        "H.265": {
            "encoder": "libx265", "option": ["-preset", "medium", "-crf"],
            "values": {"Alta": 22, "Media": 27, "Compresión alta": 32}
        },
        "VP9": {
            "encoder_candidates": ["libvpx-vp9"],
            "option": ["-deadline", "good", "-cpu-used", "4", "-b:v", "0", "-crf"],
            "values": {"Alta": 20, "Media": 32, "Compresión alta": 45}
        },
        "AV1": {
            # Algunas compilaciones distribuidas para Windows registran el encoder
            # como "libaom" en vez de "libaom-av1".
            "encoder_candidates": ["libaom-av1"],
            "option": ["-cpu-used", "6", "-row-mt", "1", "-b:v", "0", "-crf"],
            "values": {"Alta": 25, "Media": 35, "Compresión alta": 45}
        }
    }

    # Resolver el nombre real del encoder en esta instalación de FFmpeg.
    available = detect_ffmpeg_encoders()
    for codec in ("H.264", "H.265"):
        profiles[codec]["encoder_candidates"] = [profiles[codec]["encoder"]]
    for codec, profile in profiles.items():
        profile["encoder"] = next(
            (name for name in profile.get("encoder_candidates", []) if name in available),
            None
        )

    unsupported = [codec for codec in selected_codecs if profiles[codec]["encoder"] is None]
    selected_codecs = [codec for codec in selected_codecs if profiles[codec]["encoder"] is not None]
    if not selected_codecs:
        raise RuntimeError(
            "Ninguno de los códecs seleccionados tiene un codificador compatible. "
            "Para VP9 instala una compilación de FFmpeg que incluya libvpx-vp9."
        )

    temp_root = tempfile.mkdtemp(prefix="video_codec_lab_")
    results = []
    try:
        # Crear una única referencia de vídeo sin pérdida para garantizar que todas
        # las codificaciones parten del mismo fragmento y del mismo punto temporal.
        reference = os.path.join(temp_root, "referencia.mkv")
        ref_cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", source, "-ss", str(start_seconds), "-t", str(duration_seconds),
            "-map", "0:v:0", "-an", "-sn", "-dn",
            "-c:v", "ffv1", "-pix_fmt", "yuv420p", reference
        ]
        ref_run = subprocess.run(ref_cmd, capture_output=True, text=True, timeout=600)
        if ref_run.returncode != 0 or not os.path.exists(reference):
            raise RuntimeError(f"No se pudo preparar el fragmento de referencia: {(ref_run.stderr or '')[-1800:]}")

        for codec in selected_codecs:
            profile = profiles[codec]
            for level in selected_levels:
                value = profile["values"][level]
                safe_codec = codec.lower().replace(".", "").replace(" ", "")
                target = os.path.join(temp_root, f"{safe_codec}_{level.lower().replace(' ', '_')}.mkv")

                cmd = [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", reference, "-map", "0:v:0", "-an", "-sn", "-dn",
                    "-c:v", profile["encoder"],
                    *profile["option"], str(value),
                    "-pix_fmt", "yuv420p", target
                ]
                started = __import__("time").perf_counter()
                enc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
                encode_seconds = __import__("time").perf_counter() - started
                if enc.returncode != 0 or not os.path.exists(target):
                    raise RuntimeError(
                        f"Falló {codec} ({level}, parámetro {value}): "
                        f"{(enc.stderr or enc.stdout)[-1800:]}"
                    )

                probe_cmd = [
                    ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                    "-of", "json", target
                ]
                probe = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=60)
                import json
                metadata = json.loads(probe.stdout or "{}")
                actual_duration = float(metadata.get("format", {}).get("duration") or duration_seconds)
                size_bytes = os.path.getsize(target)

                # Medición objetiva de calidad contra la referencia común.
                psnr_cmd = [
                    ffmpeg, "-hide_banner", "-i", target, "-i", reference,
                    "-lavfi", "[0:v][1:v]psnr", "-f", "null", "-"
                ]
                psnr_run = subprocess.run(psnr_cmd, capture_output=True, text=True, timeout=600)
                psnr_log = (psnr_run.stderr or "") + (psnr_run.stdout or "")
                psnr = _parse_quality_metric(psnr_log, "psnr")

                ssim_cmd = [
                    ffmpeg, "-hide_banner", "-i", target, "-i", reference,
                    "-lavfi", "[0:v][1:v]ssim", "-f", "null", "-"
                ]
                ssim_run = subprocess.run(ssim_cmd, capture_output=True, text=True, timeout=600)
                ssim_log = (ssim_run.stderr or "") + (ssim_run.stdout or "")
                ssim = _parse_quality_metric(ssim_log, "ssim")

                with open(target, "rb") as f:
                    video_bytes = f.read()

                results.append({
                    "codec": codec,
                    "encoder": profile["encoder"],
                    "level": level,
                    "quality_parameter": value,
                    "parameter_name": "CRF" if codec in ("H.264", "H.265") else "CQ/CRF",
                    "size_bytes": size_bytes,
                    "size_mb": size_bytes / (1024 * 1024),
                    "bitrate_kbps": (size_bytes * 8 / actual_duration / 1000) if actual_duration else 0,
                    "duration": actual_duration,
                    "encode_seconds": encode_seconds,
                    "psnr": psnr,
                    "ssim": ssim,
                    "data": video_bytes,
                    "filename": f"{safe_codec}_{level.lower().replace(' ', '_')}.mkv",
                    "psnr_log": psnr_log[-1000:],
                    "ssim_log": ssim_log[-1000:]
                })
        # Guardar qué opciones seleccionadas no pudieron ejecutarse para informar en la interfaz.
        for item in results:
            item["unsupported_codecs"] = unsupported
        return results
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


with st.sidebar:
    st.header("1. Vídeo")
    if st.button("📂 Buscar vídeo en el ordenador", type="primary", width="stretch"):
        try:
            chosen = choose_video_file()
            if chosen:
                st.session_state.video_path = chosen
                st.session_state.frames = None
                st.session_state.motion = None
        except Exception as exc:
            st.error(f"No se pudo abrir el selector: {exc}")
    video_path = st.session_state.get("video_path", "")
    if video_path:
        st.success("Vídeo seleccionado")
        st.caption(video_path)
    else:
        st.caption("Selecciona un archivo de vídeo.")
    st.divider()
    st.header("2. Extracción")
    start = st.number_input("Comenzar en (segundos)", min_value=0.0, value=0.0, step=1.0)
    count = st.number_input("Número de fotogramas", min_value=2, max_value=500, value=100)
    stride = st.number_input("Separación", min_value=1, max_value=100, value=1)
    extract = st.button("Leer fotogramas", width="stretch", disabled=not bool(video_path))

if "frames" not in st.session_state:
    st.session_state.frames = None
    st.session_state.info = None
    st.session_state.motion = None

if extract:
    p = Path(video_path)
    cap = cv2.VideoCapture(str(p))
    if not p.is_file() or not cap.isOpened():
        st.error("No se puede abrir el archivo seleccionado.")
    else:
        fps = cap.get(cv2.CAP_PROP_FPS)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        first = int(round(start*fps)) if fps > 0 else 0
        cap.set(cv2.CAP_PROP_POS_FRAMES, first)
        frames, indices = [], []
        pos = first
        for _ in range(int(count)):
            ok, bgr = cap.read()
            if not ok:
                break
            frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            indices.append(pos)
            pos += int(stride)
            if int(stride) > 1:
                cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
        cap.release()
        if frames:
            st.session_state.frames = frames
            st.session_state.info = {"fps": fps, "total": total, "width": w, "height": h, "indices": indices}
            st.session_state.source = str(p)
            st.session_state.motion = None
            st.success(f"Leídos {len(frames)} fotogramas.")
        else:
            st.error("No se han extraído fotogramas.")

frames, info = st.session_state.frames, st.session_state.info
if frames is None:
    st.subheader("Cómo empezar")
    st.markdown("1. Pulsa **Buscar vídeo en el ordenador**.\\n2. Selecciona el vídeo.\\n3. Deja 100 fotogramas y separación 1.\\n4. Pulsa **Leer fotogramas**.")
    st.code("python -m pip install streamlit opencv-python numpy pillow")
    st.code("python -m streamlit run video_compression_lab_v0_9.py")
    st.stop()

fps = info["fps"]
m1, m2, m3, m4 = st.columns(4)
m1.metric("Resolución", f'{info["width"]} × {info["height"]}')
m2.metric("FPS", f"{fps:.3f}" if fps else "—")
m3.metric("Fotogramas leídos", len(frames))
m4.metric("Duración analizada", f"{len(frames)/fps:.2f} s" if fps else "—")
st.caption(st.session_state.source)

t1, t2, t3, t4, t5, t6, t7, t8, t9, t10 = st.tabs(["Fotogramas", "Comparación temporal", "Estructura espacial", "Movimiento por bloques", "Seguimiento de bloque", "Construir imagen P", "Estructura GOP", "Compresión H.264 real", "DCT y Huffman", "Comparador de códecs"])

with t1:
    i = st.slider("Selecciona un fotograma", 0, len(frames)-1, 0, key="show_frame")
    origin = info["indices"][i]
    st.image(frames[i], caption=f"Fotograma {i+1} · índice original {origin}", width="stretch")
    st.markdown("**Vista de contacto**")
    ids = list(range(0, len(frames), max(1, len(frames)//10)))[:10]
    cols = st.columns(5)
    for n, j in enumerate(ids):
        im = Image.fromarray(frames[j])
        im.thumbnail((220, 130))
        cols[n % 5].image(im, caption=f"Fotograma {j+1}", width="stretch")

with t2:
    st.subheader("Redundancia temporal: comparación píxel a píxel")
    ca, cb = st.columns(2)
    aidx = ca.slider("Fotograma A", 0, len(frames)-1, 0, key="cmp_a")
    bidx = cb.slider("Fotograma B", 0, len(frames)-1, min(1, len(frames)-1), key="cmp_b")
    fa, fb = frames[aidx], frames[bidx]
    ca.image(fa, caption=f"A · {aidx+1}", width="stretch")
    cb.image(fb, caption=f"B · {bidx+1}", width="stretch")
    if fa.shape == fb.shape:
        diff = cv2.absdiff(fa, fb)
        gray = cv2.cvtColor(diff, cv2.COLOR_RGB2GRAY)
        threshold = st.slider("Umbral de diferencia", 0, 100, 15)
        changed = gray > threshold
        x, y = st.columns(2)
        x.metric("Píxeles que cambian", f"{np.mean(changed)*100:.2f}%")
        y.metric("Diferencia media (0–255)", f"{np.mean(diff):.2f}")
        gain = st.slider("Amplificación", 1, 8, 4)
        x, y = st.columns(2)
        x.image(np.clip(diff.astype(np.uint16)*gain, 0, 255).astype(np.uint8), caption="Diferencia amplificada", width="stretch")
        overlay = fb.copy()
        overlay[changed] = [255, 35, 35]
        y.image(overlay, caption="Píxeles diferentes en rojo", width="stretch")

with t3:
    st.subheader("Redundancia espacial: análisis de bloques")
    st.write(
        "Analizamos tres propiedades distintas: uniformidad dentro de cada bloque, "
        "similitud con los bloques vecinos e igualdad casi exacta. La comparación puede "
        "hacerse en escala de grises o teniendo en cuenta los tres canales RGB."
    )

    si = st.slider(
        "Selecciona el fotograma extraído",
        min_value=0, max_value=len(frames)-1, value=0,
        key="spatial_frame_v094",
        help="El número corresponde a la posición dentro de los fotogramas leídos."
    )
    original_index = info["indices"][si] if info and info.get("indices") else si
    st.caption(
        f"Fotograma seleccionado: **{si + 1} de {len(frames)}** "
        f"· Índice en el vídeo original: **{original_index}**"
    )

    c1, c2, c3 = st.columns(3)
    bs = c1.select_slider("Tamaño de bloque", options=[8, 16, 32], value=16, key="spatial_bs")
    similar_limit = c2.slider(
        "MAE máximo para considerar bloques parecidos", 1, 60, 12,
        key="spatial_sim_limit",
        help="Cuanto menor sea el umbral, más exigente será la comparación."
    )
    flat_limit = c3.slider(
        "Desviación típica máxima para bloque uniforme", 1, 60, 12,
        key="spatial_flat_limit"
    )

    color_mode = st.radio(
        "Comparar los bloques utilizando",
        ["Color RGB", "Luminancia (escala de grises)"],
        horizontal=True,
        key="spatial_color_mode"
    )

    source = frames[si]
    scale_sp = min(1.0, 960 / float(source.shape[1]))
    if scale_sp < 1:
        work_w = int(round(source.shape[1] * scale_sp))
        work_h = int(round(source.shape[0] * scale_sp))
        work = cv2.resize(source, (work_w, work_h), interpolation=cv2.INTER_AREA)
    else:
        work = source.copy()

    gray_sp = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    compare_image = work if color_mode == "Color RGB" else gray_sp
    h_sp, w_sp = gray_sp.shape

    # Store both RGB and luminance versions so the selected comparison mode is explicit.
    blocks = []
    for yy in range(0, h_sp, int(bs)):
        row = []
        for xx in range(0, w_sp, int(bs)):
            rgb_patch = work[yy:min(yy+bs, h_sp), xx:min(xx+bs, w_sp)]
            cmp_patch = compare_image[yy:min(yy+bs, h_sp), xx:min(xx+bs, w_sp)]
            gray_patch = gray_sp[yy:min(yy+bs, h_sp), xx:min(xx+bs, w_sp)]
            row.append({
                "x": xx, "y": yy, "rgb": rgb_patch, "patch": cmp_patch,
                "std": float(np.std(gray_patch))
            })
        blocks.append(row)

    grid_h, grid_w = len(blocks), len(blocks[0])
    mae_map = np.full((grid_h, grid_w), 255.0, dtype=np.float32)
    best_neighbour = [[None for _ in range(grid_w)] for _ in range(grid_h)]
    flat_map = np.zeros((grid_h, grid_w), dtype=bool)
    exact_count = similar_count = flat_count = 0
    total_count = grid_h * grid_w
    exact_limit = 2.0  # Near-identical blocks; allows tiny rounding/noise differences.

    for gy in range(grid_h):
        for gx in range(grid_w):
            patch = blocks[gy][gx]["patch"]
            flat_map[gy, gx] = blocks[gy][gx]["std"] <= flat_limit
            flat_count += int(flat_map[gy, gx])
            candidates = []
            for ny, nx, label in (
                (gy-1, gx, "Superior"), (gy+1, gx, "Inferior"),
                (gy, gx-1, "Izquierdo"), (gy, gx+1, "Derecho")
            ):
                if 0 <= ny < grid_h and 0 <= nx < grid_w:
                    other = blocks[ny][nx]["patch"]
                    if other.shape == patch.shape:
                        mae = float(np.mean(np.abs(
                            patch.astype(np.float32) - other.astype(np.float32)
                        )))
                        candidates.append((mae, ny, nx, label))
            if candidates:
                mae, ny, nx, label = min(candidates, key=lambda x: x[0])
                mae_map[gy, gx] = mae
                best_neighbour[gy][gx] = (ny, nx, label)
            exact_count += int(mae_map[gy, gx] <= exact_limit)
            similar_count += int(mae_map[gy, gx] <= similar_limit)

    flat_pct = 100.0 * flat_count / max(1, total_count)
    similar_pct = 100.0 * similar_count / max(1, total_count)
    exact_pct = 100.0 * exact_count / max(1, total_count)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Bloques analizados", f"{total_count}")
    m2.metric("Uniformes", f"{flat_pct:.1f}%",
              help="Desviación típica interna de luminancia inferior al umbral.")
    m3.metric("Parecidos a un vecino", f"{similar_pct:.1f}%",
              help="MAE del vecino más parecido inferior al umbral.")
    m4.metric("Casi idénticos a un vecino", f"{exact_pct:.1f}%",
              help=f"MAE inferior o igual a {exact_limit:g}/255.")

    # Visual categories: blue = almost identical, green = similar, red = different.
    overlay = work.copy()
    tint = work.copy()
    for gy in range(grid_h):
        for gx in range(grid_w):
            x0, y0 = blocks[gy][gx]["x"], blocks[gy][gx]["y"]
            x1, y1 = min(x0+bs, w_sp), min(y0+bs, h_sp)
            if mae_map[gy, gx] <= exact_limit:
                color = (35, 115, 235)   # blue
            elif mae_map[gy, gx] <= similar_limit:
                color = (35, 190, 75)    # green
            else:
                color = (230, 65, 55)    # red
            cv2.rectangle(tint, (x0, y0), (x1-1, y1-1), color, -1)
            cv2.rectangle(overlay, (x0, y0), (x1-1, y1-1), (245, 245, 245), 1)
    overlay = cv2.addWeighted(tint, 0.48, overlay, 0.52, 0)

    image_col, analysis_col = st.columns(2)
    with image_col:
        st.image(work, caption=f"Fotograma original · índice {original_index}", width="stretch")
    with analysis_col:
        st.image(
            overlay,
            caption=f"Análisis de similitud · comparación: {color_mode}",
            width="stretch"
        )

    legend_a, legend_b, legend_c = st.columns(3)
    with legend_a:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:7px;">'
            '<span style="display:inline-block;width:17px;height:17px;background:#2373eb;border:1px solid #174ea6;"></span>'
            '<b>Azul: casi idéntico</b></div>', unsafe_allow_html=True
        )
        st.caption(f"MAE ≤ {exact_limit:g}/255.")
    with legend_b:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:7px;">'
            '<span style="display:inline-block;width:17px;height:17px;background:#23be4b;border:1px solid #166534;"></span>'
            '<b>Verde: parecido</b></div>', unsafe_allow_html=True
        )
        st.caption(f"MAE > {exact_limit:g} y ≤ {similar_limit}/255.")
    with legend_c:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:7px;">'
            '<span style="display:inline-block;width:17px;height:17px;background:#e64137;border:1px solid #991b1b;"></span>'
            '<b>Rojo: diferente</b></div>', unsafe_allow_html=True
        )
        st.caption(f"MAE > {similar_limit}/255.")

    st.markdown("#### Inspeccionar un bloque")
    sel1, sel2 = st.columns(2)
    selected_row = sel1.selectbox(
        "Fila del bloque", list(range(1, grid_h+1)), index=grid_h//2,
        key="spatial_selected_row"
    ) - 1
    selected_col = sel2.selectbox(
        "Columna del bloque", list(range(1, grid_w+1)), index=grid_w//2,
        key="spatial_selected_col"
    ) - 1

    selected = blocks[selected_row][selected_col]
    neighbour = best_neighbour[selected_row][selected_col]
    if neighbour is not None:
        ny, nx, direction = neighbour
        neighbour_block = blocks[ny][nx]
        selected_mae = float(mae_map[selected_row, selected_col])
        status = (
            "Casi idénticos" if selected_mae <= exact_limit
            else "Parecidos" if selected_mae <= similar_limit
            else "Diferentes"
        )
        q1, q2, q3 = st.columns(3)
        q1.metric("Bloque seleccionado", f"Fila {selected_row+1}, columna {selected_col+1}")
        q2.metric("Vecino más parecido", direction)
        q3.metric("MAE", f"{selected_mae:.2f}/255", delta=status, delta_color="off")
        def draw_pixel_grid(rgb_patch, scale=12):
            """Amplía el bloque y dibuja una cuadrícula para distinguir cada píxel."""
            patch_h, patch_w = rgb_patch.shape[:2]
            enlarged = cv2.resize(
                rgb_patch,
                (patch_w * scale, patch_h * scale),
                interpolation=cv2.INTER_NEAREST
            )
            grid_image = Image.fromarray(enlarged)
            from PIL import ImageDraw
            painter = ImageDraw.Draw(grid_image)
            for px in range(0, patch_w * scale + 1, scale):
                painter.line((px, 0, px, patch_h * scale), fill=(35, 35, 35), width=1)
            for py in range(0, patch_h * scale + 1, scale):
                painter.line((0, py, patch_w * scale, py), fill=(35, 35, 35), width=1)
            return grid_image

        bcol1, bcol2 = st.columns(2)
        bcol1.image(
            draw_pixel_grid(selected["rgb"]),
            caption=f"Bloque seleccionado · fotograma {si+1} · fila {selected_row+1}, columna {selected_col+1}",
            width="stretch"
        )
        bcol2.image(
            draw_pixel_grid(neighbour_block["rgb"]),
            caption=f"Vecino {direction.lower()} · fotograma {si+1} · fila {ny+1}, columna {nx+1}",
            width="stretch"
        )
        st.caption(
            f"Ambos recortes proceden del fotograma **{si+1}** (índice original **{original_index}**). "
            "La cuadrícula delimita cada píxel; la ampliación utiliza vecino más próximo para no "
            "inventar colores intermedios. El MAE es la media de las diferencias absolutas entre "
            "píxeles correspondientes: 0 indica igualdad exacta."
        )
    else:
        st.info("No hay un bloque vecino comparable en esta posición.")

    with st.expander("Ver tabla completa y criterios de cálculo"):
        st.write(
            "**Uniformidad:** desviación típica de la luminancia dentro del bloque. "
            "**Similitud:** MAE entre el bloque y sus vecinos horizontales y verticales; "
            "se toma el vecino con menor MAE. **Casi idéntico:** MAE ≤ 2/255. "
            "Estos criterios son didácticos y no representan decisiones internas exactas de un códec."
        )
        rows_out = []
        for gy in range(grid_h):
            for gx in range(grid_w):
                mae = float(mae_map[gy, gx])
                rows_out.append({
                    "Fila": gy+1, "Columna": gx+1,
                    "Desv. típica luminancia": round(blocks[gy][gx]["std"], 2),
                    "MAE mejor vecino": round(mae, 2),
                    "Uniforme": "Sí" if flat_map[gy, gx] else "No",
                    "Clasificación": (
                        "Casi idéntico" if mae <= exact_limit
                        else "Parecido" if mae <= similar_limit else "Diferente"
                    )
                })
        st.dataframe(rows_out, width="stretch", hide_index=True)

    st.warning(
        "Interpretación didáctica: estos porcentajes describen uniformidad y similitud entre "
        "bloques vecinos. No equivalen al porcentaje de compresión. Un códec real utiliza "
        "predicción, transformadas, cuantificación y decisiones de codificación más complejas."
    )


with t4:
    st.subheader("Estimación de movimiento mediante búsqueda de bloques")
    st.write("Para cada bloque de B se busca una zona parecida en A dentro de un radio limitado. La flecha representa el desplazamiento estimado.")
    ca, cb = st.columns(2)
    ma = ca.slider("Fotograma de referencia A", 0, len(frames)-1, 0, key="mv_a")
    mb = cb.slider("Fotograma actual B", 0, len(frames)-1, min(1, len(frames)-1), key="mv_b")
    ca, cb = st.columns(2)
    mbs = ca.select_slider("Tamaño de bloque", options=[8, 16, 32], value=16, key="mv_bs")
    rad = cb.select_slider("Radio de búsqueda (píxeles)", options=[4, 8, 12, 16, 24], value=8, key="mv_rad")
    st.caption("El cálculo se realiza sobre una copia reducida a un máximo de 960 píxeles de ancho para mejorar el rendimiento.")
    if st.button("Calcular movimiento por bloques", type="primary"):
        if ma == mb:
            st.warning("Selecciona dos fotogramas distintos.")
        else:
            with st.spinner("Buscando bloques similares..."):
                st.session_state.motion = {
                    "data": block_matching(frames[ma], frames[mb], mbs, rad),
                    "a": ma, "b": mb, "bs": mbs, "rad": rad
                }
    saved = st.session_state.motion
    if saved:
        r = saved["data"]
        q1, q2, q3 = st.columns(3)
        q1.metric("Bloques analizados", r["blocks"])
        q2.metric("Movimiento medio", f'{r["mean_motion"]:.2f} px')
        q3.metric("Error residual medio", f'{r["mean_residual"]:.2f} / 255')
        st.caption(f'{r["nonzero"]} bloques con vector no nulo · resolución de trabajo {r["size"][0]}×{r["size"][1]}')
        st.markdown("**1. Fotograma B con vectores de movimiento**")
        st.image(r["arrows"], width="stretch")
        st.markdown("**2. Predicción construida con bloques de A**")
        st.image(r["predicted"], width="stretch")
        gain = st.slider("Amplificación del error residual", 1, 6, 3)
        residual = np.clip(r["residual"].astype(np.uint16)*gain, 0, 255).astype(np.uint8)
        st.markdown("**3. Error residual: diferencia entre B y la predicción**")
        st.image(residual, width="stretch")
        st.info("El vector describe el desplazamiento estimado. El residual contiene lo que el movimiento por sí solo no consigue explicar.")
    else:
        st.warning("Selecciona A y B y pulsa «Calcular movimiento por bloques».")


with t5:
    st.subheader("Seguimiento de un bloque y vector de movimiento")
    st.write(
        "Primero selecciona un fotograma y localiza visualmente una zona con movimiento. "
        "Después ajusta sus coordenadas X e Y: el recuadro de previsualización se actualiza "
        "para que puedas comprobar que has elegido el bloque correcto antes de iniciar el seguimiento."
    )

    start_frame_track = st.slider(
        "Fotograma inicial del seguimiento",
        min_value=0, max_value=len(frames)-1, value=0,
        key="track_start_frame"
    )
    source_track = frames[start_frame_track]
    work_w = min(960, source_track.shape[1])
    scale_ui = work_w / float(source_track.shape[1])
    work_h = int(round(source_track.shape[0] * scale_ui))
    preview = cv2.resize(source_track, (work_w, work_h), interpolation=cv2.INTER_AREA) if scale_ui < 1 else source_track.copy()

    bs_track = st.select_slider(
        "Tamaño del bloque", options=[8, 16, 32, 48], value=16, key="track_bs_v095"
    )
    c1, c2 = st.columns(2)
    x_track = c1.slider(
        "Posición X (horizontal)", 0, max(0, work_w-int(bs_track)),
        max(0, (work_w-int(bs_track))//2), key="track_x_v095",
        help="0 es el borde izquierdo. X aumenta hacia la derecha."
    )
    y_track = c2.slider(
        "Posición Y (vertical)", 0, max(0, work_h-int(bs_track)),
        max(0, (work_h-int(bs_track))//2), key="track_y_v095",
        help="0 es el borde superior. Y aumenta hacia abajo."
    )

    # Preview: coordinate grid, labels, selected block and its centre.
    preview_grid = preview.copy()
    grid_step = 100
    for gx in range(0, work_w, grid_step):
        cv2.line(preview_grid, (gx, 0), (gx, work_h-1), (255, 255, 255), 1)
        cv2.putText(preview_grid, str(gx), (min(gx+3, work_w-35), 18),
                    cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(preview_grid, str(gx), (min(gx+3, work_w-35), 18),
                    cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1, cv2.LINE_AA)
    for gy in range(0, work_h, grid_step):
        cv2.line(preview_grid, (0, gy), (work_w-1, gy), (255, 255, 255), 1)
        cv2.putText(preview_grid, str(gy), (4, min(gy+16, work_h-4)),
                    cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(preview_grid, str(gy), (4, min(gy+16, work_h-4)),
                    cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.rectangle(
        preview_grid, (x_track, y_track),
        (x_track+int(bs_track)-1, y_track+int(bs_track)-1), (255, 35, 35), 2
    )
    cv2.drawMarker(
        preview_grid, (x_track+int(bs_track)//2, y_track+int(bs_track)//2),
        (255, 230, 30), cv2.MARKER_CROSS, 12, 2
    )

    st.image(
        preview_grid,
        caption=f"Previsualización del fotograma {start_frame_track+1} · cuadrícula de coordenadas cada 100 píxeles",
        width="stretch"
    )
    st.caption(
        f"Bloque seleccionado: X={x_track}, Y={y_track}, tamaño={bs_track}×{bs_track} px. "
        f"Origen de coordenadas: esquina superior izquierda. X crece hacia la derecha e Y hacia abajo."
    )

    c3, c4 = st.columns(2)
    radius_track = c3.select_slider(
        "Radio de búsqueda", options=[4, 8, 12, 16, 24, 32], value=12, key="track_radius_v095"
    )
    delay_track = c4.select_slider(
        "Velocidad", options=[150, 250, 350, 500, 750], value=350,
        format_func=lambda n: f"{n} ms/fotograma", key="track_delay_v095"
    )

    if st.button("Seguir bloque desde este fotograma", type="primary"):
        with st.spinner("Calculando el seguimiento y preparando la animación..."):
            st.session_state["block_track_v095"] = track_one_block(
                frames, x_track, y_track, bs_track, radius_track,
                delay_track, start_frame=start_frame_track
            )

    result = st.session_state.get("block_track_v095")
    if result:
        st.markdown("**Seguimiento con vector de movimiento**")
        st.image(
            result["gif"],
            caption="El rectángulo rojo marca el bloque seguido. La flecha amarilla indica el desplazamiento desde la posición anterior hasta la actual."
        )
        a, b, c = st.columns(3)
        a.metric("Fotogramas recorridos", len(result["positions"]))
        b.metric("Desplazamiento medio por paso", f'{result["mean_step"]:.2f} px')
        c.metric("Distancia acumulada", f'{result["distance"]:.1f} px')

        with st.expander("Consultar coordenadas y vectores de movimiento"):
            track_rows = []
            for i, pos in enumerate(result["positions"]):
                if i == 0:
                    dx, dy = "—", "—"
                else:
                    dx, dy = result["vectors"][i-1]
                track_rows.append({
                    "Fotograma": result["start_frame"]+i+1,
                    "X": pos[0], "Y": pos[1], "ΔX": dx, "ΔY": dy
                })
            st.dataframe(track_rows, width="stretch", hide_index=True)
            st.caption(
                "ΔX positivo: movimiento hacia la derecha; ΔX negativo: hacia la izquierda. "
                "ΔY positivo: hacia abajo; ΔY negativo: hacia arriba."
            )
        st.info(
            "El vector se calcula restando las coordenadas del bloque en dos fotogramas consecutivos: "
            "ΔX = X actual − X anterior y ΔY = Y actual − Y anterior. "
            "Es una estimación por búsqueda de bloques, no reconocimiento del objeto. "
            "Si el bloque se oculta, cambia mucho o sale del radio de búsqueda, el seguimiento puede fallar."
        )
    else:
        st.warning("Selecciona el fotograma inicial y ajusta el recuadro sobre una zona con movimiento.")


with t6:
    st.subheader("Construcción didáctica de una imagen P")
    st.write(
        "Vamos a crear una predicción del fotograma B usando el fotograma A como referencia. "
        "Después calcularemos el residual y lo sumaremos a la predicción para reconstruir B."
    )
    st.warning(
        "Modelo simplificado: búsqueda de bloques + residual de píxeles. "
        "Un codificador MPEG real aplica además transformadas, cuantificación por coeficientes, "
        "predicción más sofisticada y codificación entrópica."
    )
    ca, cb = st.columns(2)
    p_a = ca.slider("Imagen de referencia A", 0, len(frames)-1, 0, key="pframe_a")
    p_b = cb.slider("Imagen que queremos codificar B", 0, len(frames)-1,
                    min(10, len(frames)-1), key="pframe_b")
    c1, c2, c3 = st.columns(3)
    p_block = c1.select_slider("Bloque", options=[8, 16, 32], value=16, key="p_block")
    p_radius = c2.select_slider("Radio de búsqueda", options=[4, 8, 12, 16, 24],
                                value=12, key="p_radius")
    qstep = c3.select_slider("Cuantificación didáctica del residual",
                             options=[1, 2, 4, 8, 16, 32], value=1, key="p_qstep")
    st.caption(
        "Con cuantificación 1 se conserva el residual de píxeles prácticamente sin pérdida. "
        "Al aumentar el paso, se reduce la precisión y aparece más error."
    )
    if st.button("Construir imagen P", type="primary"):
        if p_a == p_b:
            st.warning("Elige dos fotogramas diferentes.")
        else:
            with st.spinner("Estimando movimiento, calculando residual y reconstruyendo..."):
                st.session_state["p_frame_result"] = build_p_frame(
                    frames[p_a], frames[p_b], p_block, p_radius, qstep
                )
                st.session_state["p_frame_settings"] = {
                    "a": p_a, "b": p_b, "block": p_block,
                    "radius": p_radius, "qstep": qstep
                }

    p_result = st.session_state.get("p_frame_result")
    if p_result:
        r = p_result
        settings = st.session_state["p_frame_settings"]
        st.markdown(
            f'**Resultado: A={settings["a"]} → B={settings["b"]} · '
            f'bloques {settings["block"]} · radio {settings["radius"]} · '
            f'paso residual {settings["qstep"]}**'
        )
        m1, m2, m3 = st.columns(3)
        m1.metric("Movimiento medio", f'{r["motion_mean"]:.2f} px')
        m2.metric("Residual absoluto medio", f'{r["residual_mean"]:.2f} / 255')
        m3.metric("PSNR reconstrucción", "∞" if np.isinf(r["psnr"]) else f'{r["psnr"]:.2f} dB')

        st.markdown("**Etapa 1. Fotograma original B**")
        st.image(r["current"], width="stretch")
        st.markdown("**Etapa 2. Predicción a partir de A y vectores estimados**")
        st.image(r["vectors"], width="stretch")
        st.image(r["prediction"], caption="Predicción construida con bloques del fotograma A", width="stretch")
        st.markdown("**Etapa 3. Residual (diferencia con signo, visualizada en intensidad)**")
        st.image(r["residual"], caption="Residual absoluto amplificado para poder verlo", width="stretch")
        st.markdown("**Etapa 4. Imagen P reconstruida = predicción + residual cuantificado**")
        st.image(r["reconstructed"], width="stretch")
        st.markdown("**Etapa 5. Error que queda tras la reconstrucción**")
        st.image(r["error"], caption="Con paso residual 1 debería ser prácticamente negro.", width="stretch")
        st.info(
            "La imagen P no consiste solo en vectores: necesita también el residual. "
            "El vector explica el desplazamiento estimado; el residual corrige diferencias "
            "de iluminación, textura, deformación, oclusiones y errores de búsqueda."
        )
    else:
        st.warning("Selecciona dos fotogramas y pulsa «Construir imagen P».")


with t7:
    st.subheader("Construir un GOP didáctico con fotogramas del vídeo")
    st.write(
        "Selecciona un fotograma real del vídeo para utilizarlo como imagen I. "
        "A partir de él construiremos una secuencia GOP con fotogramas consecutivos "
        "del mismo vídeo y asignaremos a cada uno un tipo I, P o B."
    )
    st.info(
        "Las imágenes sí proceden del vídeo cargado, pero la asignación I/P/B y las "
        "dependencias son una simulación didáctica. No estamos codificando esos "
        "fotogramas ni leyendo el GOP original del archivo."
    )

    patterns = {
        "I – P – P – P": {
            "types": ["I", "P", "P", "P"],
            "coding": [0, 1, 2, 3],
            "refs": {
                0: "I: se puede reconstruir sin utilizar otra imagen del GOP.",
                1: "P1: utiliza I0 como referencia anterior.",
                2: "P2: utiliza P1 como referencia anterior.",
                3: "P3: utiliza P2 como referencia anterior."
            },
            "summary": "Cada imagen P utiliza como referencia la imagen I o P anterior."
        },
        "I – B – B – P – B – B – P": {
            "types": ["I", "B", "B", "P", "B", "B", "P"],
            "coding": [0, 3, 1, 2, 6, 4, 5],
            "refs": {
                0: "I0: no necesita otra imagen de referencia.",
                1: "B1: utiliza I0 y P3 como referencias.",
                2: "B2: utiliza I0 y P3 como referencias.",
                3: "P3: utiliza I0 como referencia anterior.",
                4: "B4: utiliza P3 y P6 como referencias.",
                5: "B5: utiliza P3 y P6 como referencias.",
                6: "P6: utiliza P3 como referencia anterior."
            },
            "summary": "P3 se decodifica antes que B1 y B2; P6 se decodifica antes que B4 y B5. Las B pueden utilizar referencias situadas antes y después en el orden de visualización."
        }
    }

    pattern_name = st.selectbox(
        "Estructura GOP que queremos construir", list(patterns.keys()),
        key="gop_pattern_didactic"
    )
    pattern = patterns[pattern_name]
    display_types = pattern["types"]
    gop_len = len(display_types)

    if len(frames) < gop_len:
        st.warning(
            f"Este patrón necesita al menos {gop_len} fotogramas y solo se han leído {len(frames)}. "
            "Vuelve a la carga del vídeo y extrae más fotogramas."
        )
    else:
        start_i = st.slider(
            "Selecciona el fotograma que será la imagen I inicial",
            min_value=0, max_value=len(frames) - gop_len, value=0,
            key="gop_start_frame"
        )
        selected_frames = list(range(start_i, start_i + gop_len))
        original_indices = info.get("indices", list(range(len(frames))))

        st.markdown("#### 1. GOP construido con imágenes reales del vídeo")
        st.caption(
            f"Fotogramas seleccionados: {start_i + 1} a {start_i + gop_len}. "
            "De izquierda a derecha: orden de visualización."
        )
        cols = st.columns(gop_len)
        for pos, (col, frame_idx, kind) in enumerate(zip(cols, selected_frames, display_types)):
            col.image(
                frames[frame_idx],
                caption=f"{kind}{pos} · fotograma {frame_idx + 1} · índice vídeo {original_indices[frame_idx]}",
                width="stretch"
            )
            color = {"I": "#d8ead5", "P": "#dce8f8", "B": "#f8e8c9"}[kind]
            col.markdown(
                f"<div style='text-align:center;font-weight:700;padding:4px;border-radius:5px;background:{color}'>{kind}</div>",
                unsafe_allow_html=True
            )

        st.markdown("#### 2. Orden de transmisión / decodificación")
        coding_cols = st.columns(gop_len)
        for order, (col, display_idx) in enumerate(zip(coding_cols, pattern["coding"]), start=1):
            kind = display_types[display_idx]
            col.markdown(
                f"<div style='text-align:center;padding:10px 3px;border:1px solid #999;border-radius:8px'>"
                f"<div style='font-size:11px'>Orden {order}</div>"
                f"<div style='font-size:21px;font-weight:700'>{kind}{display_idx}</div>"
                f"<div style='font-size:10px'>Visual {display_idx}</div></div>",
                unsafe_allow_html=True
            )
        st.caption(
            "En el patrón sin B, el orden de decodificación coincide con el de visualización. "
            "Cuando hay B, primero deben estar disponibles las imágenes de referencia futuras."
        )

        st.markdown("#### 3. Dependencias de cada imagen")
        selected_display = st.selectbox(
            "Selecciona una imagen del GOP", options=list(range(gop_len)),
            format_func=lambda i: f"Imagen {i} · tipo {display_types[i]} · fotograma real {selected_frames[i] + 1}",
            key="gop_selected_didactic"
        )
        st.write(pattern["refs"][selected_display])
        kind = display_types[selected_display]
        if kind == "B":
            st.caption("Una B puede utilizar dos referencias: una anterior y otra posterior en el orden de visualización.")
        elif kind == "P":
            st.caption("Una P se predice a partir de una referencia anterior y puede incluir un residual para corregir la predicción.")
        else:
            st.caption("La imagen I es la referencia independiente desde la que comienza este GOP.")

        st.markdown("#### 4. Resumen")
        st.write(pattern["summary"])
        st.warning(
            "Este ejercicio sirve para visualizar la organización de un GOP. En un códec real, "
            "las imágenes P y B se codifican mediante predicción, vectores de movimiento y residuales; "
            "la estructura concreta depende del códec y de sus parámetros."
        )

with t8:
    st.subheader("Compresión real con H.264 (libx264)")
    st.write(
        "En esta última práctica FFmpeg codifica un fragmento real del vídeo en H.264. "
        "Repetiremos la codificación con distintos valores CRF y compararemos tamaño, "
        "bitrate y calidad de reconstrucción. A diferencia de la pestaña de imagen P, "
        "aquí sí se genera un archivo comprimido real."
    )
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if ffmpeg_path and ffprobe_path:
        st.success(f"FFmpeg y FFprobe detectados: {ffmpeg_path}")
    else:
        st.error("No se detectan FFmpeg y FFprobe en PATH. Instala FFmpeg, añade su carpeta bin al PATH y reinicia Streamlit.")
        st.markdown("Puedes descargar FFmpeg desde [ffmpeg.org](https://ffmpeg.org/download.html). En Windows, comprueba en PowerShell con `ffmpeg -version` y `ffprobe -version`.")

    c1, c2 = st.columns(2)
    enc_start = c1.number_input("Inicio del fragmento (segundos)", min_value=0.0, value=0.0, step=1.0, key="enc_start")
    enc_duration = c2.number_input("Duración a codificar (segundos)", min_value=2.0, max_value=30.0, value=8.0, step=1.0, key="enc_duration")
    st.caption("Para que la comparación sea rápida, empieza con un fragmento de 8 segundos. Se codifica vídeo sin audio, con el mismo preset medium.")
    crf_values = st.multiselect("Valores CRF que vamos a comparar", [18, 23, 28], default=[18, 23, 28], key="crf_values")
    st.caption("CRF bajo = más calidad y archivos mayores. CRF alto = más compresión y, normalmente, menor calidad. CRF 23 es un punto de partida habitual, no una garantía de calidad fija.")
    if st.button("Codificar y comparar con H.264", type="primary", disabled=not (ffmpeg_path and ffprobe_path), key="run_real_h264"):
        if not crf_values:
            st.warning("Selecciona al menos un valor CRF.")
        elif enc_start + enc_duration > (info["total"] / fps if fps else 1e9):
            st.warning("El fragmento solicitado supera la duración del vídeo.")
        else:
            try:
                with st.spinner("FFmpeg está codificando los fragmentos. Puede tardar unos minutos..."):
                    st.session_state.h264_results = run_ffmpeg_comparison(
                        st.session_state.source, float(enc_start), float(enc_duration), sorted(crf_values)
                    )
                    st.session_state.h264_settings = {"start": enc_start, "duration": enc_duration, "crf": sorted(crf_values)}
                st.success("Codificación terminada.")
            except Exception as exc:
                st.error(f"No se pudo completar la comparación: {exc}")

    results = st.session_state.get("h264_results")
    if results:
        st.markdown("#### Resultados de la codificación")
        import pandas as pd
        table = []
        for r in results:
            table.append({
                "CRF": r["crf"], "Tamaño (MB)": round(r["size_mb"], 3),
                "Bitrate (kb/s)": round(r["bitrate_kbps"]),
                "PSNR (dB)": (round(r["psnr"], 2) if r["psnr"] is not None else "No disponible")
            })
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
        st.markdown("#### Archivos generados")
        cols = st.columns(len(results))
        for col, r in zip(cols, results):
            col.metric(f"CRF {r['crf']}", f"{r['size_mb']:.3f} MB")
            col.download_button("Descargar MP4", data=r["data"], file_name=r["filename"], mime="video/mp4", key=f"download_crf_{r['crf']}")
        st.markdown("#### Cómo interpretar")
        st.markdown(
            "- **CRF menor:** conserva más información, por lo general aumenta el tamaño y el PSNR.\n"
            "- **CRF mayor:** descarta más información, normalmente reduce el tamaño y el PSNR.\n"
            "- **Bitrate:** cantidad media de bits por segundo del archivo generado.\n"
            "- **PSNR:** compara los fotogramas decodificados con el fragmento original; cuanto mayor, menor error pixel a pixel."
        )
        st.warning("El PSNR puede no aparecer si FFmpeg no consigue emparejar los fotogramas de referencia y salida. Los tamaños y bitrates siguen siendo mediciones reales de los MP4 generados. El audio se ha excluido para comparar únicamente la compresión de vídeo.")
    else:
        st.info("Selecciona los valores CRF y pulsa «Codificar y comparar con H.264» para generar los MP4.")



with t10:
    st.subheader("Comparación real de códecs: H.264, H.265, VP9 y AV1")
    st.write(
        "Codifica exactamente el mismo fragmento con distintos estándares y niveles de calidad. "
        "Después compara tamaño, bitrate, tiempo de codificación y calidad objetiva mediante PSNR y SSIM."
    )
    st.info(
        "Los valores CRF/CQ son propios de cada codificador. Por ejemplo, H.264 CRF 23 no equivale "
        "a H.265 CRF 23 ni a VP9/AV1 CQ 23. Los niveles Alta, Media y Compresión alta utilizan "
        "valores orientativos diferentes para cada códec."
    )

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    available_encoders = detect_ffmpeg_encoders() if ffmpeg_path else set()
    codec_encoder_map = {
        "H.264": ["libx264"],
        "H.265": ["libx265"],
        "VP9": ["libvpx-vp9"],
        "AV1": ["libaom-av1"]
    }
    available_codecs = [
        codec for codec, candidates in codec_encoder_map.items()
        if any(name in available_encoders for name in candidates)
    ]
    unavailable_codecs = [codec for codec in codec_encoder_map if codec not in available_codecs]

    if not ffmpeg_path or not ffprobe_path:
        st.error("No se detectan FFmpeg y FFprobe en PATH. Comprueba la instalación desde PowerShell.")
    else:
        st.success(f"FFmpeg y FFprobe detectados. Códecs disponibles: {', '.join(available_codecs) or 'ninguno de los cuatro'}.")
        if unavailable_codecs:
            st.warning(
                "No están disponibles los codificadores de: " + ", ".join(unavailable_codecs) +
                ". Se podrán ejecutar los demás. Para VP9 se necesita libvpx-vp9; "
                "la presencia de libvpx por sí sola no garantiza soporte VP9."
            )

    c1, c2 = st.columns(2)
    codec_start = c1.number_input(
        "Inicio del fragmento (segundos)", min_value=0.0, value=0.0, step=1.0,
        key="codec_compare_start"
    )
    codec_duration = c2.number_input(
        "Duración del fragmento (segundos)", min_value=2.0, max_value=30.0,
        value=8.0, step=1.0, key="codec_compare_duration"
    )

    st.markdown("#### Códecs")
    selected_codecs = st.multiselect(
        "Selecciona los códecs que quieres comparar",
        options=list(codec_encoder_map.keys()),
        default=available_codecs,
        key="codec_compare_codecs",
        help="Los codificadores no disponibles se mostrarán como error si se seleccionan."
    )
    st.markdown("#### Niveles de calidad")
    selected_levels = st.multiselect(
        "Niveles que se van a probar",
        options=["Alta", "Media", "Compresión alta"],
        default=["Media"],
        key="codec_compare_levels",
        help="Puedes seleccionar uno o varios niveles. Cada nivel se traduce a un CRF/CQ específico para cada códec."
    )

    with st.expander("Ver parámetros que se utilizarán"):
        parameter_rows = [
            {"Códec": "H.264 (libx264)", "Alta": "CRF 18", "Media": "CRF 23", "Compresión alta": "CRF 28"},
            {"Códec": "H.265 (libx265)", "Alta": "CRF 22", "Media": "CRF 27", "Compresión alta": "CRF 32"},
            {"Códec": "VP9 (libvpx-vp9)", "Alta": "CQ 20", "Media": "CQ 32", "Compresión alta": "CQ 45"},
            {"Códec": "AV1 (libaom-av1)", "Alta": "CQ 25", "Media": "CQ 35", "Compresión alta": "CQ 45"}
        ]
        st.dataframe(parameter_rows, hide_index=True, width="stretch")
        st.caption(
            "Son puntos de partida didácticos, no equivalencias matemáticas de calidad. "
            "La calidad final se mide en el vídeo obtenido."
        )

    run_disabled = not (ffmpeg_path and ffprobe_path and selected_codecs and selected_levels)
    if st.button(
        "Codificar y comparar códecs", type="primary",
        disabled=run_disabled, key="run_codec_comparison"
    ):
        source_duration = (info["total"] / fps) if fps else 0
        if codec_start + codec_duration > source_duration:
            st.warning("El fragmento solicitado supera la duración del vídeo.")
        else:
            try:
                with st.spinner(
                    f"Codificando {len(selected_codecs) * len(selected_levels)} versiones. "
                    "VP9 y AV1 pueden tardar bastante más que H.264..."
                ):
                    st.session_state.codec_comparison_results = run_ffmpeg_codec_comparison(
                        st.session_state.source,
                        float(codec_start),
                        float(codec_duration),
                        selected_codecs,
                        selected_levels
                    )
                    st.session_state.codec_comparison_settings = {
                        "start": float(codec_start),
                        "duration": float(codec_duration),
                        "codecs": list(selected_codecs),
                        "levels": list(selected_levels)
                    }
                st.success("Comparación terminada.")
            except Exception as exc:
                st.error(f"No se pudo completar la comparación: {exc}")

    codec_results = st.session_state.get("codec_comparison_results")
    if codec_results:
        import pandas as pd
        skipped = codec_results[0].get("unsupported_codecs", [])
        if skipped:
            st.warning(
                "Se han omitido estos códecs porque no tienen un codificador compatible en FFmpeg: "
                + ", ".join(skipped) + ". El resto de la comparación sí se ha realizado."
            )
        st.markdown("#### Resultados")
        rows = []
        for r in codec_results:
            rows.append({
                "Códec": r["codec"],
                "Nivel": r["level"],
                "Parámetro": f'{r["parameter_name"]} {r["quality_parameter"]}',
                "Tamaño (MB)": round(r["size_mb"], 3),
                "Bitrate (kb/s)": round(r["bitrate_kbps"]),
                "PSNR (dB)": round(r["psnr"], 2) if r["psnr"] is not None else "No disponible",
                "SSIM": round(r["ssim"], 5) if r["ssim"] is not None else "No disponible",
                "Codificación (s)": round(r["encode_seconds"], 1)
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

        st.markdown("#### Comparación gráfica")
        chart_rows = [
            {"Versión": f'{r["codec"]} · {r["level"]}', "Tamaño (MB)": r["size_mb"]}
            for r in codec_results
        ]
        st.bar_chart(pd.DataFrame(chart_rows).set_index("Versión"), y="Tamaño (MB)")
        quality_rows = [
            {
                "Versión": f'{r["codec"]} · {r["level"]}',
                "PSNR (dB)": r["psnr"],
                "SSIM": r["ssim"]
            }
            for r in codec_results if r["psnr"] is not None or r["ssim"] is not None
        ]
        if quality_rows:
            st.dataframe(pd.DataFrame(quality_rows), hide_index=True, width="stretch")

        st.markdown("#### Descargar los vídeos generados")
        download_cols = st.columns(min(3, len(codec_results)))
        for i, r in enumerate(codec_results):
            with download_cols[i % len(download_cols)]:
                st.download_button(
                    f'{r["codec"]} · {r["level"]}',
                    data=r["data"],
                    file_name=r["filename"],
                    mime="video/x-matroska",
                    key=f'codec_download_{i}_{r["codec"]}_{r["level"]}'
                )

        st.markdown("#### Interpretación")
        st.markdown(
            "- **Tamaño y bitrate:** cuanto menores, menos datos se necesitan para almacenar o transmitir el fragmento.\n"
            "- **PSNR:** cuanto mayor, menor diferencia de píxeles respecto a la referencia.\n"
            "- **SSIM:** cuanto más próximo a 1, mayor similitud estructural.\n"
            "- **Tiempo:** mide cuánto tarda el codificador; no es una medida de calidad.\n"
            "- Para comparar eficiencia, busca un archivo pequeño que mantenga valores altos de PSNR/SSIM."
        )
        st.warning(
            "La comparación usa una referencia común sin pérdida y excluye el audio. "
            "Los valores PSNR y SSIM pueden no aparecer si FFmpeg no consigue alinear los fotogramas. "
            "Los resultados dependen del contenido, la versión de FFmpeg, los codificadores y sus parámetros. "
            "No debe concluirse que un códec es siempre mejor a partir de un único vídeo."
        )
    else:
        st.info("Selecciona al menos un códec y un nivel de calidad. Para una primera prueba, utiliza solo el nivel «Media» y un fragmento de 8 segundos.")


st.divider()
st.caption("Video Compression Lab STI · v1.0 · Comparación real H.264, H.265, VP9 y AV1.")



# ---------------------------------------------------------------------------
# Pestaña 9: simulación didáctica DCT + cuantificación + RLE + Huffman
# ---------------------------------------------------------------------------
def _dct_zigzag8(matrix):
    """Devuelve los 64 coeficientes de una matriz 8x8 en orden zigzag."""
    out = []
    for s in range(15):
        cells = []
        for r in range(8):
            c = s - r
            if 0 <= c < 8:
                cells.append((r, c))
        if s % 2 == 0:
            cells.reverse()
        for r, c in cells:
            out.append(int(matrix[r, c]))
    return out


def _dct_category(value):
    return abs(int(value)).bit_length()


def _dct_huffman_lengths(frequencies):
    """Longitudes de código Huffman a partir de un contador de símbolos."""
    import heapq
    if not frequencies:
        return {}
    heap = []
    serial = 0
    for symbol, count in frequencies.items():
        heapq.heappush(heap, (int(count), serial, symbol))
        serial += 1
    if len(heap) == 1:
        return {heap[0][2]: 1}
    while len(heap) > 1:
        f1, _, n1 = heapq.heappop(heap)
        f2, _, n2 = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, serial, ("__HUFFMAN_NODE__", n1, n2)))
        serial += 1
    lengths = {}
    def walk(node, depth):
        if isinstance(node, tuple) and len(node) == 3 and node[0] == "__HUFFMAN_NODE__":
            walk(node[1], depth + 1)
            walk(node[2], depth + 1)
        else:
            lengths[node] = max(1, depth)
    walk(heap[0][2], 0)
    return lengths


def _dct_huffman_codes(frequencies):
    """Construye códigos Huffman para mostrar un ejemplo de tabla."""
    import heapq
    if not frequencies:
        return {}
    heap = []
    serial = 0
    for symbol, count in frequencies.items():
        heapq.heappush(heap, (int(count), serial, symbol))
        serial += 1
    if len(heap) == 1:
        return {heap[0][2]: "0"}
    while len(heap) > 1:
        f1, _, n1 = heapq.heappop(heap)
        f2, _, n2 = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, serial, ("__HUFFMAN_NODE__", n1, n2)))
        serial += 1
    codes = {}
    def walk(node, prefix):
        if isinstance(node, tuple) and len(node) == 3 and node[0] == "__HUFFMAN_NODE__":
            walk(node[1], prefix + "0")
            walk(node[2], prefix + "1")
        else:
            codes[node] = prefix
    walk(heap[0][2], "")
    return codes


def _dct_block_symbols(qblock, previous_dc=0):
    """Símbolos JPEG-like simplificados: categoría DC y pares (racha, categoría)."""
    zz = _dct_zigzag8(qblock)
    dc_diff = int(zz[0]) - int(previous_dc)
    dc_category = _dct_category(dc_diff)
    ac_symbols = []
    amplitude_bits = dc_category
    run = 0
    for value in zz[1:]:
        value = int(value)
        if value == 0:
            run += 1
            continue
        while run >= 16:
            ac_symbols.append((15, 0))  # ZRL: 16 ceros
            run -= 16
        size = _dct_category(value)
        ac_symbols.append((run, size))
        amplitude_bits += size
        run = 0
    if run > 0:
        ac_symbols.append((0, 0))  # EOB: fin de bloque
    return dc_category, ac_symbols, amplitude_bits, zz


def _dct_analyze_image(gray_image, qtable):
    """Estimación didáctica sobre todos los bloques 8x8 de una imagen gris."""
    h, w = gray_image.shape
    reconstructed = np.zeros((h, w), dtype=np.uint8)
    dc_freq = {}
    ac_freq = {}
    dc_extra_bits = 0
    ac_extra_bits = 0
    previous_dc = 0
    block_count = 0

    for y in range(0, h, 8):
        for x in range(0, w, 8):
            block = gray_image[y:y+8, x:x+8].astype(np.float32) - 128.0
            coeff = cv2.dct(block)
            qcoeff = np.rint(coeff / qtable).astype(np.int32)
            dequant = (qcoeff * qtable).astype(np.float32)
            restored = cv2.idct(dequant) + 128.0
            reconstructed[y:y+8, x:x+8] = np.clip(np.rint(restored), 0, 255).astype(np.uint8)

            dc_cat, ac_symbols, _, _ = _dct_block_symbols(qcoeff, previous_dc)
            dc_freq[dc_cat] = dc_freq.get(dc_cat, 0) + 1
            dc_extra_bits += dc_cat
            for symbol in ac_symbols:
                ac_freq[symbol] = ac_freq.get(symbol, 0) + 1
                if symbol != (0, 0) and symbol != (15, 0):
                    ac_extra_bits += symbol[1]
            previous_dc = int(_dct_zigzag8(qcoeff)[0])
            block_count += 1

    dc_lengths = _dct_huffman_lengths(dc_freq)
    ac_lengths = _dct_huffman_lengths(ac_freq)
    dc_huffman_bits = sum(freq * dc_lengths[sym] for sym, freq in dc_freq.items())
    ac_huffman_bits = sum(freq * ac_lengths[sym] for sym, freq in ac_freq.items())
    total_bits = dc_huffman_bits + dc_extra_bits + ac_huffman_bits + ac_extra_bits
    original_bits = int(h * w * 8)
    return {
        "reconstructed": reconstructed,
        "dc_freq": dc_freq, "ac_freq": ac_freq,
        "dc_lengths": dc_lengths, "ac_lengths": ac_lengths,
        "dc_huffman_bits": dc_huffman_bits,
        "ac_huffman_bits": ac_huffman_bits,
        "dc_extra_bits": dc_extra_bits, "ac_extra_bits": ac_extra_bits,
        "estimated_bits": total_bits, "original_bits": original_bits,
        "blocks": block_count,
    }


with t9:
    st.subheader("DCT, cuantificación y codificación Huffman")
    st.write(
        "En esta pestaña vamos a seguir el proceso aplicado a una imagen real del vídeo: "
        "bloques de 8×8, DCT, cuantificación, recorrido zigzag, rachas de ceros y una "
        "estimación de la codificación entrópica."
    )
    st.warning(
        "Simulación didáctica inspirada en el flujo de JPEG. No genera un archivo JPEG ni "
        "reproduce exactamente las tablas de Huffman de un estándar. La estimación omite "
        "cabeceras, tablas, marcadores y otros datos auxiliares."
    )

    dct_frame_idx = st.slider(
        "Selecciona el fotograma que quieres analizar",
        0, len(frames)-1, min(0, len(frames)-1), key="dct_frame_idx"
    )
    dct_gray_full = cv2.cvtColor(frames[dct_frame_idx], cv2.COLOR_RGB2GRAY)
    # Work on a 256x256 grayscale image so the number of blocks and processing time are predictable.
    dct_gray = cv2.resize(dct_gray_full, (256, 256), interpolation=cv2.INTER_AREA)

    base_q = np.array([
        [16,11,10,16,24,40,51,61],
        [12,12,14,19,26,58,60,55],
        [14,13,16,24,40,57,69,56],
        [14,17,22,29,51,87,80,62],
        [18,22,37,56,68,109,103,77],
        [24,35,55,64,81,104,113,92],
        [49,64,78,87,103,121,120,101],
        [72,92,95,98,112,100,103,99],
    ], dtype=np.float32)

    dct_quality = st.slider(
        "Calidad didáctica / intensidad de cuantificación",
        min_value=10, max_value=95, value=60, step=5, key="dct_quality"
    )
    scale_q = 5000 / dct_quality if dct_quality < 50 else 200 - 2*dct_quality
    qtable = np.clip(np.floor((base_q * scale_q + 50) / 100), 1, 255).astype(np.float32)

    with st.spinner("Calculando DCT por bloques y estimando la codificación..."):
        dct_result = _dct_analyze_image(dct_gray, qtable)

    dct_original = dct_result["original_bits"]
    dct_encoded = dct_result["estimated_bits"]
    dct_saving = (1 - dct_encoded / dct_original) * 100 if dct_original else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Imagen original", f"{dct_original:,} bits".replace(",", "."))
    k2.metric("Estimación codificada", f"{dct_encoded:,} bits".replace(",", "."))
    k3.metric("Ahorro estimado", f"{dct_saving:.1f} %")
    k4.metric("Bits/píxel estimados", f"{dct_encoded / (256*256):.3f}")

    st.caption(
        f"Imagen analizada: 256×256 píxeles en escala de grises · "
        f"{dct_result['blocks']} bloques de 8×8 · tabla de cuantificación tipo JPEG."
    )
    if dct_saving >= 0:
        st.success(
            f"En esta estimación, el contenido codificado ocupa un {dct_saving:.1f} % menos "
            "que los píxeles originales sin comprimir."
        )
    else:
        st.info(
            f"En esta imagen y con esta cuantificación, el flujo estimado ocupa "
            f"{abs(dct_saving):.1f} % más que los píxeles originales. Esto puede ocurrir "
            "en una estimación simplificada y recuerda que la DCT no garantiza ahorro."
        )

    st.markdown("#### 1. Imagen original y reconstruida")
    ci1, ci2 = st.columns(2)
    ci1.image(dct_gray, caption="Imagen original en escala de grises (256×256)", width="stretch")
    ci2.image(
        dct_result["reconstructed"],
        caption="Reconstrucción tras DCT inversa y cuantificación",
        width="stretch"
    )

    st.markdown("#### 2. Selecciona un bloque 8×8")
    nblocks = 256 // 8
    bc1, bc2 = st.columns(2)
    block_row = bc1.slider("Fila de bloques", 0, nblocks-1, 0, key="dct_block_row")
    block_col = bc2.slider("Columna de bloques", 0, nblocks-1, 0, key="dct_block_col")
    y0, x0 = block_row * 8, block_col * 8
    selected_pixels = dct_gray[y0:y0+8, x0:x0+8].astype(np.float32) - 128.0
    selected_dct = cv2.dct(selected_pixels)
    selected_q = np.rint(selected_dct / qtable).astype(np.int32)
    selected_restored = np.clip(
        np.rint(cv2.idct((selected_q * qtable).astype(np.float32)) + 128.0), 0, 255
    ).astype(np.uint8)

    m1, m2, m3 = st.columns(3)
    m1.image(dct_gray[y0:y0+8, x0:x0+8], caption="Píxeles originales 8×8", clamp=True, width="stretch")
    m2.image(selected_restored, caption="Bloque reconstruido", clamp=True, width="stretch")
    m3.image(np.uint8(np.clip(np.abs(selected_dct), 0, 255)), caption="Magnitud DCT (visualización)", clamp=True, width="stretch")

    d1, d2 = st.columns(2)
    with d1:
        st.markdown("**Coeficientes DCT**")
        st.dataframe(np.rint(selected_dct).astype(int), hide_index=True, width="stretch")
    with d2:
        st.markdown("**Después de cuantificar**")
        st.dataframe(selected_q, hide_index=True, width="stretch")

    dc_cat, ac_symbols, amp_bits, zigzag_values = _dct_block_symbols(selected_q, 0)
    st.markdown("#### 3. Zigzag y codificación de rachas")
    st.write("Secuencia zigzag de los coeficientes cuantificados:")
    st.code("  ".join(str(v) for v in zigzag_values))
    readable_tokens = [f"({run},{size})" for run, size in ac_symbols]
    st.write("Símbolos AC (ceros consecutivos, categoría del siguiente valor):")
    st.code("  ".join(readable_tokens) if readable_tokens else "Sin coeficientes AC distintos de cero; se utiliza EOB.")
    st.caption(
        "El símbolo (3,2), por ejemplo, indica tres ceros seguidos de un coeficiente "
        "cuya magnitud necesita 2 bits. (0,0) representa EOB: fin del bloque."
    )

    st.markdown("#### 4. Huffman: cómo se asignan los códigos")
    toy_freq = {"A": 8, "B": 4, "C": 2, "D": 1}
    toy_codes = _dct_huffman_codes(toy_freq)
    toy_rows = [
        {"Símbolo": s, "Frecuencia": toy_freq[s], "Código": toy_codes[s],
         "Bits totales": toy_freq[s] * len(toy_codes[s])}
        for s in toy_freq
    ]
    st.table(toy_rows)
    fixed_bits = sum(toy_freq.values()) * 2
    huff_bits = sum(toy_freq[s] * len(toy_codes[s]) for s in toy_freq)
    st.info(
        f"Ejemplo: código fijo de 2 bits por símbolo = {fixed_bits} bits; "
        f"Huffman = {huff_bits} bits. Ahorro del contenido: "
        f"{(1-huff_bits/fixed_bits)*100:.1f} %. No se cuenta el coste de transmitir la tabla."
    )

    st.markdown("#### 5. Estimación de ahorro para toda la imagen")
    dc_bits_total = dct_result["dc_huffman_bits"] + dct_result["dc_extra_bits"]
    ac_bits_total = dct_result["ac_huffman_bits"] + dct_result["ac_extra_bits"]
    summary = [
        {"Parte": "Símbolos DC (Huffman)", "Bits": dct_result["dc_huffman_bits"]},
        {"Parte": "Bits adicionales DC", "Bits": dct_result["dc_extra_bits"]},
        {"Parte": "Símbolos AC (Huffman)", "Bits": dct_result["ac_huffman_bits"]},
        {"Parte": "Bits adicionales AC", "Bits": dct_result["ac_extra_bits"]},
        {"Parte": "Total estimado", "Bits": dct_encoded},
    ]
    st.table(summary)
    st.caption(
        "La estimación se calcula sobre todos los bloques de 8×8 de la imagen. "
        "Se utilizan tablas Huffman construidas a partir de los símbolos de esta misma imagen. "
        "No se incluyen los bits necesarios para transmitir esas tablas, cabeceras ni marcadores; "
        "por tanto, no es el tamaño exacto de un JPEG ni de H.264."
    )
    if dct_saving < 0:
        st.warning("Con esta imagen y ajuste no se obtiene ahorro estimado. Prueba otra zona del vídeo o una cuantificación más intensa.")
    else:
        st.success("El ahorro estimado se debe a la cuantificación y a la codificación de símbolos, no a la DCT aislada.")


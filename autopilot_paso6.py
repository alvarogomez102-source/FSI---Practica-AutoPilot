
import cv2
import numpy as np

VIDEO = "imgs/PracticaAutoPilot.mp4"
VIDEO_SALIDA = "imgs/PracticaAutoPilot_resultado.mp4"

TRAPECIO_REGION_INTERES = [(520, 540), (1180, 540), (800, 285), (560, 285)]

ROI = np.array([TRAPECIO_REGION_INTERES], dtype=np.int32)

Y_ABAJO = 540
Y_ARRIBA = 285
ANGULO_MIN = 20
ANGULO_MAX = 75
DISTANCIA_MAX = 60
SUAVIZADO = 0.7
MAX_PERDIDOS = 15
MARGEN_CARRIL = 30


def preprocesar(frame):
    gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    suave = cv2.GaussianBlur(gris, (5, 5), 0)
    return cv2.Canny(suave, 50, 150)


def aplicar_roi(bordes):
    mascara = np.zeros_like(bordes)
    cv2.fillPoly(mascara, ROI, 255)
    return cv2.bitwise_and(bordes, mascara)


def detectar_segmentos(bordes):
    lineas = cv2.HoughLinesP(
        bordes, 1, np.pi / 180, 30,
        minLineLength=40, maxLineGap=60
    )
    if lineas is None:
        return []
    return lineas.tolist()


def filtrar_derecha(segmentos):
    validos = []

    for x1, y1, x2, y2 in segmentos:
        if x1 == x2:
            continue

        pendiente = (y2 - y1) / (x2 - x1)
        angulo = np.rad2deg(np.arctan(pendiente))

        if ANGULO_MIN < angulo < ANGULO_MAX:
            validos.append((x1, y1, x2, y2))

    return validos


def x_en_altura(x1, y1, x2, y2, y):
    return x1 + (y - y1) * (x2 - x1) / (y2 - y1)


def ajustar_linea(segmentos):
    if not segmentos:
        return None

    xs_abajo = []
    xs_arriba = []

    for x1, y1, x2, y2 in segmentos:
        xs_abajo.append(x_en_altura(x1, y1, x2, y2, Y_ABAJO))
        xs_arriba.append(x_en_altura(x1, y1, x2, y2, Y_ARRIBA))

    x_abajo = min(
        max(
            TRAPECIO_REGION_INTERES[0][0],
            np.mean(xs_abajo)
        ), TRAPECIO_REGION_INTERES[1][0]
    )
    x_arriba = max(
        min(
            TRAPECIO_REGION_INTERES[2][0],
            np.mean(xs_arriba)
        ), TRAPECIO_REGION_INTERES[3][0]
    )

    return x_abajo, x_arriba


def filtrar_cercanos(segmentos, anterior):
    if anterior is None:
        return segmentos

    x_abajo_ant, x_arriba_ant = anterior
    cercanos = []

    for x1, y1, x2, y2 in segmentos:
        x_abajo = x_en_altura(x1, y1, x2, y2, Y_ABAJO)
        x_arriba = x_en_altura(x1, y1, x2, y2, Y_ARRIBA)

        if (
            abs(x_abajo - x_abajo_ant) < DISTANCIA_MAX
            and abs(x_arriba - x_arriba_ant) < DISTANCIA_MAX
        ):
            cercanos.append((x1, y1, x2, y2))

    return cercanos


def suavizar(anterior, actual):
    if anterior is None:
        return actual

    x_abajo = SUAVIZADO * anterior[0] + (1 - SUAVIZADO) * actual[0]
    x_arriba = SUAVIZADO * anterior[1] + (1 - SUAVIZADO) * actual[1]

    return x_abajo, x_arriba

global prev_segmentos
prev_segmentos = 0

def dibujar(frame, segmentos, linea, detectada):
    global prev_segmentos
    capa = frame.copy()

    for x1, y1, x2, y2 in segmentos:
        cv2.line(capa, (x1, y1), (x2, y2), (255, 0, 0), 2)

    cambio_carril = False

    if linea is not None:
        x_abajo, x_arriba = linea

        limite_izq_abajo = TRAPECIO_REGION_INTERES[0][0]
        limite_der_abajo = TRAPECIO_REGION_INTERES[1][0]
        limite_izq_arriba = TRAPECIO_REGION_INTERES[3][0]
        limite_der_arriba = TRAPECIO_REGION_INTERES[2][0]

        limites_margen = (
            (
                (limite_izq_abajo + MARGEN_CARRIL, Y_ABAJO),
                (limite_izq_arriba + MARGEN_CARRIL, Y_ARRIBA)
            ),
            (
                (limite_der_abajo - MARGEN_CARRIL, Y_ABAJO),
                (limite_der_arriba - MARGEN_CARRIL, Y_ARRIBA)
            )
        )
        for inicio_margen, fin_margen in limites_margen:
            distancia = int(np.hypot(
                fin_margen[0] - inicio_margen[0],
                fin_margen[1] - inicio_margen[1]
            ))
            for inicio in range(0, distancia, 20):
                fin = min(inicio + 12, distancia)
                punto_inicio = tuple(
                    int(inicio_margen[coordenada] +
                        (fin_margen[coordenada] - inicio_margen[coordenada]) * inicio / distancia)
                    for coordenada in range(2)
                )
                punto_fin = tuple(
                    int(inicio_margen[coordenada] +
                        (fin_margen[coordenada] - inicio_margen[coordenada]) * fin / distancia)
                    for coordenada in range(2)
                )
                cv2.line(capa, punto_inicio, punto_fin, (0, 0, 255), 2)

        if (
            x_abajo - limite_izq_abajo < MARGEN_CARRIL
            or limite_der_abajo - x_abajo < MARGEN_CARRIL
            or x_arriba - limite_izq_arriba < MARGEN_CARRIL
            or limite_der_arriba - x_arriba < MARGEN_CARRIL
        ):
            cambio_carril = True

        p1 = (int(x_abajo), Y_ABAJO)
        p2 = (int(x_arriba), Y_ARRIBA)

        color = (0, 0, 255) if cambio_carril else (
            (0, 255, 0) if detectada else (0, 200, 255)
        )

        cv2.line(capa, p1, p2, color, 6)

    cv2.polylines(capa, ROI, True, (0, 0, 255), 2)

    texto = "DETECTADA" if detectada else "ESTIMADA"

    cv2.putText(
        capa, texto, (900, 80),
        cv2.FONT_HERSHEY_SIMPLEX, 1.5,
        (255, 255, 255), 3
    )

   
    cv2.putText(
        capa, "Cambio de Carril: " + str(cambio_carril), (70, 120),
        cv2.FONT_HERSHEY_SIMPLEX, 1.5,
        (0, 0, 255), 4
    )

    prev_segmentos = prev_segmentos*0.95 + len(segmentos)*0.05 if segmentos is not None else 0

    cv2.putText(
        capa,
        f"Lineas detectadas: {int(prev_segmentos)}",
        (70, 70),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (0, 0, 255),
        4
    )

    return cv2.addWeighted(frame, 0.4, capa, 0.6, 0)


# ==========================================
# INICIALIZAR VIDEO DE ENTRADA Y SALIDA
# ==========================================

cap = cv2.VideoCapture(VIDEO)

if not cap.isOpened():
    raise RuntimeError(f"No se pudo abrir el video: {VIDEO}")

ancho = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
alto = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 30.0

fourcc = cv2.VideoWriter_fourcc(*"mp4v")

out = cv2.VideoWriter(
    VIDEO_SALIDA,
    fourcc,
    fps,
    (ancho, alto)
)

if not out.isOpened():
    cap.release()
    raise RuntimeError("No se pudo crear el archivo MP4 de salida.")

print("Procesando video...")
print(f"Resolucion: {ancho}x{alto}")
print(f"FPS: {fps}")
print(f"Salida: {VIDEO_SALIDA}")


# ==========================================
# PROCESAMIENTO DE FOTOGRAMAS
# ==========================================

anterior = None
perdidos = 0

try:
    while True:
        ok, frame = cap.read()

        if not ok:
            break

        bordes = aplicar_roi(preprocesar(frame))

        segmentos = filtrar_cercanos(
            filtrar_derecha(detectar_segmentos(bordes)),
            anterior
        )

        actual = ajustar_linea(segmentos)

        if actual is not None:
            anterior = suavizar(anterior, actual)
            perdidos = 0
        else:
            perdidos += 1

            if perdidos > MAX_PERDIDOS:
                anterior = None

        resultado = dibujar(
            frame, segmentos, anterior,
            actual is not None
        )

        # GUARDAR FOTOGRAMA EN EL MP4
        out.write(resultado)

        cv2.imshow(
            "Autopilot",
            cv2.resize(resultado, (960, 540))
        )

        cv2.imshow(
            "Canny ROI",
            cv2.resize(bordes, (480, 270))
        )

        tecla = cv2.waitKey(1) & 0xFF

        # ESC: salir
        if tecla == 27:
            break

finally:
    # LIBERAR RECURSOS
    cap.release()
    out.release()
    cv2.destroyAllWindows()

    print("\nProcesamiento finalizado.")
    print(f"Video guardado en: {VIDEO_SALIDA}")

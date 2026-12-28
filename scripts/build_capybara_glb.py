"""
Capi - generador del avatar 3D (.blend + .glb) con Blender 5.3.

El personaje se esculpe con campos de distancia (SDF) evaluados con numpy y convertidos a
malla con OpenVDB. Eso permite fundir volumenes con suavidad (mofletes, hocico, dedos) y
recortar la ropa con bordes limpios. Las medidas salen de
assets/capybara-cartoon-fullbody.jpg: x = (px - 432) * K, z = (1000 - py) * K.

Uso:
  blender --background --python scripts/build_capybara_glb.py [-- --preview CARPETA]

Ejes de Blender: X = derecha de la imagen, -Y = frente, Z = arriba.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
import openvdb
from mathutils import Euler, Matrix, Vector

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_GLB = ROOT_DIR / "frontend" / "public" / "models" / "capybara.glb"
OUT_BLEND = ROOT_DIR / "assets" / "capybara.blend"
K = 0.00225

# ---------------------------------------------------------------- utilidades SDF


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def ellipsoid(p, c, r, rot=None):
    q = p - np.array(c)
    if rot is not None:
        q = q @ np.array(Euler(rot, "XYZ").to_matrix())
    r = np.array(r)
    k0 = np.linalg.norm(q / r, axis=-1)
    k1 = np.linalg.norm(q / (r * r), axis=-1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-6)


def capsule(p, a, b, ra, rb):
    a, b = np.array(a), np.array(b)
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0.0, 1.0)
    return np.linalg.norm(p - a - t[..., None] * ab, axis=-1) - (ra + (rb - ra) * t)


def mirrored(p):
    """Pliega el espacio: todo lo que se define en +X aparece tambien en -X."""
    q = p.copy()
    q[..., 0] = np.abs(q[..., 0])
    return q


# ---------------------------------------------------------------- cabeza

EYE_X, EYE_Z, EYE_R = 0.205, 1.557, 0.088
EYE_SQUASH = 0.86
MOUTH_W, MOUTH_OPEN, MOUTH_DEPTH = 0.195, 0.105, 0.15
EAR_C = np.array((0.287, 0.03, 1.735))


def head_base(p):
    q = mirrored(p)
    d = ellipsoid(q, (0, 0.0, 1.51), (0.318, 0.315, 0.275))
    d = smin(d, ellipsoid(q, (0, -0.02, 1.33), (0.415, 0.345, 0.262)), 0.16)
    d = smin(d, ellipsoid(q, (0.23, -0.12, 1.33), (0.185, 0.20, 0.17)), 0.12)
    # Puente nasal ancho y hocico cuadrado, lo que distingue a un capibara de un oso
    d = smin(d, ellipsoid(q, (0, -0.25, 1.475), (0.145, 0.215, 0.125)), 0.12)
    d = smin(d, ellipsoid(q, (0, -0.30, 1.375), (0.195, 0.205, 0.155)), 0.09)
    d = smin(d, ellipsoid(q, (0, -0.325, 1.215), (0.185, 0.165, 0.10)), 0.09)
    d = smin(d, ellipsoid(q, (0.088, -0.405, 1.318), (0.112, 0.116, 0.098)), 0.034)
    # Trufa
    d = smin(d, ellipsoid(q, (0, -0.445, 1.452), (0.128, 0.088, 0.072)), 0.045)
    return d


def ray_front(f, x, z, y0=-0.9, y1=0.0):
    ys = np.linspace(y0, y1, 3000)
    pts = np.stack([np.full_like(ys, x), ys, np.full_like(ys, z)], -1)
    return float(ys[np.argmax(f(pts) < 0)])


EYE_Y = ray_front(head_base, EYE_X, EYE_Z) + 0.050
EYE_C = np.array((EYE_X, EYE_Y, EYE_Z))
EYE_HOLE = (0.057, 0.065)
NOSTRIL = (0.072, ray_front(head_base, 0.072, 1.443), 1.443)


def eye_sphere(q, r):
    s = (q - EYE_C) / np.array((EYE_SQUASH, 1.0, 1.0))
    return np.linalg.norm(s, axis=-1) - r


def ear_carve(q):
    return ellipsoid(q, EAR_C + (0.012, -0.050, 0.006), (0.052, 0.040, 0.062), (0, 0.35, 0))


def head_neutral(p):
    q = mirrored(p)
    d = head_base(p)
    ear = ellipsoid(q, EAR_C, (0.083, 0.048, 0.096), (0, 0.35, 0))
    ear = smax(ear, -ear_carve(q), 0.022)
    d = smin(d, ear, 0.035)
    # Cuenca: un reborde que abraza el globo y una abertura ovalada, como un parpado real
    d = smin(d, eye_sphere(q - (0, 0.002, 0.004), EYE_R + 0.015), 0.055)
    d = smax(d, -eye_sphere(q, EYE_R - 0.002), 0.004)
    oval = np.hypot((q[..., 0] - EYE_X - 0.004) / EYE_HOLE[0], (q[..., 2] - EYE_Z) / EYE_HOLE[1])
    hole = np.maximum((oval - 1) * EYE_HOLE[0], q[..., 1] - (EYE_Y - 0.03))
    d = smax(d, -hole, 0.014)
    d = smax(d, -ellipsoid(q, NOSTRIL, (0.026, 0.034, 0.019), (0, -0.35, 0)), 0.016)
    # Hoyuelo en la comisura
    dimple = np.maximum(np.hypot(q[..., 0] - 0.200, q[..., 2] - lip_z(0.200)) - 0.006, -d - 0.008)
    dimple = np.maximum(dimple, q[..., 1] + 0.1)
    d = smax(d, -dimple, 0.016)
    # Surco vertical entre la trufa y la boca
    groove = np.maximum(np.maximum(q[..., 0] - 0.002, np.abs(q[..., 2] - 1.315) - 0.075), -d - 0.006)
    return smax(d, -np.maximum(groove, q[..., 1] + 0.1), 0.012)


def lip_z(x):
    """Linea de la boca: rodea los dos lobulos del hocico y sube hacia los mofletes."""
    a = np.abs(x)
    inner = 1.226 + 0.020 * (0.5 + 0.5 * np.cos(np.pi * np.minimum(a, 0.088) / 0.088))
    outer = 1.226 + 0.116 * (np.maximum(a - 0.088, 0) / 0.107) ** 2
    return np.where(a < 0.088, inner, outer)


def mouth_gap(x):
    return MOUTH_OPEN * np.clip(1.0 - (x / MOUTH_W) ** 2, 0, 1)


def close_mouth(p):
    """Lleva un punto de la pose 'boca abierta' (como se esculpe) a la pose cerrada."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    s, h = lip_z(x), mouth_gap(x)
    jaw = 1.0 - smoothstep(0.0, 0.18, s - h - z)
    jaw = jaw * smoothstep(-0.02, -0.16, y)
    zn = np.where(z > s, z, np.where(z < s - h, z + h * jaw, s))
    zn = np.where(y < -0.10, zn, z)
    out = p.copy()
    out[..., 2] = zn
    return out


def head_sdf(p):
    """Cabeza con la boca abierta; el Basis cerrado se obtiene con close_mouth."""
    f = head_neutral(close_mouth(p))
    x, z = p[..., 0], p[..., 2]
    s, h = lip_z(x), mouth_gap(x)
    slope = np.where(np.abs(x) > 0.088, 2 * 0.116 * (np.abs(x) - 0.088) / 0.107**2, 0)
    band = np.maximum(z - s, s - h - z) / np.sqrt(1 + slope**2)
    depth = MOUTH_DEPTH * np.clip(1 - (x / MOUTH_W) ** 2, 0, 1) ** 0.5
    cavity = np.maximum(band, -f - depth)
    cavity = np.where((np.abs(x) < MOUTH_W) & (p[..., 1] < -0.10), cavity, 1.0)
    return smax(f, -cavity, 0.016)


# ---------------------------------------------------------------- cuerpo

SHOULDER = np.array((0.372, 0.020, 0.960))
ELBOW = np.array((0.535, 0.010, 0.790))
WRIST = np.array((0.655, -0.035, 0.630))


def jaw_space(p):
    """Volumen de la cabeza con la boca abierta; nada del cuerpo debe asomar por dentro."""
    return head_neutral(close_mouth(p))


def torso(p):
    d = ellipsoid(p, (0, 0, 0.50), (0.500, 0.425, 0.350))
    d = smin(d, ellipsoid(p, (0, 0, 0.86), (0.385, 0.325, 0.330)), 0.20)
    return d


def body_sdf(p):
    q = mirrored(p)
    d = torso(p)
    leg = capsule(q, (0.235, 0.0, 0.31), (0.262, -0.01, 0.07), 0.205, 0.095)
    d = smin(d, leg, 0.06)
    foot = ellipsoid(q, (0.262, -0.055, 0.045), (0.110, 0.125, 0.058))
    for dx in (-0.074, 0.0, 0.074):
        toe = ellipsoid(q, (0.268 + dx, -0.170 + abs(dx) * 0.35, 0.036), (0.036, 0.070, 0.041))
        foot = smin(foot, toe, 0.010)
    d = smin(d, foot, 0.045)
    d = smax(d, -p[..., 2], 0.02)
    return np.maximum(d, -(jaw_space(p) + 0.04))


HAND_SCALE = 0.86
ARM_AXIS = (WRIST - ELBOW) / np.linalg.norm(WRIST - ELBOW)


def hand_sdf(p):
    """Mano derecha de la imagen (+X) con un tramo de muneca que entra en el puno."""
    d = arm_shape((p - WRIST) / HAND_SCALE + WRIST) * HAND_SCALE
    return smax(d, -((p - WRIST) @ ARM_AXIS) - 0.055, 0.01)


def sleeve_sdf(p):
    """Manga de camisa con pliegues en el codo y puno abotonado."""
    d = capsule(p, SHOULDER, ELBOW, 0.142, 0.118)
    d = smin(d, capsule(p, ELBOW, WRIST - ARM_AXIS * 0.05, 0.118, 0.088), 0.06)
    t = (p - ELBOW) @ ARM_AXIS
    fold = np.exp(-((t / 0.085) ** 2)) * np.sin(t * 95 + 14 * p[..., 1])
    d = d - 0.0045 * fold
    along = (p - WRIST) @ ARM_AXIS
    d = smax(d, along + 0.055, 0.012)
    cuff = capsule(p, WRIST - ARM_AXIS * 0.2, WRIST + ARM_AXIS * 0.2, 0.089, 0.089)
    cuff = smax(cuff, np.abs(along + 0.030) - 0.034, 0.012)
    return np.minimum(d, cuff)


def arm_shape(p):
    d = capsule(p, SHOULDER, ELBOW, 0.120, 0.098)
    d = smin(d, capsule(p, ELBOW, WRIST, 0.100, 0.072), 0.05)
    palm = WRIST + (0.028, -0.012, -0.045)
    # Dedos en abanico sobre el plano frontal: de frente se cuentan y al saludar se ve la palma
    fan, down = np.array((0.80, 0.0, 0.60)), np.array((0.60, -0.08, -0.80))
    d = smin(d, ellipsoid(p, palm, (0.080, 0.056, 0.082), (0, 0.64, 0)), 0.05)
    for off, ln, splay in ((-0.050, 0.058, -0.30), (0.002, 0.072, 0.0), (0.052, 0.060, 0.30)):
        a = palm + down * 0.045 + fan * off
        d = smin(d, capsule(p, a, a + (down + fan * splay) * ln, 0.031, 0.027), 0.010)
    thumb = palm - fan * 0.050 + (0, -0.020, 0)
    d = smin(d, capsule(p, thumb, thumb - fan * 0.050 + down * 0.022 + (0, -0.020, 0), 0.029, 0.025), 0.016)
    return d


# ---------------------------------------------------------------- ropa


def poly_line(a, xs, ys):
    return np.interp(a, xs, ys)


def polygon2d(u, v, pts):
    """Distancia con signo a un poligono 2D."""
    d = np.full(u.shape, 1e9)
    inside = np.zeros(u.shape, bool)
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        ex, ey = x1 - x0, y1 - y0
        t = np.clip(((u - x0) * ex + (v - y0) * ey) / (ex * ex + ey * ey), 0, 1)
        d = np.minimum(d, np.hypot(u - x0 - t * ex, v - y0 - t * ey))
        cross = (y0 > v) != (y1 > v)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= cross & (u < (x1 - x0) * (v - y0) / (y1 - y0 if y1 != y0 else 1e-9) + x0)
    return np.where(inside, -d, d)


def shell(d, offset, half):
    return np.abs(d - offset) - half


V_BOTTOM, V_SLOPE = 0.775, 0.66


def vest_hem(p):
    a, y = np.abs(p[..., 0]), p[..., 1]
    front = poly_line(a, [0.0, 0.085, 0.30, 0.50], [0.395, 0.345, 0.405, 0.430])
    return front + (0.430 - front) * smoothstep(-0.12, 0.10, y)


def pocket2d(x, z, cx, cz, half, tilt):
    c, n = math.cos(tilt), math.sin(tilt)
    u, v = (x - cx) * c + (z - cz) * n, -(x - cx) * n + (z - cz) * c
    qx, qz = np.abs(u) - half[0], np.abs(v) - half[1]
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0)


BREAST = (0.205, 0.830)


def vest_sdf(p):
    """Chaleco cerrado: escote en V, cruce central, vivos, pinzas y tres bolsillos."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    a, t = np.abs(x), torso(p)
    front = y < 0
    neck = np.where(front, ((z - V_BOTTOM) * V_SLOPE - a) * 0.83, -1.0)
    hem = (vest_hem(p) - z) * 0.93
    hole = (np.hypot((y - 0.02) / 0.150, (z - 0.950) / 0.172) - 1.0) * 0.155
    hole = np.where(a > 0.2, -hole, -1.0)
    edge = np.maximum(np.maximum(neck, hem), hole)
    # Relieves sobre la cara exterior
    bump = 0.0035 * smoothstep(0.0, 0.004, x + 0.030) * smoothstep(0.034, 0.030, x) * (z < V_BOTTOM + 0.05)
    low = pocket2d(a, z, 0.235, 0.545, (0.066, 0.0125), 0.10)
    top = pocket2d(x, z, *BREAST, (0.046, 0.0105), 0.12)
    bump = bump + 0.0075 * smoothstep(0.004, -0.002, np.minimum(low, top))
    groove = smoothstep(0.0035, 0.0, np.abs(edge + 0.017))
    dart = np.where((z > 0.60) & (z < 0.80), np.abs(a - 0.150 - 0.10 * (z - 0.6)), 1.0)
    groove = np.maximum(groove, smoothstep(0.0035, 0.0, dart))
    back = np.abs(x)
    d = np.maximum(np.maximum(t - 0.054 - np.where(front, bump, 0) + 0.0045 * np.where(front, groove, smoothstep(0.0035, 0.0, back)), 0.026 - t), -1)
    d = smax(d, edge, 0.014)
    return smax(d, z - (collar_low(p) + 0.03), 0.01)


def pocket_square_sdf(p):
    x, z = p[..., 0], p[..., 2]
    bx, bz = BREAST
    tip = pocket2d(x, z, bx, bz + 0.012, (0.035, 0.013), 0.12)
    d = smax(np.abs(torso(p) - 0.057) - 0.005, tip, 0.004)
    return np.where(p[..., 1] < 0, d, 1.0)


def shirt_sdf(p):
    z = p[..., 2]
    d = torso(p) - 0.020
    d = smax(d, 0.68 - z, 0.01)
    return np.maximum(smax(d, z - 1.13, 0.01), -(jaw_space(p) + 0.035))


def pants_sdf(p):
    """Pantalon a juego, con raya planchada y vuelta en el tobillo."""
    q = mirrored(p)
    z = p[..., 2]
    base = body_sdf(p)
    crease = 0.004 * smoothstep(0.012, 0.0, np.abs(q[..., 0] - 0.262)) * (p[..., 1] < 0)
    d = smax(base - 0.016 - crease, 0.118 - z, 0.010)
    turnup = smax(base - 0.027, np.abs(z - 0.136) - 0.022, 0.010)
    d = np.minimum(d, turnup)
    return smax(d, z - 0.52, 0.01)


def button_mesh():
    def f(p):
        rad = np.hypot(p[..., 0], p[..., 1])
        d = smax(rad - 0.0205, np.abs(p[..., 2]) - 0.0055, 0.004)
        d = smax(d, -np.maximum(rad - 0.0135, 0.0025 - p[..., 2]), 0.002)
        q = np.abs(p)
        return smax(d, -(np.hypot(q[..., 0] - 0.0048, q[..., 1] - 0.0048) - 0.0021), 0.001)

    return mesh_sdf(f, (-0.025, -0.025, -0.01), (0.025, 0.025, 0.01), 0.0011, 0.12)


BUTTON_Z = (0.725, 0.630, 0.535, 0.440)


def collar_low(p):
    a, y = np.abs(p[..., 0]), p[..., 1]
    front = poly_line(a, [0.0, 0.030, 0.128, 0.33, 0.42], [1.06, 1.050, 0.925, 1.075, 1.105])
    return front + (1.085 - front) * smoothstep(-0.06, 0.06, y)


def collar_base(p):
    d = smin(torso(p), ellipsoid(p, (0, 0.0, 1.10), (0.335, 0.285, 0.17)), 0.07)
    return d


def collar_sdf(p):
    a, y, z = np.abs(p[..., 0]), p[..., 1], p[..., 2]
    sh = shell(collar_base(p), 0.058 - 0.026 * smoothstep(-0.05, 0.25, y), 0.012)
    low = collar_low(p)
    slope = np.where((a < 0.128) & (y < 0), 0.62, 0.85)
    d = smax(sh, (low - z) * slope, 0.014)
    d = smax(d, z - 1.165, 0.014)
    d = np.maximum(d, -(jaw_space(p) + 0.03))
    gap = np.where(y < 0, 0.010 + 0.10 * np.maximum(1.04 - z, 0) - a, -1.0)
    return smax(d, gap, 0.012)


def tie_sdf(p):
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    base = collar_base(p)
    blade2d = polygon2d(x, z, [(-0.034, 0.985), (0.034, 0.985), (0.076, 0.762), (0, 0.682), (-0.076, 0.762)])
    # Se hunde bajo el chaleco al llegar al fondo del escote
    free = smoothstep(0.82, 0.93, z)
    ridge = (0.004 + 0.012 * free) * np.clip(1 - np.abs(x) / 0.07, 0, 1)
    blade = smax(np.abs(base - 0.030 - 0.016 * free) - (0.009 + 0.004 * free + ridge), blade2d, 0.018)
    blade = np.maximum(blade, 0.74 - z)
    knot2d = polygon2d(x, z, [(-0.068, 1.066), (0.068, 1.066), (0.040, 0.968), (-0.040, 0.968)])
    knot = smax(np.abs(base - 0.062) - 0.036, knot2d, 0.030)
    d = np.minimum(blade, knot)
    return np.where(y < 0, d, 1.0)


def brow_sdf(p):
    """Ceja derecha de la imagen: arco amable pegado a la frente."""
    pts = []
    for t in np.linspace(-1, 1, 9):
        x = 0.207 + 0.046 * t
        z = 1.697 - 0.020 * t * t - 0.008 * t
        pts.append((x, ray_front(head_base, x, z) - 0.017, z))
    d = np.full(p.shape[:-1], 1e9)
    for i in range(8):
        r0 = 0.0160 - 0.005 * abs(i / 4 - 1) ** 2
        r1 = 0.0160 - 0.005 * abs((i + 1) / 4 - 1) ** 2
        d = np.minimum(d, capsule(p, pts[i], pts[i + 1], r0, r1))
    return d


def teeth_sdf(p):
    q = mirrored(p)
    y = ray_front(head_base, 0.0, 1.27) + 0.050
    box = np.abs(q - np.array((0.0205, y, 1.222))) - np.array((0.0125, 0.004, 0.022))
    return np.linalg.norm(np.maximum(box, 0), axis=-1) + np.minimum(box.max(-1), 0) - 0.0065


def tongue_sdf(p):
    return ellipsoid(p, (0, -0.375, 1.135), (0.085, 0.085, 0.030), (0.12, 0, 0))


# ---------------------------------------------------------------- malla y color


def srgb(hex_str):
    c = np.array([int(hex_str[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mix(col, target, w):
    return col + (np.asarray(target) - col) * w[:, None]


def decimate(pts, quads, ratio):
    """Quita triangulos donde la superficie es lisa y los conserva en los detalles."""
    mesh = bpy.data.meshes.new("tmp")
    mesh.from_pydata(pts.tolist(), [], quads.tolist())
    obj = bpy.data.objects.new("tmp", mesh)
    bpy.context.collection.objects.link(obj)
    mod = obj.modifiers.new("d", "DECIMATE")
    mod.ratio = ratio
    done = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    done.calc_loop_triangles()
    co = np.empty(len(done.vertices) * 3, np.float32)
    done.vertices.foreach_get("co", co)
    tri = np.empty(len(done.loop_triangles) * 3, np.int32)
    done.loop_triangles.foreach_get("vertices", tri)
    bpy.data.objects.remove(obj, do_unlink=True)
    return co.reshape(-1, 3).astype(float), tri.reshape(-1, 3)


def mesh_sdf(f, lo, hi, voxel, ratio=1.0):
    lo, hi = np.array(lo, float), np.array(hi, float)
    n = np.ceil((hi - lo) / voxel).astype(int) + 1
    axes = [lo[i] + np.arange(n[i]) * voxel for i in range(3)]
    grid_pts = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
    vals = np.concatenate([f(s) for s in np.array_split(grid_pts, max(1, n[0] // 16))])
    grid = openvdb.FloatGrid(1.0)
    grid.copyFromArray(vals.astype(np.float32))
    pts, quads = grid.convertToQuads(0.0)
    pts = pts * voxel + lo
    a, b, c, d = (pts[quads[:, i]] for i in range(4))
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)).sum() + np.einsum("ij,ij->i", a, np.cross(c, d)).sum()
    if vol < 0:
        quads = quads[:, ::-1]
    return decimate(pts, quads, ratio) if ratio < 1 else (pts, quads)


def make_material(name, rough, color=None, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = coat
    # Sin barniz, 0 evita que el exportador active el shader caro de clearcoat
    bsdf.inputs["Coat Roughness"].default_value = 0.05 if coat else 0.0
    if color is None:
        node = nt.nodes.new("ShaderNodeVertexColor")
        node.layer_name = "Col"
        nt.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*srgb(color), 1)
    return mat


def make_object(name, pts, faces, mat, colors=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(np.asarray(pts).tolist(), [], np.asarray(faces).tolist() if not isinstance(faces, list) else faces)
    mesh.update()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if colors is not None:
        layer = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
        colors = np.asarray(colors)
        # El canal alfa guarda el largo del pelo (0 = piel lisa) para el shader de la app
        alpha = np.ones((len(colors), 1)) if colors.shape[1] == 3 else colors[:, 3:]
        rgba = np.concatenate([np.clip(colors[:, :3], 0, 1), alpha], 1)
        layer.data.foreach_set("color", rgba.astype(np.float32).ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def sdf_normals(f, p, e=0.004):
    g = np.stack([f(p + e * np.eye(3)[i]) - f(p - e * np.eye(3)[i]) for i in range(3)], -1)
    return g / np.maximum(np.linalg.norm(g, axis=-1, keepdims=True), 1e-9)


def scene_sdf(p):
    d = np.minimum(head_neutral(p), body_sdf(p))
    q = mirrored(p)
    for f in (vest_sdf, collar_sdf, tie_sdf, shirt_sdf, pants_sdf):
        d = np.minimum(d, f(p))
    return np.minimum(d, np.minimum(hand_sdf(q), sleeve_sdf(q)))


def occlusion(p, n):
    """Oclusion ambiental horneada en el color: da peso y contacto entre piezas."""
    occ = np.zeros(len(p))
    for dist, w in ((0.02, 0.9), (0.045, 0.7), (0.09, 0.5), (0.16, 0.35)):
        occ += w * np.clip(1 - scene_sdf(p + n * dist) / dist, 0, 1)
    return np.clip(occ / 2.45, 0, 1)


def shade_ao(col, p, f, strength=0.55):
    ao = occlusion(p, sdf_normals(f, p))[:, None]
    return col * (1 - ao * strength * np.array([0.80, 1.0, 1.05]))


SHIRT = "#f4f3f0"
FUR, FUR_DARK = srgb("#c98c54"), srgb("#8b5a3c")


def paint_head(p_open, p):
    q = mirrored(p)
    x, y, z = q.T
    col = np.tile(FUR, (len(p), 1))
    col = mix(col, srgb("#cf935a"), smoothstep(1.62, 1.80, z) * 0.6)
    muzzle = np.hypot(x / 0.215, (z - 1.315) / 0.15)
    col = mix(col, srgb("#d39c66"), (1 - smoothstep(0.6, 1.1, muzzle)) * smoothstep(-0.28, -0.40, y))
    nose = np.hypot(x / 0.150, (z - 1.468) / 0.098)
    col = mix(col, srgb("#8d6a5b"), (1 - smoothstep(0.55, 1.12, nose)) * smoothstep(-0.30, -0.42, y))
    nostril = ellipsoid(q, NOSTRIL, (0.026, 0.034, 0.019), (0, -0.35, 0))
    col = mix(col, srgb("#3a221b"), (1 - smoothstep(-0.004, 0.007, nostril)) * (y < -0.3))
    blush = np.linalg.norm((q - np.array((0.315, -0.27, 1.405))) / np.array((0.105, 0.16, 0.082)), axis=-1)
    col = mix(col, srgb("#e0785f"), (1 - smoothstep(0.1, 1.1, blush)) * 0.5)
    ear = ear_carve(q)
    col = mix(col, srgb("#b4705c"), (1 - smoothstep(-0.002, 0.012, ear)) * 0.9)
    eye = eye_sphere(q, EYE_R)
    col = mix(col, srgb("#4a2a1c"), (1 - smoothstep(0.003, 0.013, eye)) * (y < EYE_Y))
    # Surco del labio y comisura
    front = smoothstep(-0.20, -0.28, y)
    line = np.abs(z - lip_z(x))
    col = mix(col, srgb("#6b3a26"), (1 - smoothstep(0.003, 0.013, line)) * (x < 0.198) * front * 0.75)
    dimple = np.hypot(x - 0.200, z - lip_z(0.200))
    col = mix(col, srgb("#7a4529"), (1 - smoothstep(0.004, 0.020, dimple)) * front * 0.4)
    col = mix(col, srgb("#7a4a30"), (1 - smoothstep(0.002, 0.009, x)) * (z > 1.24) * (z < 1.40) * front * 0.7)
    # Interior de la boca (usa la pose abierta, donde la cavidad existe)
    xo, zo = p_open[:, 0], p_open[:, 2]
    s, h = lip_z(xo), mouth_gap(xo)
    inside = (zo < s + 0.004) & (zo > s - h - 0.004) & (h > 0)
    depth = -head_neutral(p)
    col = mix(col, srgb("#5e1f22"), inside * smoothstep(0.004, 0.018, depth))
    fur = 1 - 0.55 * (1 - smoothstep(0.7, 1.3, muzzle)) * smoothstep(-0.25, -0.38, y)
    fur *= smoothstep(0.85, 1.25, nose) * (y < -0.25) + (y >= -0.25)
    fur *= smoothstep(0.006, 0.040, eye) * smoothstep(0.0, 0.03, ear)
    lip = np.where((x < 0.205) & (y < -0.2), smoothstep(0.006, 0.030, line), 1.0)
    fur *= lip * (1 - inside)
    return np.c_[shade_ao(col, p, head_neutral), np.clip(fur, 0, 1)]


def paint_body(p):
    x, y, z = p.T
    col = np.tile(FUR, (len(p), 1))
    half = 0.415 * np.sqrt(np.clip(1 - ((z - 0.56) / np.where(z < 0.56, 0.385, 0.80)) ** 2, 0.0, 1))
    belly = (np.abs(x) - half) + np.where(z < 0.18, 0.2, 0)
    col = mix(col, srgb("#e3bb88"), (1 - smoothstep(-0.030, 0.012, belly)) * smoothstep(-0.02, -0.12, y))
    col = mix(col, FUR_DARK, 1 - smoothstep(0.05, 0.24, z))
    return np.c_[shade_ao(col, p, body_sdf), np.zeros(len(p))]


def paint_arm(p):
    t = (p - WRIST) @ np.array((0.55, -0.12, -0.82))
    col = mix(np.tile(FUR, (len(p), 1)), FUR_DARK, smoothstep(-0.10, 0.09, t))
    return np.c_[shade_ao(col, p, hand_sdf, 0.45), np.zeros(len(p))]


def paint_cloth(p, f, color):
    return shade_ao(np.tile(srgb(color), (len(p), 1)), p, f, 0.5)


# ---------------------------------------------------------------- ojos


def dome(center, r, profile, squash=EYE_SQUASH, segs=48):
    """Revolucion alrededor de -Y. profile = [(angulo, radio_extra, color)]."""
    pts, cols, faces = [], [], []
    for ang, extra, color in profile:
        for s in range(segs):
            a = 2 * math.pi * s / segs
            rr = r + extra
            pts.append((
                center[0] + rr * math.sin(ang) * math.cos(a) * squash,
                center[1] - rr * math.cos(ang),
                center[2] + rr * math.sin(ang) * math.sin(a),
            ))
            cols.append(color)
    for i in range(len(profile) - 1):
        for s in range(segs):
            n = (s + 1) % segs
            faces.append([i * segs + s, i * segs + n, (i + 1) * segs + n, (i + 1) * segs + s])
    faces.append(list(range(segs))[::-1])
    return np.array(pts), faces, np.array(cols)


def eye_profile():
    white, limbal = srgb("#fbf8f4"), srgb("#2a130b")
    iris_out, iris_in, black = srgb("#3f1f10"), srgb("#7d4320"), srgb("#0d0807")
    d = math.radians
    prof = [(d(0.5), 0, black), (d(12), 0, black), (d(26.0), 0, black), (d(26.8), 0, iris_in)]
    prof += [(d(31), 0, (iris_in + iris_out) / 2), (d(36), 0, iris_out), (d(37.5), 0, limbal), (d(39.5), 0, limbal)]
    prof += [(d(40.5), 0, white)] + [(d(a), 0, white) for a in (45, 55, 65, 75, 90, 110, 130)]
    return prof


def lid_mesh(center, upper):
    """Casquete esferico con grosor. Se modela ya cerrado: el borde cae en la mirada."""
    r0, r1 = EYE_R + 0.0012, EYE_R + 0.0045
    edge = math.radians(-14)
    n_el, n_az = 18, 40
    sweep = math.radians(125 if upper else -95)
    rows = []
    for r, rng in ((r1, range(n_el, -1, -1)), (r0, range(0, n_el + 1))):
        for i in rng:
            rows.append((r, edge + sweep * i / n_el))
    pts, faces = [], []
    for r, el in rows:
        for j in range(n_az + 1):
            az = math.radians(-88 + 176 * j / n_az)
            pts.append((
                center[0] + r * math.sin(az) * EYE_SQUASH,
                center[1] - r * math.cos(az) * math.cos(el),
                center[2] + r * math.cos(az) * math.sin(el),
            ))
    w = n_az + 1
    for i in range(len(rows) - 1):
        for j in range(n_az):
            f = [i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j]
            faces.append(f if not upper else f[::-1])
    pts = np.array(pts)
    el = np.repeat([abs(e - edge) for _, e in rows], w)
    col = mix(np.tile(FUR * 0.93, (len(pts), 1)), srgb("#4a2a1c"), 1 - smoothstep(0.02, 0.16, el))
    return pts, faces, col


# ---------------------------------------------------------------- construccion


def mirror_mesh(pts, faces):
    m = np.array(pts, float) * (-1, 1, 1)
    return m, [list(f)[::-1] for f in faces]


def build_meshes():
    fur = make_material("Pelaje", 0.62)
    cloth = make_material("ChalecoAzul", 0.78)
    tie_m = make_material("Corbata", 0.38)
    shirt = make_material("CamisaBlanca", 0.72)
    eye_m = make_material("Ojo", 0.12, coat=1.0)
    spark = make_material("BrilloOjo", 0.2, "#ffffff")
    bsdf = spark.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Emission Color"].default_value = (1, 1, 1, 1)
    bsdf.inputs["Emission Strength"].default_value = 1.0
    brow_m = make_material("Cejas", 0.7, "#54301e")
    lid_m = make_material("Parpados", 0.62)
    teeth_m = make_material("Dientes", 0.3, "#fffaf0")
    tongue_m = make_material("Lengua", 0.45, "#d8696c")
    parts = {}

    p_open, f = mesh_sdf(head_sdf, (-0.48, -0.62, 0.98), (0.48, 0.40, 1.90), 0.0052, 0.15)
    p = close_mouth(p_open)
    head = make_object("Cabeza", p, f, fur, paint_head(p_open, p))
    add_face_keys(head, p, p_open)
    parts["head"] = [head]

    p, f = mesh_sdf(body_sdf, (-0.58, -0.50, -0.03), (0.58, 0.50, 1.24), 0.0095, 0.18)
    parts["body"] = [make_object("Cuerpo", p, f, fur, paint_body(p))]

    for key, name, fn, lo, hi, vox, ratio, mat, paint in (
        ("arm", "Mano", hand_sdf, (0.50, -0.20, 0.42), (0.86, 0.14, 0.76), 0.0055, 0.25, fur, paint_arm),
        ("sleeve", "Manga", sleeve_sdf, (0.18, -0.18, 0.54), (0.80, 0.20, 1.14), 0.0060, 0.16, shirt,
         lambda q: paint_cloth(q, sleeve_sdf, SHIRT)),
    ):
        p, f = mesh_sdf(fn, lo, hi, vox, ratio)
        col = paint(p)
        parts[f"{key}_R"] = [make_object(f"{name}R", p, f, mat, col)]
        m, mf = mirror_mesh(p, f.tolist())
        parts[f"{key}_L"] = [make_object(f"{name}L", m, mf, mat, col)]

    for key, name, fn, lo, hi, vox, ratio, mat, color in (
        ("vest", "Chaleco", vest_sdf, (-0.60, -0.54, 0.32), (0.60, 0.54, 1.15), 0.0048, 0.075, cloth, "#2b3850"),
        ("pants", "Pantalon", pants_sdf, (-0.60, -0.50, 0.08), (0.60, 0.50, 0.55), 0.0065, 0.14, cloth, "#242f44"),
        ("shirt", "Camisa", shirt_sdf, (-0.48, -0.44, 0.66), (0.48, 0.44, 1.15), 0.0080, 0.2, shirt, SHIRT),
        ("collar", "Cuello", collar_sdf, (-0.50, -0.50, 0.88), (0.50, 0.50, 1.24), 0.0055, 0.10, shirt, SHIRT),
        ("tie", "Corbata", tie_sdf, (-0.11, -0.56, 0.70), (0.11, -0.15, 1.11), 0.0040, 0.12, tie_m, "#1c2539"),
        ("square", "Panuelo", pocket_square_sdf, (0.14, -0.56, 0.80), (0.27, -0.10, 0.90), 0.0025, 0.2, shirt, SHIRT),
    ):
        p, f = mesh_sdf(fn, lo, hi, vox, ratio)
        parts[key] = [make_object(name, p, f, mat, paint_cloth(p, fn, color))]

    bp, bf = button_mesh()
    button_m = make_material("Botones", 0.35, "#141c2e")
    parts["buttons"] = []
    for i, bz in enumerate(BUTTON_Z):
        c = np.array((0.0, ray_front(vest_sdf, 0.0, bz), bz))
        n = Vector(sdf_normals(torso, c[None])[0])
        rot = np.array(n.to_track_quat("Z", "Y").to_matrix())
        parts["buttons"].append(make_object(f"Boton{i}", bp @ rot.T + c + np.array(n) * 0.003, bf, button_m))

    for key, name, fn, lo, hi, vox, mat in (
        ("head", "Dientes", teeth_sdf, (-0.06, -0.56, 1.16), (0.06, -0.30, 1.28), 0.0035, teeth_m),
        ("head", "Lengua", tongue_sdf, (-0.11, -0.50, 1.07), (0.11, -0.25, 1.20), 0.0060, tongue_m),
    ):
        po, f = mesh_sdf(fn, lo, hi, vox, 0.25)
        obj = make_object(name, close_mouth(po), f, mat)
        add_face_keys(obj, close_mouth(po), po, only_open=True)
        parts[key].append(obj)

    bp, bf = mesh_sdf(brow_sdf, (0.12, -0.45, 1.62), (0.30, -0.10, 1.76), 0.0042)
    bf = bf.tolist()
    for tag, side in (("L", -1), ("R", 1)):
        c = EYE_C * (side, 1, 1)
        p, f, col = dome(c, EYE_R, eye_profile())
        parts[f"eye_{tag}"] = [make_object(f"Ojo{tag}", p, f, eye_m, col)]
        glints = []
        for gx, gz, gr in ((0.019, 0.024, 0.0135), (-0.017, -0.020, 0.0060)):
            dirv = Vector((gx, -math.sqrt(EYE_R**2 - gx**2 - gz**2), gz)).normalized()
            pts = [tuple(np.array(dirv) * (EYE_R + 0.0022))]
            u = dirv.cross(Vector((0, 0, 1))).normalized()
            v = u.cross(dirv)
            for i in range(28):
                a = 2 * math.pi * i / 28
                e = (dirv * (EYE_R + 0.0012) + u * math.cos(a) * gr + v * math.sin(a) * gr)
                pts.append(tuple(e))
            pts = np.array(pts) * (EYE_SQUASH, 1, 1) + c
            glints.append(make_object(f"Brillo{tag}", pts, [[0, (i + 1) % 28 + 1, i + 1] for i in range(28)], spark))
        parts["head"] += glints
        for up, nm in ((True, "lidU"), (False, "lidD")):
            p, f, col = lid_mesh(c, up)
            parts[f"{nm}_{tag}"] = [make_object(f"{nm}{tag}", p, f, lid_m, col)]
        pts, fs = (bp, bf) if side > 0 else mirror_mesh(bp, bf)
        parts[f"brow_{tag}"] = [make_object(f"Ceja{tag}", pts, fs, brow_m)]
    return parts


def add_face_keys(obj, basis, opened, only_open=False):
    obj.shape_key_add(name="Basis", from_mix=False)

    def key(name, co):
        k = obj.shape_key_add(name=name, from_mix=False)
        k.data.foreach_set("co", np.asarray(co, np.float32).ravel())
        k.value = 0.0

    key("mouthOpen", opened)
    if only_open:
        return
    x, y, z = basis.T
    a, sg = np.abs(x), np.sign(x)
    front = smoothstep(-0.10, -0.24, y)
    mouth = np.exp(-(((z - 1.25) / 0.085) ** 2)) * front

    corner = np.exp(-(((a - 0.195) / 0.075) ** 2) - ((z - 1.325) / 0.07) ** 2) * front
    cheek = np.exp(-(((a - 0.29) / 0.09) ** 2) - ((z - 1.42) / 0.075) ** 2) * front
    d = np.zeros_like(basis)
    d[:, 0] = sg * (0.022 * corner + 0.010 * cheek)
    d[:, 1] = -0.012 * cheek
    d[:, 2] = 0.034 * corner + 0.020 * cheek
    key("mouthSmile", basis + d)

    d = np.zeros_like(basis)
    w = mouth * (1 - smoothstep(0.20, 0.32, a))
    d[:, 0] = -x * 0.34 * w
    d[:, 1] = -0.030 * mouth * np.exp(-((a / 0.12) ** 2))
    key("mouthO", basis + d)

    d = np.zeros_like(basis)
    d[:, 0] = x * 0.13 * w
    d[:, 1] = 0.012 * mouth * np.exp(-((a / 0.14) ** 2))
    key("mouthWide", basis + d)


# ---------------------------------------------------------------- esqueleto y gestos

HEAD_PIVOT = (0.0, 0.04, 1.14)


def build_rig(parts):
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.active_object
    rig.name = "CapiRig"
    eb = rig.data.edit_bones
    for b in list(eb):
        eb.remove(b)

    def bone(name, head, tail, parent=None):
        b = eb.new(name)
        b.head, b.tail = Vector(head), Vector(tail)
        b.parent = eb.get(parent) if parent else None

    bone("Root", (0, 0, 0), (0, 0, 0.12))
    bone("Hips", (0, 0, 0.20), (0, 0, 0.55), "Root")
    bone("Chest", (0, 0, 0.62), (0, 0, 1.05), "Hips")
    bone("Neck", HEAD_PIVOT, (0, 0.04, 1.24), "Chest")
    bone("Head", HEAD_PIVOT, (0, 0.04, 1.70), "Neck")
    for tag, s in (("L", -1), ("R", 1)):
        m = np.array((s, 1, 1))
        hand = WRIST + (0.07, -0.02, -0.12)
        bone(f"UpperArm{tag}", SHOULDER * m, ELBOW * m, "Chest")
        bone(f"ForeArm{tag}", ELBOW * m, WRIST * m, f"UpperArm{tag}")
        bone(f"Hand{tag}", WRIST * m, hand * m, f"ForeArm{tag}")
        c = EYE_C * m
        for nm in ("Eye", "LidU", "LidD"):
            bone(f"{nm}{tag}", c, c + (0, -0.1, 0), "Head")
        bc = np.array((0.207 * s, EYE_Y, 1.69))
        bone(f"Brow{tag}", bc, bc + (0, -0.1, 0), "Head")
        e = (EAR_C + (-0.025, 0, -0.075)) * m
        bone(f"Ear{tag}", e, e + (0.03 * s, 0, 0.12), "Head")
    bpy.ops.object.mode_set(mode="OBJECT")

    def bind(obj, weights):
        for bname, w in weights.items():
            vg = obj.vertex_groups.new(name=bname)
            w = np.broadcast_to(np.asarray(w, float), (len(obj.data.vertices),))
            for i in np.nonzero(w > 1e-3)[0]:
                vg.add([int(i)], float(w[i]), "REPLACE")
        obj.parent = rig
        obj.modifiers.new("Armature", "ARMATURE").object = rig

    def coords(obj):
        co = np.empty(len(obj.data.vertices) * 3, np.float32)
        obj.data.vertices.foreach_get("co", co)
        return co.reshape(-1, 3).astype(float)

    def spine(co):
        root = 1 - smoothstep(0.10, 0.34, co[:, 2])
        chest = smoothstep(0.50, 0.88, co[:, 2])
        return {"Root": root, "Hips": (1 - root) * (1 - chest), "Chest": (1 - root) * chest}

    for key in ("body", "vest", "pants", "shirt", "tie", "square"):
        bind(parts[key][0], spine(coords(parts[key][0])))
    for obj in parts["buttons"]:
        # Un solo peso por boton para que gire rigido con la tela
        w = spine(coords(obj).mean(0, keepdims=True))
        bind(obj, {k: float(v[0]) for k, v in w.items()})
    bind(parts["collar"][0], {"Chest": 1.0})

    for i, obj in enumerate(parts["head"]):
        if i > 0:
            bind(obj, {"Head": 1.0})
            continue
        q = coords(obj)
        w = {}
        for tag, s in (("L", -1), ("R", 1)):
            local = (q * (s, 1, 1) - EAR_C) @ np.array(Euler((0, 0.35, 0)).to_matrix())
            near = 1 - smoothstep(0.9, 1.25, np.linalg.norm(local / (0.09, 0.09, 0.11), axis=1))
            w[f"Ear{tag}"] = near * smoothstep(-0.085, -0.02, local[:, 2])
        w["Head"] = 1 - w["EarL"] - w["EarR"]
        bind(obj, w)

    for tag, s in (("L", -1), ("R", 1)):
        obj = parts[f"arm_{tag}"][0]
        q = coords(obj) * (s, 1, 1)
        ax1 = (WRIST - SHOULDER) / np.linalg.norm(WRIST - SHOULDER)
        hand = smoothstep(-0.04, 0.05, (q - WRIST) @ ax1)
        bind(obj, {f"ForeArm{tag}": 1 - hand, f"Hand{tag}": hand})
        obj = parts[f"sleeve_{tag}"][0]
        fore = smoothstep(-0.085, 0.085, (coords(obj) * (s, 1, 1) - ELBOW) @ ax1)
        bind(obj, {f"UpperArm{tag}": 1 - fore, f"ForeArm{tag}": fore})
        for key, bname in (("eye", "Eye"), ("lidU", "LidU"), ("lidD", "LidD"), ("brow", "Brow")):
            bind(parts[f"{key}_{tag}"][0], {f"{bname}{tag}": 1.0})
    return rig


# Huesos que mueve la app en tiempo real; no llevan fotogramas en los clips.
LIVE_BONES = ("Head", "Eye", "Lid", "Brow")


def animate(rig):
    bones = rig.pose.bones
    rest = {b.name: rig.data.bones[b.name].matrix_local.to_3x3() for b in bones}
    for b in bones:
        b.rotation_mode = "QUATERNION"
    keyed = [b for b in bones if not b.name.startswith(LIVE_BONES)]

    def rot(name, rx=0.0, ry=0.0, rz=0.0):
        """Giro en ejes del mundo. ry > 0 inclina hacia la derecha de la imagen."""
        m = rest[name]
        bones[name].rotation_quaternion = (m.inverted() @ Euler((rx, ry, rz)).to_matrix() @ m).to_quaternion()

    def arm(tag, lift=0.0, fwd=0.0, elbow=0.0, elbow_fwd=0.0, wrist=0.0, twist=0.0):
        """lift separa el brazo del cuerpo; fwd lo lleva al frente (radianes)."""
        s = 1 if tag == "R" else -1
        rot(f"UpperArm{tag}", fwd, -lift * s, twist * s)
        rot(f"ForeArm{tag}", elbow_fwd, -elbow * s, 0)
        rot(f"Hand{tag}", 0, -wrist * s, 0)

    def reset():
        for b in bones:
            b.location, b.scale = (0, 0, 0), (1, 1, 1)
            b.rotation_quaternion = (1, 0, 0, 0)

    REST = dict(lift=-0.24, fwd=-0.05, elbow=-0.18, elbow_fwd=-0.10)

    def breathe(a, amount=1.0):
        b = math.sin(a)
        bones["Chest"].scale = (1 + 0.012 * b * amount, 1 + 0.008 * b * amount, 1 + 0.020 * b * amount)
        bones["Neck"].scale = tuple(1 / v for v in bones["Chest"].scale)

    def ears(l=0.0, r=0.0):
        rot("EarL", 0, -l, 0)
        rot("EarR", 0, r, 0)

    def flick(t, at, width=0.05):
        return math.sin(math.pi * np.clip((t - at) / width, 0, 1)) if at < t < at + width else 0.0

    def idle(t):
        a = 2 * math.pi * t
        breathe(a * 2)
        rot("Hips", 0, 0.022 * math.sin(a), 0)
        rot("Chest", 0, -0.012 * math.sin(a), 0.02 * math.sin(a))
        rot("Neck", 0.02 * math.sin(2 * a + 0.6), 0.030 * math.sin(a + 0.8), 0.04 * math.sin(a))
        for tag, ph in (("L", 0.0), ("R", 0.5)):
            arm(tag, **{**REST, "lift": REST["lift"] + 0.03 * math.sin(2 * a + ph)})
        ears(0.28 * flick(t, 0.30) + 0.2 * flick(t, 0.36), 0.28 * flick(t, 0.72))

    def listening(t):
        a = 2 * math.pi * t
        breathe(a)
        rot("Hips", 0.03, 0.02, 0)
        rot("Chest", 0.07, 0.02, 0)
        nod = max(0.0, math.sin(2 * a)) ** 2
        rot("Neck", 0.02 + 0.06 * nod, 0.13, 0.06)
        arm("L", **REST)
        # Mano junto a la oreja: gesto claro de "te escucho"
        arm("R", lift=0.62, fwd=-0.35, elbow=1.62 + 0.02 * math.sin(a), elbow_fwd=-0.30, wrist=0.25)
        ears(0.10, 0.18 + 0.04 * math.sin(2 * a))

    def talking(t):
        a = 2 * math.pi * t
        breathe(a * 2)
        rot("Hips", 0, 0.025 * math.sin(a), 0)
        rot("Chest", 0.02, 0.02 * math.sin(a + 0.5), 0.05 * math.sin(a))
        rot("Neck", 0.045 * math.sin(3 * a), 0.045 * math.sin(a + 0.4), 0.07 * math.sin(a + 0.2))
        # Las manos se alternan para que no parezca un metronomo
        l = 0.5 + 0.5 * math.sin(a)
        r = 0.5 + 0.5 * math.sin(a + 2.4)
        arm("L", lift=-0.18 + 0.20 * l, fwd=-0.20 - 0.35 * l, elbow=0.05 + 0.45 * l, elbow_fwd=-0.45 - 0.45 * l, wrist=0.25 * math.sin(2 * a))
        arm("R", lift=-0.18 + 0.20 * r, fwd=-0.20 - 0.35 * r, elbow=0.05 + 0.45 * r, elbow_fwd=-0.45 - 0.45 * r, wrist=0.25 * math.sin(2 * a + 1))
        ears(0.05 * math.sin(2 * a), -0.05 * math.sin(2 * a))

    def happy(t):
        # Dos saltos por ciclo con anticipacion, estiramiento y amortiguacion
        u = (t * 2) % 1.0
        air = np.clip((u - 0.22) / 0.56, 0, 1)
        hop = 4 * air * (1 - air)
        crouch = math.sin(math.pi * np.clip(u / 0.22, 0, 1)) + math.sin(math.pi * np.clip((u - 0.78) / 0.22, 0, 1))
        a = 2 * math.pi * t
        m = rest["Root"].inverted()
        bones["Root"].location = m @ Vector((0, 0, 0.15 * hop))
        sq = 1 - 0.075 * crouch + 0.045 * hop
        bones["Root"].scale = (1 / math.sqrt(sq), sq, 1 / math.sqrt(sq))
        rot("Hips", 0, 0.05 * math.sin(a), 0)
        rot("Chest", -0.04, 0.03 * math.sin(a), 0)
        rot("Neck", -0.05 + 0.08 * crouch, 0.09 * math.sin(a), 0)
        w = math.sin(4 * a)
        arm("L", lift=1.45 + 0.15 * hop, fwd=-0.15, elbow=0.55 + 0.22 * w, wrist=0.2 * w)
        arm("R", lift=1.45 + 0.15 * hop, fwd=-0.15, elbow=0.55 - 0.22 * w, wrist=-0.2 * w)
        ears(0.25 * hop, 0.25 * hop)

    def greeting(t):
        a = 2 * math.pi * t
        env = float(smoothstep(0.0, 0.18, t) * (1 - smoothstep(0.80, 1.0, t)))
        breathe(a * 2)
        rot("Hips", 0, -0.04 * env, 0)
        rot("Chest", 0, -0.03 * env, 0)
        rot("Neck", 0.03 * math.sin(2 * a) * env, 0.10 * env, 0)
        arm("L", **REST)
        w = math.sin(2 * math.pi * 4 * t) * env
        up = dict(lift=1.25, fwd=-0.20, elbow=0.95 + 0.32 * w, elbow_fwd=-0.10, wrist=0.22 * w)
        arm("R", **{k: REST.get(k, 0) * (1 - env) + v * env for k, v in up.items()})
        ears(0.12 * env, 0.12 * env)

    rig.animation_data_create()
    for name, frames, fn in (
        ("Idle", 144, idle), ("Listening", 72, listening), ("Talking", 96, talking),
        ("Happy", 48, happy), ("Greeting", 72, greeting),
    ):
        action = bpy.data.actions.new(name)
        rig.animation_data.action = action
        for f in range(0, frames + 1, 2):
            reset()
            fn(f / frames)
            for b in keyed:
                for path in ("location", "rotation_quaternion", "scale"):
                    b.keyframe_insert(path, frame=f)
        track = rig.animation_data.nla_tracks.new()
        track.name = name
        track.strips.new(name, 0, action).name = name
        track.mute = True
        rig.animation_data.action = None
    reset()
    return {"rot": rot, "idle": idle, "listening": listening, "talking": talking, "happy": happy,
            "greeting": greeting, "reset": reset}


# ---------------------------------------------------------------- vistas previas


def render_previews(out, parts, pose):
    out.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x, sc.render.resolution_y = 648, 864
    sc.world = bpy.data.worlds.new("Prev")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.86, 0.90, 0.95, 1)
    bg.inputs["Strength"].default_value = 0.55
    for loc, energy, size in (((-1.6, -3.0, 3.2), 95, 1.8), ((2.6, -2.2, 1.6), 35, 2.0), ((0.5, 2.6, 2.6), 60, 1.5)):
        light = bpy.data.lights.new("L", "AREA")
        light.energy, light.size = energy, size
        o = bpy.data.objects.new("L", light)
        o.location = loc
        o.rotation_euler = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(o)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    head = parts["head"][0]

    def face(lid=0.10, low=0.0, **morphs):
        for tag in "LR":
            pose["rot"](f"LidU{tag}", -(1 - lid) * 0.98)
            pose["rot"](f"LidD{tag}", (1 - low) * 0.62)
        for o in parts["head"]:
            if o.data.shape_keys:
                for kb in o.data.shape_keys.key_blocks[1:]:
                    kb.value = morphs.get(kb.name, 0.0)

    def shot(name, ang=0.0, z=0.954, scale=2.592):
        a = math.radians(ang)
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = scale
        cam.location = (6 * math.sin(a), -6 * math.cos(a), z)
        cam.rotation_euler = (math.pi / 2, 0, a)
        sc.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)

    pose["reset"](); pose["idle"](0.0); face()
    shot("front"); shot("q", 40); shot("side", 90); shot("back", 180)
    shot("face", 0, 1.42, 1.15)
    face(mouthOpen=0.9, mouthSmile=0.4); shot("open", 0, 1.42, 1.15)
    face(mouthOpen=0.6, mouthO=1.0); shot("o", 20, 1.42, 1.15)
    face(lid=1.0, low=1.0, mouthSmile=1.0); shot("blink", 0, 1.42, 1.15)
    face(low=0.5, mouthOpen=0.8, mouthSmile=1.0)
    for nm, t in (("listening", 0.1), ("talking", 0.3), ("happy", 0.25), ("greeting", 0.45)):
        pose["reset"](); pose[nm](t)
        face(mouthOpen=0.0 if nm == "listening" else 0.6, mouthSmile=0.8, low=0.3)
        shot(nm)
    pose["reset"](); face()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 24
    parts = build_meshes()
    rig = build_rig(parts)
    pose = animate(rig)
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    for os in parts.values():
        for o in os:
            print("TRIS", o.name, sum(len(p.vertices) - 2 for p in o.data.polygons))
    print("TRIS", sum(len(p.vertices) - 2 for os in parts.values() for o in os for p in o.data.polygons))
    if "--preview" in args:
        render_previews(Path(args[args.index("--preview") + 1]), parts, pose)
        if "--no-export" in args:
            return
        for o in list(bpy.context.scene.objects):
            if o.type in {"LIGHT", "CAMERA"}:
                bpy.data.objects.remove(o, do_unlink=True)
    pose["reset"]()
    for t in rig.animation_data.nla_tracks:
        t.mute = False
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB), export_format="GLB", export_animations=True,
        export_animation_mode="NLA_TRACKS", export_skins=True, export_morph=True,
        export_morph_normal=True, export_morph_animation=False, export_vertex_color="ACTIVE", export_yup=True,
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), compress=True)
    print("OK", OUT_GLB, OUT_GLB.stat().st_size)


if __name__ == "__main__":
    main()

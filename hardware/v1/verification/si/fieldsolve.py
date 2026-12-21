"""2D electrostatic field solver for PCB trace cross-sections (finite differences).

Solves div(eps grad phi) = 0 on a uniform grid with fixed potentials on conductors and a
grounded outer box, once with the real dielectrics and once in air. The capacitance matrix
follows from the field energy; the inductance matrix from the air solution,
L = mu0 eps0 C0^-1 (quasi-TEM, lossless). Z0 = sqrt(L/C), eps_eff = C/C0.

Used as a cross-check of the closed-form microstrip formulas and for the coupled-line
coefficients that the closed forms do not give (traces on In2 with the plane 1.04 mm away,
broadside In2/B.Cu pairs). Accuracy is a few percent (grid of 10-20 um, finite box).
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

EPS0 = 8.854e-12
MU0 = 4e-7 * np.pi
C_LIGHT = 299792458.0


class Section:
    """Cross-section on a grid. Lengths in mm. y grows upwards; y = 0 is the reference plane."""

    def __init__(self, width, height, dx):
        self.dx = dx
        self.nx = int(round(width / dx)) + 1
        self.ny = int(round(height / dx)) + 1
        self.x0 = -width / 2
        # Cell permittivity (cells between nodes) and conductor index per node (-1 = free,
        # 0 = ground, k >= 1 = signal conductor k).
        self.eps = np.ones((self.ny - 1, self.nx - 1))
        self.cond = -np.ones((self.ny, self.nx), dtype=int)
        self.cond[0, :] = 0
        self.cond[-1, :] = 0
        self.cond[:, 0] = 0
        self.cond[:, -1] = 0
        self.n_sig = 0

    def _ix(self, x):
        return int(round((x - self.x0) / self.dx))

    def _iy(self, y):
        return int(round(y / self.dx))

    def dielectric(self, x1, x2, y1, y2, er):
        self.eps[self._iy(y1):self._iy(y2), max(self._ix(x1), 0):min(self._ix(x2), self.nx - 1)] = er

    def conductor(self, x1, x2, y1, y2, k):
        self.cond[self._iy(y1):self._iy(y2) + 1, max(self._ix(x1), 0):min(self._ix(x2), self.nx - 1) + 1] = k
        self.n_sig = max(self.n_sig, k)

    def _solve(self, eps):
        ny, nx = self.ny, self.nx
        idx = np.arange(ny * nx).reshape(ny, nx)
        # Edge permittivities: horizontal edges (between x neighbours) border the cells above
        # and below; vertical edges border the cells left and right.
        e = np.pad(eps, 1, mode='edge')
        eh = 0.5 * (e[:-1, 1:-1] + e[1:, 1:-1])   # shape (ny, nx-1)
        ev = 0.5 * (e[1:-1, :-1] + e[1:-1, 1:])   # shape (ny-1, nx)
        rows, cols, vals = [], [], []
        for a, b, w in ((idx[:, :-1], idx[:, 1:], eh), (idx[:-1, :], idx[1:, :], ev)):
            a, b, w = a.ravel(), b.ravel(), w.ravel()
            rows += [a, b, a, b]
            cols += [a, b, b, a]
            vals += [w, w, -w, -w]
        K = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(ny * nx,) * 2).tocsr()
        cond = self.cond.ravel()
        free = np.where(cond < 0)[0]
        fixed = np.where(cond >= 0)[0]
        lu = splu(K[free][:, free].tocsc())
        Kfx = K[free][:, fixed]
        phis = []
        for k in range(1, self.n_sig + 1):
            v = (cond[fixed] == k).astype(float)
            phi = np.zeros(ny * nx)
            phi[fixed] = v
            phi[free] = lu.solve(-(Kfx @ v))
            phis.append(phi)
        # Field energy per unit length of a potential vector p: 0.5 eps0 p^T K p (square cells).
        n = self.n_sig
        C = np.zeros((n, n))
        for i in range(n):
            for j in range(n):
                C[i, j] = EPS0 * phis[i] @ (K @ phis[j])
        return C  # F/m

    def solve(self):
        C = self._solve(self.eps)
        C0 = self._solve(np.ones_like(self.eps))
        L = MU0 * EPS0 * np.linalg.inv(C0)
        return C, C0, L


def line_params(C, C0, L):
    """Single-line values (first conductor)."""
    c, c0, l = C[0, 0], C0[0, 0], L[0, 0]
    z0 = np.sqrt(l / c)
    eeff = c / c0
    return {'Z0': z0, 'eps_eff': eeff, 'tpd_ps_per_mm': np.sqrt(l * c) * 1e9, 'C_pF_per_mm': c * 1e9, 'L_nH_per_mm': l * 1e6}


def pair_params(C, C0, L):
    """Coupled-line coefficients of a pair (aggressor 0, victim 1)."""
    cm, c = -C[0, 1], C[1, 1]
    lm, l = L[0, 1], L[1, 1]
    return {'Cm_over_C': cm / c, 'Lm_over_L': lm / l, 'Kb': 0.25 * (cm / c + lm / l), 'Kf_half': 0.5 * (cm / c - lm / l),
            'Cm_pF_per_mm': cm * 1e9, 'Lm_nH_per_mm': lm * 1e6,
            'tpd_ps_per_mm': np.sqrt(L[1, 1] * C[1, 1]) * 1e9}


# --- Stackup of both V1 boards (pcb.py STACKUP, also in the board files) ---------------
T_CU, H_PRE, H_CORE, T_MASK, ER_FR4 = 0.035, 0.2, 1.04, 0.01, 4.5
ER_MASK = 3.5  # Assumption: the board file gives no solder mask permittivity; LPI masks are 3.3-4.0.


def outer_microstrip(widths_gaps, dx=0.005, box=(3.0, 1.6)):
    """Traces on F.Cu or B.Cu over the adjacent inner plane (h = 0.2 mm prepreg), with mask.
    widths_gaps: [w0, g01, w1, ...] in mm, centred on x = 0."""
    s = Section(box[0], box[1], dx)
    s.dielectric(-box[0], box[0], 0, H_PRE, ER_FR4)
    xs, k, x = [], 1, -sum(widths_gaps) / 2
    for i, v in enumerate(widths_gaps):
        if i % 2 == 0:
            s.dielectric(x - T_MASK, x + v + T_MASK, H_PRE, H_PRE + T_CU + T_MASK, ER_MASK)
            xs.append((x, x + v))
        x += v
    s.dielectric(-box[0], box[0], H_PRE, H_PRE + T_MASK, ER_MASK)
    for (a, b) in xs:
        s.conductor(a, b, H_PRE, H_PRE + T_CU, k)
        k += 1
    return s


def in2_lines(widths_gaps, dx=0.01, box=(8.0, 3.4), broadside=None):
    """Traces on In2: the reference plane (In1) is 1.04 mm away through the core; on the other
    side 0.2 mm prepreg, the B.Cu level without a plane, mask and air. The plane is drawn at
    y = 0 (geometry mirrored). broadside=(offset, width) adds a B.Cu trace as last conductor."""
    s = Section(box[0], box[1], dx)
    top = H_CORE + T_CU + H_PRE
    s.dielectric(-box[0], box[0], 0, top, ER_FR4)
    s.dielectric(-box[0], box[0], top, top + T_MASK, ER_MASK)
    k, x = 1, -sum(widths_gaps) / 2
    for i, v in enumerate(widths_gaps):
        if i % 2 == 0:
            s.conductor(x, x + v, H_CORE, H_CORE + T_CU, k)
            k += 1
        x += v
    if broadside:
        off, w = broadside
        s.dielectric(off - w / 2 - T_MASK, off + w / 2 + T_MASK, top, top + T_CU + T_MASK, ER_MASK)
        s.conductor(off - w / 2, off + w / 2, top, top + T_CU, k)
    return s


def bcu_over_broken_in2(widths_gaps, dx=0.01, box=(8.0, 3.4)):
    """B.Cu trace where In2 is missing: the nearest plane is In1 at 0.2 + 1.04 + 0.035 mm."""
    s = Section(box[0], box[1], dx)
    h = H_CORE + T_CU + H_PRE
    s.dielectric(-box[0], box[0], 0, h, ER_FR4)
    s.dielectric(-box[0], box[0], h, h + T_MASK, ER_MASK)
    k, x = 1, -sum(widths_gaps) / 2
    for i, v in enumerate(widths_gaps):
        if i % 2 == 0:
            s.dielectric(x - T_MASK, x + v + T_MASK, h, h + T_CU + T_MASK, ER_MASK)
            s.conductor(x, x + v, h, h + T_CU, k)
            k += 1
        x += v
    return s


# --- Closed-form formulas for the comparison ------------------------------------------
def ipc2141_microstrip(w, h, t, er):
    """IPC-2141 surface microstrip, valid roughly for 0.1 < w/h < 2.0."""
    return 87 / np.sqrt(er + 1.41) * np.log(5.98 * h / (0.8 * w + t))


def ipc2141_embedded(w, h, t, er, h_cover):
    """IPC-2141 embedded microstrip: h to the plane, h_cover = dielectric above the trace."""
    er_e = er * (1 - np.exp(-1.55 * (h + t + h_cover) / h))
    return 60 / np.sqrt(er_e) * np.log(5.98 * h / (0.8 * w + t)), er_e


def hammerstad_jensen(w, h, t, er):
    """Hammerstad-Jensen microstrip with the thickness correction (uncoated)."""
    u = w / h
    if t > 0:
        du1 = t / np.pi / h * np.log(1 + 4 * np.e / (t / h * (1 / np.tanh(np.sqrt(6.517 * u))) ** 2))
        dur = 0.5 * (1 + 1 / np.cosh(np.sqrt(er - 1))) * du1
        u1, ur = u + du1, u + dur
    else:
        u1 = ur = u

    def z01(x):
        f = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / x) ** 0.7528)
        return 60 * np.log(f / x + np.sqrt(1 + 4 / x ** 2))

    def ee(x):
        a = 1 + np.log((x ** 4 + (x / 52) ** 2) / (x ** 4 + 0.432)) / 49 + np.log(1 + (x / 18.1) ** 3) / 18.7
        b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
        return (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / x) ** (-a * b)

    e_eff = ee(ur) * (z01(u1) / z01(ur)) ** 2
    z0 = z01(ur) / np.sqrt(ee(ur))
    return z0, e_eff


if __name__ == '__main__':
    for w in (0.16, 0.2, 0.24):
        p = line_params(*outer_microstrip([w]).solve())
        print('outer', w, {k: round(v, 3) for k, v in p.items()}, 'HJ', [round(x, 2) for x in hammerstad_jensen(w, H_PRE, T_CU, ER_FR4)],
              'IPC', round(ipc2141_microstrip(w, H_PRE, T_CU, ER_FR4), 1))
    p = line_params(*in2_lines([0.16]).solve())
    print('in2', {k: round(v, 3) for k, v in p.items()}, 'IPC emb', ipc2141_embedded(0.16, H_CORE, T_CU, ER_FR4, H_PRE))

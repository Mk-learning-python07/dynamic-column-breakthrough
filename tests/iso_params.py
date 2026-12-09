"""Synthetic isotherm parameter generators shared by the parity tests (same ranges as parity_s2.py)."""
import numpy as np

rng = np.random.default_rng(0)


def seed(s):
    global rng
    rng = np.random.default_rng(s)


def lu(lo, hi):
    return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))


def dh():
    return float(rng.uniform(-45000, -8000))


def basis():
    return str(rng.choice(['bar', 'kPa', 'concM3', 'concL']))


def gen(model):
    bs = basis()
    if model == 'DSL':
        return dict(qsb=lu(.5, 6), b0=lu(1e-9, 1e-3), dHb=dh(), qsd=lu(.1, 4), d0=lu(1e-9, 1e-3), dHd=dh(), _basis=bs)
    if model == 'SSL':
        return dict(qs=lu(.5, 8), b0=lu(1e-9, 1e-3), dH=dh(), _basis=bs)
    if model == 'TOTH':
        return dict(qs=lu(.5, 12), b0=lu(1e-7, 1e-2), dH=dh(), t=rng.uniform(.3, 1.0), _basis=bs)
    if model == 'LINEAR':
        return dict(b0=lu(1e-8, 1e-2), dH=dh(), _basis=bs)
    if model == 'ANTILANG':
        return dict(qs=lu(.1, 3), b0=lu(1e-6, 1e-3), dH=dh(), _basis='bar')
    if model == 'QUAD':
        return dict(qs=lu(.5, 5), b0=lu(1e-8, 1e-3), dH=dh(), c0=lu(1e-14, 1e-6), dH2=dh() * 2, _basis=bs)
    if model == 'SSLF':
        return dict(qs=lu(.5, 8), b0=lu(1e-8, 1e-3), dH=dh(), n=rng.uniform(.4, 1.6), _basis=bs)
    if model == 'DSLF':
        return dict(qsb=lu(.5, 6), b0=lu(1e-8, 1e-3), dHb=dh(), nb=rng.uniform(.4, 1.6),
                    qsd=lu(.1, 4), d0=lu(1e-8, 1e-3), dHd=dh(), nd=rng.uniform(.4, 1.6), _basis=bs)
    if model == 'DSBET':
        return dict(qsb=lu(.5, 4), bS0=lu(1e-7, 1e-3), dHbS=dh(), bL0=lu(1e-7, 1e-4), dHbL=dh(),
                    qsd=lu(.1, 3), dS0=lu(1e-7, 1e-3), dHdS=dh(), dL0=lu(1e-7, 1e-4), dHdL=dh(), _basis='bar')
    if model == 'FREUND':
        return dict(b0=lu(1e-6, 1e-2), dH=dh(), n=rng.uniform(.2, 1.0), _basis=bs)
    if model == 'BET':
        return dict(qs=lu(.5, 6), b0=lu(2, 200), Ps=lu(.5, 50))
    if model == 'TYPEV':
        return dict(qs=lu(.2, 3), b0=lu(1e-8, 1e-3), dH=dh(), qsH=lu(1, 10), kH=lu(1e-6, 1e-2),
                    dHH=dh(), nH=rng.uniform(1.5, 6), _basis=bs)
    if model == 'SIPSH':
        return dict(H=lu(1e-3, 1), qs=lu(.5, 6), b0=lu(1e-8, 1e-3), dH=dh(), n=rng.uniform(.4, 1.6), _basis=bs)
    raise KeyError(model)



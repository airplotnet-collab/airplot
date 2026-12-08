#!/usr/bin/env python3
"""
llj.py - (2026-12-08, CN) the low-level jet (LLJ) worked out once in the tile builds, instead of in every browser.
The same file in both repos: airplotnet-collab/airplot wxtiles/llj.py (ECMWF) and airplotnet-collab/rdps-tiles llj.py (RDPS).

1) fields(...) - per grid point, the same test as wx.html's lljOf():
   core = the strongest wind at 100 m or at a pressure level 150-2,000 m above the ground (970 / 950 / 925 / 900 / 850 hPa,
   whichever the model has); a jet when it is at least 25 kt, at least 10 kt stronger than the 10 m wind, and the first level
   at least 700 m higher (700 hPa when none) is at least 10 kt weaker.
   -> llju / lljv: the jet wind (kt, NaN where no jet), lljh: core height (m above the ground), lljk: core level code
      (1 = 100 m, 2 = 970, 3 = 950, 4 = 925, 5 = 900, 6 = 850 hPa) + 8 when the model has a wind level between 100 m and 850 hPa
      there, llji: surface inversion under it (925 or 850 hPa temperature - 2 m temperature, deg C; >= 2 = decoupled night jet).
2) axes(...) - the jet core lines (GFA style: a double line with an arrowhead, "L LVL JET nnKT"), traced along the ridge of
   jet speed over the whole model grid, so they are the same at every zoom and pan and are not cut at the screen edge.
   -> [{"k": core speed kt, "p": [lat, lon, lat, lon, ...] from upstream to downstream}, ...]
Needs numpy only.
"""
import math
import numpy as np

CODES = {0: 1, 970: 2, 950: 3, 925: 4, 900: 5, 850: 6}   # 0 = the 100 m wind
LEVS = [970, 950, 925, 900, 850, 700]                      # the wind levels looked at, bottom up
ZLEVS = [1000, 970, 950, 925, 900, 850, 700]               # heights used to fill a level's missing height (ln p)
VARS = [("llju", "i1", 1.0, 0.0, "lin"), ("lljv", "i1", 1.0, 0.0, "lin"), ("lljh", "u1", 10.0, 0.0, "lin"),
        ("lljk", "u1", 1.0, 0.0, "lin"), ("llji", "i1", 0.5, 0.0, "lin")]   # appended to the tiles' VARS (the fields before keep their place)
NAMES = [v[0] for v in VARS]


def fields(u10, v10, u100, v100, elev, t2, lev):
    """lev: {p: {"u": kt, "v": kt, "z": m ASL, "t": deg C}} - any key / level may be missing (None or absent).
    Arrays of one shape (any). Returns {llju, lljv, lljh, lljk, llji} float32, NaN where there is no jet."""
    f32 = lambda a: None if a is None else np.asarray(a, np.float32)
    u10, v10, u100, v100, t2 = f32(u10), f32(v10), f32(u100), f32(v100), f32(t2)
    shp = u10.shape
    e = np.nan_to_num(f32(elev) if elev is not None else np.zeros(shp, np.float32))
    nan = np.full(shp, np.nan, np.float32)
    g = lambda p, k: f32(lev.get(p, {}).get(k)) if lev.get(p, {}).get(k) is not None else nan
    s10 = np.hypot(u10, v10)
    # heights of every level; a missing one from the levels around it (linear in ln p), as wxmap / wx.html do
    Z = {p: g(p, "z") for p in ZLEVS}
    def zP(p):
        z = Z[p].copy(); need = ~np.isfinite(z)
        if not need.any(): return z
        za, pa, zb, pb = nan.copy(), nan.copy(), nan.copy(), nan.copy()
        for q in sorted(q for q in ZLEVS if q > p):                   # the nearest level below (higher pressure) with a height
            c = ~np.isfinite(za) & np.isfinite(Z[q]); za = np.where(c, Z[q], za); pa = np.where(c, q, pa)
        for q in sorted((q for q in ZLEVS if q < p), reverse=True):   # the nearest level above with a height
            c = ~np.isfinite(zb) & np.isfinite(Z[q]); zb = np.where(c, Z[q], zb); pb = np.where(c, q, pb)
        with np.errstate(invalid="ignore", divide="ignore"):
            zi = za + (zb - za) * np.log(pa / p) / np.log(pa / pb)
        return np.where(need, zi, z).astype(np.float32)
    L = []
    for p in LEVS:
        u, v = g(p, "u"), g(p, "v")
        if not (np.isfinite(u).any() and np.isfinite(v).any()):
            L.append((p, nan, nan, nan, nan)); continue
        L.append((p, np.hypot(u, v), u, v, zP(p) - e))
    # the core: the strongest of 100 m and the levels (850 hPa and lower) 150-2,000 m above the ground; the first of equals wins
    js, ju, jv, jh, jc = np.hypot(u100, v100), u100.copy(), v100.copy(), np.full(shp, 100.0, np.float32), np.where(np.isfinite(u100), CODES[0], 0).astype(np.float32)
    js = np.where(np.isfinite(js), js, -1.0)
    for p, s, u, v, h in L:
        if p < 850: continue
        with np.errstate(invalid="ignore"):
            c = np.isfinite(s) & (h >= 150) & (h <= 2000) & (s > js)
        js, ju, jv, jh, jc = np.where(c, s, js), np.where(c, u, ju), np.where(c, v, jv), np.where(c, h, jh), np.where(c, CODES[p], jc)
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(s10) & (js >= 25) & (js - s10 >= 10)
    # above: the first level at least 700 m over the core (700 hPa when there is none) must be at least 10 kt weaker
    ab = np.full(shp, np.nan, np.float32); found = np.zeros(shp, bool)
    for p, s, u, v, h in L:
        with np.errstate(invalid="ignore"):
            c = ~found & np.isfinite(s) & np.isfinite(h) & (h >= jh + 700)
        ab = np.where(c, s, ab); found |= c
    ab = np.where(found, ab, L[-1][1])
    with np.errstate(invalid="ignore"):
        ok &= ~(np.isfinite(ab) & (ab > js - 10))
    # the surface inversion under it: 925 hPa (if above the ground), else 850 hPa, minus the 2 m temperature
    inv = nan.copy(); got = np.zeros(shp, bool)
    for p in (925, 850):
        t, z = g(p, "t"), Z[p]
        with np.errstate(invalid="ignore"):
            c = ~got & np.isfinite(t) & np.isfinite(z) & (z - e > 10)
        inv = np.where(c, t - t2, inv); got |= c
    # a wind level between 100 m and 850 hPa here (970 / 950 / 925 / 900 hPa at least 150 m up)? if not, the core may be stronger than shown
    low = np.zeros(shp, bool)
    for p, s, u, v, h in L[:4]:
        with np.errstate(invalid="ignore"):
            low |= np.isfinite(s) & (h >= 150)
    out = {"llju": np.where(ok, ju, np.nan), "lljv": np.where(ok, jv, np.nan), "lljh": np.where(ok, jh, np.nan),
           "lljk": np.where(ok, jc + 8 * low, np.nan), "llji": np.where(ok, inv, np.nan)}
    return {k: a.astype(np.float32) for k, a in out.items()}


def _rdp(P, tol):
    """Douglas-Peucker on [(lat, lon)] (tol in degrees)."""
    if len(P) < 3: return P
    a, b = np.array(P[0]), np.array(P[-1]); d = b - a; n = math.hypot(*d) or 1e-9
    X = np.array(P[1:-1]); dist = np.abs((X[:, 0] - a[0]) * d[1] - (X[:, 1] - a[1]) * d[0]) / n
    i = int(np.argmax(dist))
    if dist[i] <= tol: return [P[0], P[-1]]
    return _rdp(P[:i + 2], tol)[:-1] + _rdp(P[i + 1:], tol)


def axes(spd, u, v, lat_n, lon_w, res, wrap=False, max_n=40, min_core=35.0, step_km=15.0, sep_km=250.0, min_km=350.0):
    """Jet core lines on a regular lat-lon grid: row 0 at latitude lat_n (going south), column 0 at longitude lon_w (going east),
    res degrees apart. spd / u / v: kt, NaN where no jet. wrap = the grid goes all round the globe (columns wrap).
    The same steps as wx.html's jetAxes(): seeds = local speed maxima >= min_core kt, strongest first; from each, walk along the
    wind both ways, nudged onto the speed ridge across it, while the speed stays >= max(25, 0.75 x core); lines closer than
    sep_km to one already kept are dropped (a long one that crosses it is kept)."""
    H, W = spd.shape
    S = np.where(np.isfinite(spd), spd, np.nan).astype(np.float64); U = np.nan_to_num(u).astype(np.float64); V = np.nan_to_num(v).astype(np.float64)
    Sl, Ul, Vl = S.tolist(), U.tolist(), V.tolist()   # plain lists: much faster to index one by one than numpy
    km_lat = 111.2 * res

    def at(A, fi, fj):
        i0, j0 = int(math.floor(fi)), int(math.floor(fj))
        if j0 < 0 or j0 >= H - 1: return float("nan")
        if wrap: i0 %= W; i1 = (i0 + 1) % W
        else:
            if i0 < 0 or i0 >= W - 1: return float("nan")
            i1 = i0 + 1
        a, b = fi - math.floor(fi), fj - j0
        r0, r1 = A[j0], A[j0 + 1]
        q0, q1, q2, q3 = r0[i0], r0[i1], r1[i0], r1[i1]
        return q0 * (1 - a) * (1 - b) + q1 * a * (1 - b) + q2 * (1 - a) * b + q3 * a * b   # NaN in any corner -> NaN (speed)

    # seeds: points >= min_core that no other point within ~60 km beats
    r = max(1, int(round(60.0 / km_lat)))
    P = np.pad(np.nan_to_num(S, nan=-1.0), r, mode="wrap") if wrap else np.pad(np.nan_to_num(S, nan=-1.0), r, mode="constant", constant_values=-1.0)
    if wrap: P[:r, :] = -1.0; P[-r:, :] = -1.0
    mx = np.full(S.shape, -1.0)
    for dj in range(-r, r + 1):
        for di in range(-r, r + 1):
            mx = np.maximum(mx, P[r + dj:r + dj + H, r + di:r + di + W])
    with np.errstate(invalid="ignore"):
        sj, si = np.nonzero((S >= min_core) & (S >= mx))
    order = np.argsort(-S[sj, si]); seeds = [(float(S[sj[k], si[k]]), int(si[k]), int(sj[k])) for k in order]
    used = np.zeros((H, W), bool); tried = np.zeros((H, W), bool); out = []   # tried: cells already walked (a seed there would trace the same line again)
    for core, si, sj in seeds:
        if len(out) >= max_n: break
        if used[sj, si] or tried[sj, si]: continue
        lim = max(25.0, core * 0.75)

        def trace(sg):
            pts = []; fi, fj = float(si), float(sj); seen = {}; back = 0
            for it in range(800):
                sp, uu, vv = at(Sl, fi, fj), at(Ul, fi, fj), at(Vl, fi, fj)
                if not (sp >= lim): break
                c = (int(round(fi)) % W if wrap else int(round(fi)), int(round(fj)))
                if c in seen and it - seen[c] > 6:
                    back += 1
                    if back > 3: break   # back where it was a while ago: going round in a circle (a closed speed maximum)
                seen[c] = it; pts.append((fi, fj))
                lat = lat_n - fj * res; cl = max(0.05, math.cos(math.radians(lat)))
                m = math.hypot(uu, vv)
                if not (m >= 1.0): break   # no wind to follow
                di, dj = sg * uu / m * step_km / (km_lat * cl), -sg * vv / m * step_km / km_lat   # along the wind (rows go south)
                fi += di; fj += dj
                # across the wind, onto the speed ridge
                pi, pj = -dj * 0.5, di * 0.5
                best, bo = at(Sl, fi, fj), 0
                for o in (-3, -2, -1, 1, 2, 3):
                    x = at(Sl, fi + pi * o, fj + pj * o)
                    if x > best: best, bo = x, o
                if bo: fi += pi * bo * 0.5; fj += pj * bo * 0.5
            return pts
        dn, up = trace(1), trace(-1)
        pts = up[::-1] + dn[1:]
        for fi, fj in pts:   # walked: no new seed here, whether the line is kept or not
            j0, i0 = int(round(fj)), int(round(fi))
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    jj, ii = j0 + dj, i0 + di
                    if 0 <= jj < H and (wrap or 0 <= ii < W): tried[jj, ii % W] = True
        if len(pts) < 3: continue
        ll = [(lat_n - fj * res, lon_w + fi * res) for fi, fj in pts]
        length = sum(math.hypot((b[0] - a[0]) * 111.2, (b[1] - a[1]) * 111.2 * math.cos(math.radians(a[0]))) for a, b in zip(ll, ll[1:]))
        if length < min_km: continue
        hit = any(used[int(round(fj)), int(round(fi)) % W if wrap else min(W - 1, max(0, int(round(fi))))] for fi, fj in pts if 0 <= round(fj) < H)
        if hit and length < 2 * min_km: continue
        rr = max(1, int(round(sep_km / km_lat)))
        for fi, fj in pts:
            j0, i0 = int(round(fj)), int(round(fi))
            lat = lat_n - fj * res; ri = min(W // 2, int(round(rr / max(0.1, math.cos(math.radians(lat))))))
            js = slice(max(0, j0 - rr), min(H, j0 + rr + 1))
            if wrap:
                cols = np.arange(i0 - ri, i0 + ri + 1) % W; used[js, cols] = True
            else:
                used[js, max(0, i0 - ri):min(W, i0 + ri + 1)] = True
        # a little smoothing (as the page did), then fewer points
        sm = [((ll[max(0, k - 2)][0] + 2 * p[0] + ll[min(len(ll) - 1, k + 2)][0]) / 4, (ll[max(0, k - 2)][1] + 2 * p[1] + ll[min(len(ll) - 1, k + 2)][1]) / 4) for k, p in enumerate(ll)]
        sm = _rdp(sm, 0.04)
        flat = []
        for la, lo in sm:
            if wrap: lo = (lo + 180) % 360 - 180
            flat += [round(la, 2), round(lo, 2)]
        out.append({"k": int(round(core)), "p": flat})
    return out

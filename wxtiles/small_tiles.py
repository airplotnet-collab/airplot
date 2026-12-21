"""
small_tiles.py - (2026-12-21, CN) the SMALL map tiles for the GFA weather, isobars and total cloud (aviationwx.js, wxmap.html, wx.html).

The full tiles (t/) hold every step and every variable: 5 MB (ECMWF 0.25 deg), 24 MB (RDPS) or 30 MB (ECMWF 9 km) each, unpacked.
To draw one hour the pages needed all of it. The small tiles hold only the variables of the GFA, isobars and cloud, in chunks of steps:

  <out>/s/<c>/<lat0>_<lon0>.bin     chunk c: steps c*stride .. c*stride + stride (the last step is also the first of the next chunk,
                                    so the pages can interpolate between two steps inside one chunk), the same layout as t/:
                                    "APWX" + header + per variable [step][row from north][col from west], then the ground height (int16)
  <out>/o/<c>/<lat0>_<lon0>.bin     (thin > 1) the same, every thin-th grid point: the "overview" for a wide view

meta.json gets "small": {"dir": "s/", "stride", "chunks", "n", "res", "vars", "over": {"dir": "o/", "n", "res"}}. A page that does not
know "small" reads t/ as before. Shared by airplot (wxtiles/build_tiles.py) and rdps-tiles (build_rdps.py): keep the two copies the same.
"""
import gzip, json, os, struct
from concurrent.futures import ThreadPoolExecutor

# what aviationwx.js (GFA weather), wxmap.html (isobars, total cloud, moving wind at the surface) and wx.html read from the map tiles
VARS = ["t2", "td2", "msl", "u10", "v10", "gust", "tcc", "lcc", "mcc", "tp", "sf", "cape", "vis", "u100", "v100",
        "z1000", "r1000", "t1000", "z925", "r925", "t925", "z850", "r850", "t850", "z700", "t700", "r700", "z500", "t500", "r500",
        "z300", "t300", "r300", "fzra", "pl"]

def write(out, all_vars, missing, get, elev, tiles, nsteps, stride, n, res, thin=1, threads=6, log=print):
    """all_vars: the tile variables [(name, type, scale, offset, tr)]; get(name, k0, k1, tile) -> packed array [k1 - k0 + 1][n][n] of one tile;
    elev(tile) -> int16 [n][n] or None; tiles: [(lat0, lon0)]. Returns the "small" entry for meta.json."""
    have = {v[0] for v in all_vars}
    V = [v for v in all_vars if v[0] in VARS and v[0] in have]
    chunks = max(1, -(-(nsteps - 1) // stride))
    sets = [("s/", 1)] + ([("o/", thin)] if thin > 1 else [])
    def one(job):
        d, th, c, (la0, lo0) = job
        k0 = c * stride; k1 = min(nsteps - 1, k0 + stride)
        parts = [get(nm, k0, k1, (la0, lo0))[:, ::th, ::th].tobytes() for nm, *_ in V]
        e = elev((la0, lo0))
        if e is not None: parts.append(e[::th, ::th].tobytes())
        nn = len(range(0, n, th))
        hdr = json.dumps({"lat0": la0, "lon0": lo0, "n": nn, "res": round(res * th, 6), "k0": k0, "k1": k1}).encode()
        b = gzip.compress(struct.pack("<4sI", b"APWX", len(hdr)) + hdr + b"".join(parts), 6)
        p = "%s/%s%d/%d_%d.bin" % (out, d, c, la0, lo0)
        with open(p, "wb") as f: f.write(b)
        return len(b)
    for d, th in sets:
        for c in range(chunks): os.makedirs("%s/%s%d" % (out, d, c), exist_ok=True)
    jobs = [(d, th, c, t) for d, th in sets for c in range(chunks) for t in tiles]
    with ThreadPoolExecutor(threads) as ex: total = sum(ex.map(one, jobs))   # gzip lets go of the GIL: the threads compress at the same time
    log("small tiles: %d files, %.0f MB (%d chunks of %d steps%s)" % (len(jobs), total / 1e6, chunks, stride, ", overview every %d points" % thin if thin > 1 else ""))
    meta = {"dir": "s/", "stride": stride, "chunks": chunks, "n": n, "res": res,
            "vars": [{"name": nm, "type": t, "scale": sc, "offset": off, "tr": tr, "missing": missing[t]} for nm, t, sc, off, tr in V],
            "order": "per variable: [step of the chunk][row from north][col from west]; then elevation int16 [row][col]"}
    if thin > 1: meta["over"] = {"dir": "o/", "n": len(range(0, n, thin)), "res": round(res * thin, 6)}
    return meta

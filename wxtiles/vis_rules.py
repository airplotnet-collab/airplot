"""
Visibility estimated from the model's own fields (ECMWF open data, RDPS and GDPS have none we can use).

(2026-12-23, CN) Rules 2026-12-23a, made from 63,574 model steps (ECMWF and RDPS, 128 airports worldwide, 15 - 22 Dec 2026)
against the METAR at the same hour (airplot-check, rules-2026-12-23a.mjs - the same rule word for word in wxmap.html):
each case gets the category most of its METARs had, or the worse one when that came about 1 time in 3. A 6 SM or 3 SM
marks a case where the next category worse came about 1 time in 4 (the TAF writer shows it as a TEMPO).

  snow - lowers the visibility by itself, no mist needed (mm/h of water: the 3 h total / 3)
    0.05-0.2: 6 SM (4 SM at RH 90 %+, 2 SM at 95 %+);  0.2-0.5: 2 SM;  0.5-1: 1 1/2 SM;  1-2: 1 SM;  2+: 1/2 SM
  rain - alone leaves 6+ SM (light rain was over 5 SM in 3 METARs of 4); 6 SM from 1 mm/h or at RH 90 %+, 4 SM from 4 mm/h;
         lower only with mist, in saturated air (RH 95 %+): 3 SM, 2 SM from 2 mm/h
  no precipitation - 2 m RH (from T and Td) and the 10 m wind
    RH 97 %+: 1/2 SM in calm air (under 5 kt), else 2 SM
    RH 94-97 %: 3 SM calm, 6 SM at 5-10 kt, 4 SM at 10 kt+
    RH 91-94 %: 6 SM calm, 4 SM at 10 kt+
  nothing applies -> 10 SM (shown as 6+)

Against the old rule (2026-11-16: fog at RH 94 % and calm, 5 SM in 0.5 mm/h of rain), on all the steps: flight category on
the visibility alone right 73 -> 78 %; CSI for 5 SM or less 0.21 -> 0.21, under 3 SM 0.14 -> 0.16, under 1 SM 0.11 -> 0.11;
how often it says so against how often it happens: 5 SM or less 1.00 -> 0.64, under 1 SM 2.14 -> 0.89 (the old rule made far
too much fog and too low visibility in rain).
"""
import numpy as np

def rh_pct(t2, td2):
    es = lambda x: np.exp(17.625 * x / (243.04 + x))
    return 100.0 * es(td2) / es(t2)

def vis_sm(t2, td2, wind_kt, tp_3h, sf_3h):
    t2, td2, w = np.asarray(t2, np.float32), np.asarray(td2, np.float32), np.asarray(wind_kt, np.float32)
    tp = np.nan_to_num(np.asarray(tp_3h, np.float32)); sf = np.nan_to_num(np.asarray(sf_3h, np.float32))
    rh = rh_pct(t2, td2)
    rh, w, tp, sf = np.broadcast_arrays(rh, w, tp, sf)
    rain = np.maximum(0, tp - sf) / 3.0; snow = sf / 3.0
    # no precipitation: fog / mist from the humidity and the wind
    dry = np.where(rh >= 97, np.where(w < 5, 0.5, 2.0),
          np.where(rh >= 94, np.where(w < 5, 3.0, np.where(w < 10, 6.0, 4.0)),
          np.where(rh >= 91, np.where(w < 5, 6.0, np.where(w < 10, 10.0, 4.0)), 10.0)))
    # rain: only with mist (saturated air)
    rv = np.where(rh >= 95, np.where(rain >= 2, 2.0, 3.0), np.where(rain >= 4, 4.0, np.where((rain >= 1) | (rh >= 90), 6.0, 10.0)))
    # snow: by its rate
    sv = np.where(snow >= 2, 0.5, np.where(snow >= 1, 1.0, np.where(snow >= 0.5, 1.5, np.where(snow >= 0.2, 2.0, np.where(rh >= 95, 2.0, np.where(rh >= 90, 4.0, 6.0))))))
    v = np.where(snow >= 0.05, sv, np.where(rain >= 0.05, rv, dry))
    return np.where(np.isnan(rh), np.nan, v).astype(np.float32)

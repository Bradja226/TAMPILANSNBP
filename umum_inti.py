"""Inti perhitungan Rasionalisasi Umum (tanpa tampilan): dipakai umum.py dan portal_umum.py.
Berisi perhitungan peluang, rekomendasi prodi per kelompok mapel, dan tautan pribadi per pendaftar."""
import base64
import hashlib
import hmac
import json
import zlib
from urllib.parse import quote

import numpy as np
import pandas as pd
import streamlit as st

import model as m
import tautan

WARNA = {m.Z_BAIK: "#16a34a", m.Z_KOMP: "#f59e0b", m.Z_RISIKO: "#dc2626"}
SARAN_ZONA = {
    m.Z_BAIK: "Peluang terbaik. Layak dikunci sebagai target utama.",
    m.Z_KOMP: "Peluang terbuka, tetapi sebagian besar kandidat gagal. Pasangkan dengan pilihan zona Peluang baik.",
    m.Z_RISIKO: "Peluang sangat kecil. Pertimbangkan prodi lain.",
}


FAKTOR_ALUMNI = 3   # jumlah alumni yang diisi dikalikan 3 dalam perhitungan (PTN maupun jurusan)
KOLOM_CSV = ["pendaftar_id", "urutan", "ptn", "prodi", "jenjang", "mapel1", "nilai1", "mapel2", "nilai2",
             "mapel3", "nilai3", "alumni_ptn", "alumni_jurusan", "keketatan_prodi", "keketatan_kampus"]


def pct(x):
    return f"{x * 100:.2f}%"


def rata_pendukung(nilai):
    """Rata-rata mapel pendukung yang dimiliki. Mapel bernilai 0 dianggap tidak ada. None bila semuanya 0."""
    ada = [float(v) for v in nilai if v is not None and float(v) > 0]
    return float(np.mean(ada)) if ada else None


def hitung(params, komposit, pend, alumni_ptn, alumni_jur, ket_prodi, ket_kampus, pilihan2, cut_a, cut_k):
    args = (params, komposit, pend, alumni_ptn * FAKTOR_ALUMNI, alumni_jur * FAKTOR_ALUMNI,
            ket_prodi, ket_kampus, pilihan2)
    z = float(m.logit(*args))
    p = float(m.prob(z))
    return {"z": z, "p": p, "status": str(m.status(p, cut_a, cut_k)), "args": args}


def rekomendasi_ptn(D, ptn, nilai_mapel, komposit, alm_ptn, cut_a, cut_k, kecuali=None, sembunyikan_anomali=True,
                    alm_jur=None, alm_ptn_map=None, ptn_scope=None):
    """Rekomendasi prodi, dikelompokkan menurut kombinasi mapel pendukung pilihan pendaftar.
    Cakupan PTN: ptn_scope (daftar PTN) bila diberikan, jika tidak SEMUA PTN di database. `ptn` adalah PTN pilihan pendaftar
    (alumni PTN-nya = alm_ptn). Prodi ikut jika mapel pendukungnya termasuk mapel pada pilihan ini DAN memuat minimal satu
    mapel yang dimiliki. Mapel yang tidak dimiliki memakai rata-rata nilai mapel yang dimiliki.
    Alumni PTN lain / jurusan lain tidak diketahui (0) kecuali diisi: alm_ptn_map {ptn: n}, alm_jur {"ptn|prodi": n};
    semuanya dikalikan FAKTOR_ALUMNI. kecuali = (ptn, label prodi) pilihan itu sendiri, disembunyikan."""
    P = D["params"]
    semua = {k for k, v in nilai_mapel.items() if v is not None and not pd.isna(v)}
    milik = {k: float(v) for k, v in nilai_mapel.items() if k in semua and float(v) > 0}
    if not milik:
        return D["prodi"].iloc[0:0].copy()
    pengganti = float(np.mean(list(milik.values())))
    d = D["prodi"]
    if ptn_scope:
        d = d[d["ptn"].isin(list(ptn_scope))]
    d = d.copy()
    d = d[d["mapel_list"].apply(lambda L: bool(L) and set(L) <= semua and bool(set(L) & set(milik)))]
    if kecuali:
        d = d[~((d["ptn"] == kecuali[0]) & (d["prodi"] == kecuali[1]))]
    if sembunyikan_anomali:
        d = d[d["keketatan_prodi"] <= 1]
    if d.empty:
        return d
    d["pend"] = d["mapel_list"].apply(lambda L: float(np.mean([milik.get(x, pengganti) for x in L])))
    pakai = " + ".join(sorted(milik))

    def _label(L):
        dasar = L[0] if len(L) == 1 else "Gabungan: " + " + ".join(sorted(L))
        return dasar if all(x in milik for x in L) else f"{dasar} (memakai nilai {pakai})"
    peta_ptn = {ptn: float(alm_ptn), **{k: float(v) for k, v in (alm_ptn_map or {}).items()}}
    d["alumni_ptn_input"] = d["ptn"].map(peta_ptn).fillna(0.0).astype(float)
    d["alumni_ptn"] = d["alumni_ptn_input"] * FAKTOR_ALUMNI
    d["alumni_input"] = (d["ptn"] + "|" + d["prodi"]).map(alm_jur or {}).fillna(0.0).astype(float)
    d["alumni_jur"] = d["alumni_input"] * FAKTOR_ALUMNI
    d["p1"] = m.prodi_batch(P, d, komposit, d["pend"].to_numpy(), 0)
    d["p2"] = m.prodi_batch(P, d, komposit, d["pend"].to_numpy(), 1)
    d["zona1"] = [str(x) for x in m.status(d["p1"], cut_a, cut_k)]
    d["zona2"] = [str(x) for x in m.status(d["p2"], cut_a, cut_k)]
    d["kelompok"] = d["mapel_list"].apply(_label)
    d["_n"] = d["mapel_list"].apply(len)
    return d.sort_values(["_n", "kelompok", "p1"], ascending=[True, True, False])


def hitung_csv(df, komposit, D, cut_a, cut_k):
    """Hitung peluang semua pilihan dari baris export CSV (peluang sbg Pilihan 1 dan sbg Pilihan 2).
    komposit=None -> pakai kolom `komposit` di CSV per baris. Keketatan diambil dari database PTN & prodi bila
    ditemukan; jika tidak, dari angka (persen) di CSV."""
    P = D["params"]
    rows = []
    for r in df.sort_values("urutan").to_dict("records"):
        pend = rata_pendukung([r.get(f"nilai{i}") for i in (1, 2, 3) if pd.notna(r.get(f"nilai{i}"))])
        alm_ptn = 0 if pd.isna(r["alumni_ptn"]) else float(r["alumni_ptn"])
        alm_jur = 0 if pd.isna(r["alumni_jurusan"]) else float(r["alumni_jurusan"])
        db = D["idx"].get((r["ptn"], f"{r['prodi']} ({r['jenjang']})"))
        if db is not None:
            kp, kk, sumber = float(db["keketatan_prodi"]), float(db["keketatan_kampus"]), "database"
        else:
            kp = 0.0 if pd.isna(r["keketatan_prodi"]) else float(r["keketatan_prodi"]) / 100
            kk = 0.0 if pd.isna(r["keketatan_kampus"]) else float(r["keketatan_kampus"]) / 100
            sumber = "CSV"
        kom = komposit if komposit is not None else r.get("komposit")
        kom = None if kom is None or pd.isna(kom) else float(kom)
        row = {"ID": int(r["pendaftar_id"]), "Nama": r.get("nama", ""), "Nilai komposit": kom, "Urutan": int(r["urutan"]), "PTN": r["ptn"], "Prodi": r["prodi"], "Jenjang": r["jenjang"],
               "Rata-rata pendukung": pend, "Alumni PTN (diisi)": alm_ptn, "Alumni prodi (diisi)": alm_jur,
               "Keketatan prodi (%)": kp * 100, "Keketatan kampus (%)": kk * 100, "Sumber keketatan": sumber}
        if pend is None or kom is None:
            row.update({"Peluang sbg Pilihan 1": np.nan, "Zona P1": "", "Peluang sbg Pilihan 2": np.nan, "Zona P2": ""})
        else:
            a = hitung(P, kom, pend, alm_ptn, alm_jur, kp, kk, 0, cut_a, cut_k)
            b = hitung(P, kom, pend, alm_ptn, alm_jur, kp, kk, 1, cut_a, cut_k)
            row.update({"Peluang sbg Pilihan 1": a["p"] * 100, "Zona P1": a["status"],
                        "Peluang sbg Pilihan 2": b["p"] * 100, "Zona P2": b["status"]})
        rows.append(row)
    return pd.DataFrame(rows)


@st.cache_resource(show_spinner="Memuat database PTN & prodi…")
def muat():
    ptn = m.load_ptn()
    prodi = m.load_prodi(ptn)
    return {"params": m.load_params(), "prodi": prodi, "ptn_list": sorted(ptn["ptn"].unique()),
            "idx": {(r["ptn"], r["prodi"]): r for r in prodi.to_dict("records")},
            "opsi": {k: sorted(g["prodi"]) for k, g in prodi.groupby("ptn")}}


# ---------------------------------------------------------------- tautan pribadi (tanpa penyimpanan)
# Data satu pendaftar dipadatkan ke dalam tautan dan ditandatangani (HMAC) dengan garam rahasia yang sama
# dengan portal SMANIC (Secrets `portal_salt`). Tautan tidak bisa dipalsukan atau diubah isinya.
def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(t):
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def _tanda(body):
    return _b64(hmac.new(tautan._garam(), b"umum:" + body.encode(), hashlib.sha256).digest()[:12])


def buat_token(data):
    body = _b64(zlib.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 9))
    return f"{body}.{_tanda(body)}"


def baca_token(token):
    """Mengembalikan data pendaftar bila tautan sah, atau None."""
    try:
        body, tanda = str(token or "").strip().rsplit(".", 1)
        if not hmac.compare_digest(_tanda(body), tanda):
            return None
        d = zlib.decompressobj()
        mentah = d.decompress(_unb64(body), 200_000)
        return json.loads(mentah.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def url_umum():
    try:
        return str(st.secrets.get("umum_url") or "").strip().rstrip("/")
    except Exception:  # noqa: BLE001
        return ""


def tautan_umum(token):
    base = url_umum()
    return f"{base}/?u={token}" if base else f"?u={token}"


def payload_pendaftar(g, komposit):
    """Ringkas semua pilihan satu pendaftar (baris-baris export CSV) menjadi data tautan."""
    pil = []
    for r in g.sort_values("urutan").to_dict("records"):
        mapel = {}
        for i in (1, 2, 3):
            nm, nl = r.get(f"mapel{i}"), r.get(f"nilai{i}")
            if isinstance(nm, str) and nm.strip() and nl is not None and not pd.isna(nl):
                mapel[nm] = round(float(nl), 2)
        pil.append({"u": int(r["urutan"]), "t": r["ptn"], "p": r["prodi"], "j": r["jenjang"], "m": mapel,
                    "a": 0 if pd.isna(r["alumni_ptn"]) else float(r["alumni_ptn"]),
                    "b": 0 if pd.isna(r["alumni_jurusan"]) else float(r["alumni_jurusan"])})
    nama = g["nama"].iloc[0] if "nama" in g.columns and pd.notna(g["nama"].iloc[0]) else ""
    return {"n": str(nama), "k": round(float(komposit), 4), "l": pil}


def normal_wa(x):
    d = "".join(ch for ch in str(x) if ch.isdigit())
    if d.startswith("0"):
        d = "62" + d[1:]
    elif d.startswith("8"):
        d = "62" + d
    return d


def tabel_tautan(df):
    """Satu baris per pendaftar yang punya nilai komposit: tautan pribadi + tautan kirim WhatsApp."""
    rows = []
    for pid, g in df.groupby("pendaftar_id", sort=False):
        kom = g["komposit"].iloc[0] if "komposit" in g.columns else None
        if kom is None or pd.isna(kom):
            continue
        nama = g["nama"].iloc[0] if "nama" in g.columns and pd.notna(g["nama"].iloc[0]) else ""
        link = tautan_umum(buat_token(payload_pendaftar(g, kom)))
        row = {"ID": int(pid), "Nama": nama, "Tautan": link}
        wa = normal_wa(g["wa"].iloc[0]) if "wa" in g.columns else ""
        if wa:
            row["Kirim lewat WhatsApp"] = f"https://wa.me/{wa}?text=" + quote(
                f"Halo {nama}, ini tautan pribadi rekomendasi prodi SNBP kamu: {link}")
        rows.append(row)
    return pd.DataFrame(rows)


def evaluasi_pilihan(D, pil, komposit, cut_a, cut_k):
    """Peluang satu pilihan pendaftar (dari data tautan) sebagai Pilihan 1 dan Pilihan 2. None bila tak bisa dihitung."""
    pend = rata_pendukung(list(pil["m"].values()))
    row = D["idx"].get((pil["t"], f"{pil['p']} ({pil['j']})"))
    if pend is None or row is None:
        return None
    a = hitung(D["params"], komposit, pend, pil["a"], pil["b"], row["keketatan_prodi"], row["keketatan_kampus"], 0, cut_a, cut_k)
    b = hitung(D["params"], komposit, pend, pil["a"], pil["b"], row["keketatan_prodi"], row["keketatan_kampus"], 1, cut_a, cut_k)
    return {"pend": pend, "row": row, "p1": a["p"], "z1": a["status"], "p2": b["p"], "z2": b["status"]}


def tampil_rekomendasi(D, ptn, nilai_mapel, komposit, alm_ptn, cut_a, cut_k, kecuali, kunci, filt, topn=None):
    """Rekomendasi prodi di seluruh PTN (tanpa batas jumlah; topn diabaikan), per kelompok mapel. Kolom 'Alumni PTN' dan 'Alumni prodi ini' bisa diisi;
    peluang dihitung ulang (jumlah yang diisi dikalikan FAKTOR_ALUMNI). `kecuali` = label prodi pilihan di PTN `ptn`.
    Mengembalikan tabel hasil (untuk unduhan) atau None."""
    sj, sp = f"alj_{kunci}", f"alp_{kunci}"
    alj = st.session_state.setdefault(sj, {})
    alp = st.session_state.setdefault(sp, {})
    pilih_ptn = st.multiselect("Batasi ke PTN tertentu (kosong = semua PTN)", D["ptn_list"], key=f"scope_{kunci}",
                               placeholder="Semua PTN")
    rek = rekomendasi_ptn(D, ptn, nilai_mapel, komposit, alm_ptn, cut_a, cut_k, kecuali=(ptn, kecuali), alm_jur=alj,
                          alm_ptn_map=alp, ptn_scope=pilih_ptn or None)
    if rek.empty:
        st.info("Tidak ada prodi yang cocok dengan mapel pendukungnya.")
        return None
    if filt == m.FILTER_BAIK:
        rek = rek[rek["zona1"] == m.Z_BAIK]
    elif filt == m.FILTER_BAIK_KOMP:
        rek = rek[rek["zona1"].isin([m.Z_BAIK, m.Z_KOMP])]
    if rek.empty:
        st.info("Belum ada rekomendasi pada filter ini. Pilih 'Semua' untuk melihat seluruh prodi.")
        return None
    st.caption(f"Rekomendasi mencakup **seluruh PTN** di database. Isi **Alumni PTN** (jumlah alumni sekolah yang lolos ke PTN itu) "
               f"dan **Alumni prodi ini** bila kamu tahu; peluang dihitung ulang (jumlah dikalikan {FAKTOR_ALUMNI} dalam model). "
               "Kosong = 0, jadi PTN lain yang alumninya belum diisi biasanya tampak lebih rendah dari kenyataan. "
               "Mengubah Alumni PTN pada satu baris berlaku untuk semua prodi di PTN itu.")
    t = rek.assign(p1=rek["p1"] * 100, p2=rek["p2"] * 100, keketatan_prodi=rek["keketatan_prodi"] * 100)
    kol = {"ptn": "PTN", "prodi": "Prodi", "jenjang": "Jenjang", "alumni_ptn_input": "Alumni PTN",
           "alumni_input": "Alumni prodi ini", "pend": "Rata-rata pendukung", "keketatan_prodi": "Keketatan prodi (%)",
           "p1": "Peluang sbg Pilihan 1 (%)", "zona1": "Zona P1", "p2": "Peluang sbg Pilihan 2 (%)", "zona2": "Zona P2"}
    EDIT = ["Alumni PTN", "Alumni prodi ini"]
    cfg = {c: st.column_config.NumberColumn(format="%.2f") for c in
           ("Rata-rata pendukung", "Keketatan prodi (%)", "Peluang sbg Pilihan 1 (%)", "Peluang sbg Pilihan 2 (%)")}
    for c in EDIT:
        cfg[c] = st.column_config.NumberColumn(min_value=0, max_value=1000, step=1, format="%d")
    perubahan_jur, perubahan_ptn = {}, {}
    for i, (kel, grup) in enumerate(t.groupby("kelompok", sort=False)):
        g = grup   # tanpa batas jumlah
        with st.expander(f"{kel} ({len(g)} prodi)", expanded=i == 0):
            ed = st.data_editor(g[list(kol)].rename(columns=kol), hide_index=True, use_container_width=True,
                                column_config=cfg, key=f"ed_{kunci}_{i}", disabled=[v for v in kol.values() if v not in EDIT])
            for (pt, prodi), a_ptn, a_jur, awal_ptn, awal_jur in zip(
                    zip(g["ptn"], g["prodi"]), ed["Alumni PTN"], ed["Alumni prodi ini"],
                    g["alumni_ptn_input"], g["alumni_input"]):
                a_ptn = 0.0 if pd.isna(a_ptn) else float(a_ptn)
                a_jur = 0.0 if pd.isna(a_jur) else float(a_jur)
                if abs(a_jur - awal_jur) > 1e-9:
                    perubahan_jur[f"{pt}|{prodi}"] = a_jur
                if abs(a_ptn - awal_ptn) > 1e-9:
                    perubahan_ptn[pt] = a_ptn
    if perubahan_jur or perubahan_ptn:
        alj.update(perubahan_jur)
        alp.update(perubahan_ptn)
        st.rerun()
    return t[["kelompok"] + list(kol)].rename(columns={**kol, "kelompok": "Kelompok"})

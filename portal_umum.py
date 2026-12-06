"""Halaman pribadi satu pendaftar (Rasionalisasi Umum). Dibuka lewat tautan ?u=<token>.
Isi tautan ditandatangani, jadi hanya tautan asli yang bisa dibuka. Tidak memakai penyimpanan."""
import pandas as pd
import streamlit as st

import model as m
from umum_inti import SARAN_ZONA, WARNA, baca_token, evaluasi_pilihan, muat, pct, rekomendasi_ptn


def tampil_portal(token):
    st.set_page_config(page_title="Rekomendasi SNBP kamu", page_icon="🎓", layout="centered",
                       initial_sidebar_state="collapsed")
    st.markdown("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none}</style>",
                unsafe_allow_html=True)
    data = baca_token(token)
    if not data:
        st.title("🎓 Rekomendasi SNBP")
        st.error("Tautan tidak valid atau sudah diubah. Minta tautan baru ke admin.")
        return
    D = muat()
    cut_a, cut_k = D["params"]["cut_aman"], D["params"]["cut_kompetitif"]
    komposit = float(data["k"])
    st.title("🎓 Rekomendasi SNBP")
    st.markdown(f"**{data.get('n') or 'Pendaftar'}** · nilai komposit **{komposit:.2f}**")

    pils = data["l"]
    st.subheader("Pilihan kamu saat ini")
    rows = []
    for p in pils:
        ev = evaluasi_pilihan(D, p, komposit, cut_a, cut_k)
        if ev is None:
            rows.append({"Pilihan": p["u"], "PTN": p["t"], "Prodi": p["p"], "Peluang": None, "Zona": "Tidak dapat dihitung"})
            continue
        pk, zk = (ev["p1"], ev["z1"]) if p["u"] == 1 else (ev["p2"], ev["z2"])
        rows.append({"Pilihan": p["u"], "PTN": p["t"], "Prodi": f"{p['p']} ({p['j']})", "Peluang": pk * 100, "Zona": zk})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={"Peluang": st.column_config.NumberColumn("Peluang (%)", format="%.2f")})

    st.subheader("Rekomendasi prodi di PTN yang sama")
    st.caption("Dikelompokkan menurut mapel pendukung yang kamu miliki: tiap mapel sendiri, lalu gabungannya.")
    pilih = st.selectbox("Lihat rekomendasi untuk", range(len(pils)),
                         format_func=lambda i: f"Pilihan {pils[i]['u']}: {pils[i]['p']} - {pils[i]['t']}")
    p = pils[pilih]
    if not p["m"] or not any(v > 0 for v in p["m"].values()):
        st.warning("Pilihan ini tidak punya nilai mapel pendukung, jadi rekomendasi tidak bisa dihitung.")
    else:
        st.caption("Mapel pendukung: " + ", ".join(f"{k} ({v:g})" for k, v in p["m"].items() if v > 0))
        filt = st.radio("Tampilkan", [m.FILTER_BAIK_KOMP, m.FILTER_BAIK, m.FILTER_SEMUA], horizontal=True)
        rek = rekomendasi_ptn(D, p["t"], p["m"], komposit, p["a"], cut_a, cut_k, kecuali=f"{p['p']} ({p['j']})")
        if rek.empty:
            st.info("Tidak ada prodi lain di PTN ini yang cocok dengan mapel pendukungmu.")
        else:
            if filt == m.FILTER_BAIK:
                rek = rek[rek["zona1"] == m.Z_BAIK]
            elif filt == m.FILTER_BAIK_KOMP:
                rek = rek[rek["zona1"].isin([m.Z_BAIK, m.Z_KOMP])]
            if rek.empty:
                st.info("Belum ada rekomendasi pada filter ini. Pilih 'Semua' untuk melihat seluruh prodi.")
            kol = {"prodi": "Prodi", "jenjang": "Jenjang", "keketatan_prodi": "Keketatan prodi (%)",
                   "p1": "Peluang Pilihan 1 (%)", "zona1": "Zona P1", "p2": "Peluang Pilihan 2 (%)", "zona2": "Zona P2"}
            t = rek.assign(p1=rek["p1"] * 100, p2=rek["p2"] * 100, keketatan_prodi=rek["keketatan_prodi"] * 100)
            fmt = {c: st.column_config.NumberColumn(format="%.2f") for c in
                   ("Keketatan prodi (%)", "Peluang Pilihan 1 (%)", "Peluang Pilihan 2 (%)")}
            for kel, grup in t.groupby("kelompok", sort=False):
                with st.expander(f"{kel} ({len(grup)} prodi)", expanded=True):
                    st.dataframe(grup.head(15)[list(kol)].rename(columns=kol), hide_index=True,
                                 use_container_width=True, column_config=fmt)

    with st.expander("Cara membaca tabel"):
        st.markdown("- **Peluang Pilihan 1**: peluang lolos jika prodi itu kamu taruh di Pilihan 1.\n"
                    "- **Peluang Pilihan 2**: jika ditaruh di Pilihan 2 (ada penalti).\n"
                    "- **Keketatan prodi**: daya tampung dibanding peminat; makin besar makin longgar.\n"
                    f"- Zona: {m.Z_BAIK} (≥ {cut_a*100:.0f}%), {m.Z_KOMP} (≥ {cut_k*100:.1f}%), {m.Z_RISIKO} di bawahnya.\n"
                    "- Ini perkiraan statistik, bukan jaminan.")

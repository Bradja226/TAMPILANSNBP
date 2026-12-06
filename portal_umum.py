"""Halaman pribadi satu pendaftar (Rasionalisasi Umum). Dibuka lewat tautan ?u=<token>.
Isi tautan ditandatangani, jadi hanya tautan asli yang bisa dibuka. Tidak memakai penyimpanan."""
import pandas as pd
import streamlit as st

import model as m
from umum_inti import baca_token, evaluasi_pilihan, muat, tampil_rekomendasi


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
        tampil_rekomendasi(D, p["t"], p["m"], komposit, p["a"], cut_a, cut_k, f"{p['p']} ({p['j']})",
                           f"portal_{pilih}", filt, 15)

    with st.expander("Cara membaca tabel"):
        st.markdown("- **Peluang Pilihan 1**: peluang lolos jika prodi itu kamu taruh di Pilihan 1.\n"
                    "- **Peluang Pilihan 2**: jika ditaruh di Pilihan 2 (ada penalti).\n"
                    "- **Keketatan prodi**: daya tampung dibanding peminat; makin besar makin longgar.\n"
                    f"- Zona: {m.Z_BAIK} (≥ {cut_a*100:.0f}%), {m.Z_KOMP} (≥ {cut_k*100:.1f}%), {m.Z_RISIKO} di bawahnya.\n"
                    "- Ini perkiraan statistik, bukan jaminan.")

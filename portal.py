"""PORTAL SISWA — halaman pribadi per siswa lewat tautan berkode (?k=...).
Hanya menampilkan data SATU siswa. Tanpa kode yang benar, tidak ada data yang tampil."""
import pandas as pd
import streamlit as st

import model as m
import batas_ui
import storage
import tautan
from exportxl import tombol_xlsx
from rek_kelompok import LAIN, baca_mapel, kelompokkan, rekomendasi_per_mapel

# Tautan pribadi pendaftar Umum (?u=...) ditangani halaman terpisah; tautan siswa SMANIC (?k=...) tetap seperti biasa.
if st.query_params.get("u"):
    from portal_umum import tampil_portal
    tampil_portal(st.query_params.get("u"))
    st.stop()

st.set_page_config(page_title="Rekomendasi Prodi SNBP", page_icon="🎓", layout="wide", initial_sidebar_state="collapsed")
st.markdown("<style>.block-container{padding-top:2rem;max-width:1200px;}</style>", unsafe_allow_html=True)
IKON = {m.Z_BAIK: "🟢", m.Z_KOMP: "🟡", m.Z_RISIKO: "🔴", "": ""}
ARTI = {m.Z_BAIK: "peluang terbaik (± separuh lolos pada data 2026)", m.Z_KOMP: "peluang terbuka (± 9% lolos), sebaiknya dipasangkan dengan pilihan peluang baik",
        m.Z_RISIKO: "peluang sangat kecil (± 2% lolos)"}


@st.cache_resource(show_spinner="Memuat data…")
def muat_ref():
    return m.Ref()


R = muat_ref()
CUT_A, CUT_K = R.params["cut_aman"], R.params["cut_kompetitif"]

st.title("🎓 Rekomendasi Prodi SNBP")
no = tautan.cari_siswa(st.query_params.get("k", ""), R.siswa)
if no is None:
    st.info("Tautan ini tidak valid atau sudah tidak berlaku. Silakan minta tautan pribadi kepada guru BK.")
    st.stop()

SIS = R.siswa[R.siswa["no"] == no].iloc[0]
c1, c2, c3 = st.columns(3)
c1.metric("Nama", SIS["nama"].title())
c2.metric("Kelas", SIS["kelas"])
c3.metric("Nilai komposit", f"{SIS['nilai_komposit']:.2f}")


def _lst(s):
    return [x for x in str(s).split("|") if x]


def aman_baca(fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        st.error(f"⚠️ Gagal memuat data: {e}")
        return default


tab_rekom, tab_batas = st.tabs(["📌 Rekomendasi untuk kamu", "🚦 Batas pendaftar PTN"])

with tab_rekom:
    # ------------------------------------------------------------------ pilihan siswa saat ini
    rec_pil = aman_baca(storage.baca, {}).get(int(no))
    if rec_pil:
        baris = []
        for k, jud, p2 in (("1", "Pilihan 1", 0), ("2", "Pilihan 2", 1)):
            r = m.evaluasi(R, SIS, rec_pil.get(f"ptn{k}"), rec_pil.get(f"prodi{k}"), rec_pil.get(f"nilai{k}"), p2, CUT_A, CUT_K)
            if r:
                baris.append({"Pilihan": jud, "PTN": r["row"]["ptn"], "Program Studi": r["row"]["prodi"],
                              "Mapel Pendukung": r["row"]["jenis_mapel"] if isinstance(r["row"]["jenis_mapel"], str) else "-",
                              "Peluang (%)": r["p"] * 100, "Status": f"{IKON[r['status']]} {r['status']}"})
        if baris:
            st.subheader("Pilihan kamu saat ini")
            st.dataframe(pd.DataFrame(baris), hide_index=True, column_config={
                "Peluang (%)": st.column_config.NumberColumn(format="%.1f"),
                "PTN": st.column_config.TextColumn(width="large"), "Program Studi": st.column_config.TextColumn(width="large"),
                "Mapel Pendukung": st.column_config.TextColumn(width="medium")})

    # ------------------------------------------------------------------ daftar rekomendasi
    st.subheader("Daftar rekomendasi untuk kamu")
    daftar = sorted([r for r in aman_baca(storage.baca_rek, []) if r["no"] == int(no)], key=lambda r: r["id"], reverse=True)
    if not daftar:
        st.info("Belum ada daftar rekomendasi. Guru BK akan menambahkannya — silakan cek lagi nanti.")


    def tampil_daftar(rec):
        nilai_map = baca_mapel(rec["mapel"], rec["nilai"])   # {mapel: nilai}; daftar lama: satu nilai untuk semua
        acuan = list(nilai_map)
        d, _ = rekomendasi_per_mapel(m, R, SIS, nilai_map, CUT_A, CUT_K, bool(rec["sembunyi"]))
        d = m.saring_rek(d, rec["sumber"], rec["status_filter"], _lst(rec["jenjang"]), _lst(rec["provinsi"]),
                         _lst(rec["ptn"]), rec["cari"])
        st.caption("Mapel pendukung: **" + (", ".join(f"{k} {'-' if v is None else format(v, 'g')}" for k, v in nilai_map.items()) or "-") + "** · "
                   f"diurutkan menurut peluang sebagai **{rec['sumber']}** · filter: {m.nama_filter(rec['status_filter'])}")
        if rec["catatan"]:
            st.info(rec["catatan"])
        cari = st.text_input("Cari prodi / PTN / mapel di daftar ini", key=f"cari_{rec['id']}", placeholder="mis. teknik, IPB, Biologi")
        if cari:
            d = d[d["prodi"].str.contains(cari, case=False, na=False, regex=False)
                  | d["ptn"].str.contains(cari, case=False, na=False, regex=False)
                  | d["jenis_mapel"].fillna("").str.contains(cari, case=False, na=False, regex=False)]
        kel = kelompokkan(d, acuan)
        if not kel:
            st.info("Tidak ada prodi yang cocok.")
            return

        def buat_out(x):
            return pd.DataFrame({
                "Nama PTN": x["ptn"], "Program Studi": x["prodi"], "Jenjang": x["jenjang"],
                "Mapel Pendukung": x["jenis_mapel"].fillna("-"), "Nilai Pendukung": x["pend"], "Daya Tampung 2026": x["dt_2026"],
                "Peluang P1 (%)": x["p1"] * 100, "Status P1": x["status1"].map(lambda s: f"{IKON[s]} {s}"),
                "Peluang P2 (%)": x["p2"] * 100, "Status P2": x["status2"].map(lambda s: f"{IKON[s]} {s}"),
                "Provinsi": x["provinsi"]})

        cfg = {"Nama PTN": st.column_config.TextColumn(width="large"), "Program Studi": st.column_config.TextColumn(width="large"),
               "Mapel Pendukung": st.column_config.TextColumn(width="medium"),
               "Nilai Pendukung": st.column_config.NumberColumn(format="%.2f"),
               "Daya Tampung 2026": st.column_config.NumberColumn(format="%d"),
               "Peluang P1 (%)": st.column_config.NumberColumn(format="%.1f"),
               "Peluang P2 (%)": st.column_config.NumberColumn(format="%.1f")}
        st.caption(f"{sum(len(g) for _, g in kel)} prodi, dikelompokkan menurut mapel pendukung. "
                   f"'{LAIN}' berisi prodi yang memuat mapelmu tetapi juga mapel lain.")
        tabs = st.tabs([f"{lbl} ({min(len(g), rec['batas'])})" for lbl, g in kel])
        semua_x = []
        for tab, (lbl, g) in zip(tabs, kel):
            g = g.head(rec["batas"])
            out = buat_out(g)
            semua_x.append(out.assign(**{"Kelompok": lbl, "Status P1": g["status1"].values, "Status P2": g["status2"].values}))
            with tab:
                st.dataframe(out, hide_index=True, height=min(560, 40 + 36 * max(len(out), 3)), column_config=cfg)
        out_x = pd.concat(semua_x, ignore_index=True)
        out_x = out_x[["Kelompok"] + [c for c in out_x.columns if c != "Kelompok"]]
        tombol_xlsx("⬇️ Unduh daftar ini (Excel)", out_x, f"rekomendasi_{rec['id']}.xlsx", "Rekomendasi",
                    {"Peluang P1 (%)": "0.0", "Peluang P2 (%)": "0.0", "Daya Tampung 2026": "0"}, key=f"x_{rec['id']}")


    for i, rec in enumerate(daftar):
        with st.expander(f"📌 {rec['judul'] or 'Daftar rekomendasi'} · {rec['tanggal']}", expanded=(i == 0)):
            tampil_daftar(rec)

    with st.expander("ℹ️ Cara membaca tabel"):
        st.markdown(
            "- **Peluang P1** = perkiraan peluang lolos jika prodi itu kamu pilih sebagai **Pilihan 1**; **P2** jika sebagai **Pilihan 2** "
            "(Pilihan 2 punya peluang lebih rendah).\n"
            f"- 🟢 **{m.Z_BAIK}** (≥ {CUT_A * 100:.0f}%): {ARTI[m.Z_BAIK]}.\n"
            f"- 🟡 **{m.Z_KOMP}** (≥ {CUT_K * 100:.0f}%): {ARTI[m.Z_KOMP]}.\n"
            f"- 🔴 **{m.Z_RISIKO}** (< {CUT_K * 100:.0f}%): {ARTI[m.Z_RISIKO]}.\n"
            "- Angka ini **perkiraan** dari model yang dilatih pada data pemetaan SNBP 2026 SMAN 1 Ciampea. Ini bukan jaminan hasil seleksi — "
            "diskusikan pilihan akhir bersama guru BK dan orang tua.")


with tab_batas:
    st.markdown("Setiap PTN punya **batas jumlah siswa** sekolah kita yang boleh memilihnya, supaya pilihan tidak menumpuk di satu tempat. "
                "Cek **Sisa** sebelum menentukan pilihan. Jika sebuah PTN melebihi batas, siswa dengan peluang paling kecil di PTN itu "
                "akan diminta mengganti pilihan.")
    _pil_all = aman_baca(storage.baca, {})
    _tb = m.tabel_massal(R, _pil_all, CUT_A, CUT_K)
    _, _per_ptn, _ = m.analisis_batas(_tb, R.batas) if R.batas else ({}, pd.DataFrame(columns=m.KOLOM_PTN), None)
    batas_ui.render_daftar_batas(R, _per_ptn, "portal")

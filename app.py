"""Dashboard interaktif Rasionalisasi SNBP 2027 (Streamlit)."""
import hashlib
import io

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import model as m
import batas_ui
import storage
import tautan
from exportxl import FMT_MASSAL, tabel_prodi, tombol_xlsx, tombol_xlsx_multi

st.set_page_config(page_title="Rasionalisasi SNBP 2027", page_icon="🎓", layout="wide")

WARNA = {m.Z_BAIK: "#16a34a", m.Z_KOMP: "#f59e0b", m.Z_RISIKO: "#dc2626"}
IKON = {m.Z_BAIK: "🟢", m.Z_KOMP: "🟡", m.Z_RISIKO: "🔴", "": ""}
SARAN_ZONA = {
    m.Z_BAIK: "Peluang terbaik. Layak dikunci sebagai target utama.",
    m.Z_KOMP: "Peluang terbuka, tetapi sebagian besar kandidat gagal. Pasangkan dengan pilihan zona Peluang baik.",
    m.Z_RISIKO: "Peluang sangat kecil. Pertimbangkan prodi lain pada tab Rekomendasi.",
}

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem;}
    .badge {display:inline-block; padding:.15rem .7rem; border-radius:999px; color:#fff;
            font-weight:700; font-size:.85rem; letter-spacing:.03em;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner="Memuat database PTN & prodi…")
def muat_ref():
    return m.Ref()


R = muat_ref()


def badge(s):
    return f'<span class="badge" style="background:{WARNA[s]}">{s}</span>' if s else ""


def pct(x):
    return "–" if x is None or pd.isna(x) else f"{x * 100:.1f}%"


# ------------------------------------------------------------------ penyimpanan pilihan siswa
try:
    PIL = storage.baca()          # {no_siswa: {ptn1, prodi1, nilai1, ptn2, prodi2, nilai2}}
    STATUS_SIMPAN = (True, f"💾 {storage.nama_mode()} · {len(PIL)} siswa tersimpan")
except Exception as e:  # noqa: BLE001
    PIL = {}
    STATUS_SIMPAN = (False, f"⚠️ Penyimpanan bermasalah: {e}")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🎓 SNBP 2027")
    st.caption("Rasionalisasi pilihan PTN & prodi berbasis model regresi logistik")
    opsi_siswa = R.siswa["no"].astype(int).tolist()
    info = R.siswa.set_index("no")
    no = st.selectbox(
        "Pilih siswa", opsi_siswa,
        format_func=lambda n: f"#{info.loc[n, 'peringkat']} · {info.loc[n, 'nama']} ({info.loc[n, 'kelas']})",
        help="Ketik untuk mencari nama siswa.",
    )
    SIS = R.siswa[R.siswa["no"] == no].iloc[0]

    with st.expander("⚙️ Ambang batas zona"):
        cut_a = st.number_input("Peluang baik ≥ (%)", 0.0, 100.0, float(R.params["cut_aman"] * 100), 0.5) / 100
        cut_k = st.number_input("Kompetitif ≥ (%)", 0.0, 100.0, float(R.params["cut_kompetitif"] * 100), 0.5) / 100
        if cut_k > cut_a:
            st.error("Batas Kompetitif tidak boleh lebih besar dari Peluang baik.")
            cut_k = cut_a
        st.caption("Bawaan: 25% dan 10% (hasil evaluasi data 2026). Di bawah batas Kompetitif = Sangat berisiko. "
                   "Perubahan di sini hanya berlaku selama sesi.")
    st.divider()
    (st.caption if STATUS_SIMPAN[0] else st.error)(STATUS_SIMPAN[1])
    if STATUS_SIMPAN[0] and "File lokal" in STATUS_SIMPAN[1]:
        st.caption("Di Streamlit Cloud, mode ini bisa hilang saat server restart. Aktifkan Google Sheets.")

st.title("Rasionalisasi SNBP 2027")
tab_kalk, tab_rek, tab_mas, tab_batas, tab_model, tab_ref = st.tabs(
    ["🎯 Kalkulator Siswa", "🔍 Rekomendasi Prodi", "👥 Pemetaan Massal", "🚦 Batas PTN", "📈 Model & Validasi", "📚 Database PTN & Prodi"]
)


# ================================================================== TAB 1 — KALKULATOR
def gauge(pr, stat, judul):
    mx = max(0.3, min(1.0, np.ceil(pr * 1.25 * 10) / 10), cut_a * 1.5)
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=pr * 100, number={"suffix": "%", "valueformat": ".1f"},
        title={"text": judul},
        gauge={"axis": {"range": [0, mx * 100]}, "bar": {"color": WARNA[stat], "thickness": .3},
               "steps": [{"range": [0, cut_k * 100], "color": "rgba(220,38,38,.22)"},
                         {"range": [cut_k * 100, cut_a * 100], "color": "rgba(245,158,11,.30)"},
                         {"range": [cut_a * 100, mx * 100], "color": "rgba(22,163,74,.22)"}]}))
    fig.update_layout(height=230, margin=dict(l=25, r=25, t=55, b=5))
    return fig


def blok_pilihan(k, judul, saved):
    """Form satu pilihan. Mengembalikan (ptn, prodi, nilai_pendukung_rata2)."""
    st.subheader(judul)
    ptn_s = saved.get(f"ptn{k}")
    ptn = st.selectbox(
        "PTN tujuan", R.ptn_list, key=f"ptn{k}_{no}", placeholder="Pilih PTN…",
        index=R.ptn_list.index(ptn_s) if ptn_s in R.ptn_list else None)
    if not ptn:
        return None, None, None
    opsi = R.prodi_opsi[ptn]
    prodi_s = saved.get(f"prodi{k}") if ptn_s == ptn else None
    prodi = st.selectbox(
        "Program studi", opsi, key=f"prodi{k}_{no}_{ptn}", placeholder="Pilih program studi…",
        index=opsi.index(prodi_s) if prodi_s in opsi else None)
    if not prodi:
        return ptn, None, None
    row = R.idx[(ptn, prodi)]
    mapel = row["mapel_list"] or ["Nilai pendukung"]
    if prodi_s == prodi and saved.get(f"nilai{k}") is not None:
        default = float(saved[f"nilai{k}"])
    elif pd.notna(SIS.get(f"pend_p{k}")):
        default = float(SIS[f"pend_p{k}"])
    else:
        default = float(SIS["rata_rata"])
    st.caption(f"Mapel pendukung: **{row['jenis_mapel']}** — isi nilai rapor masing-masing mapel:")
    cols = st.columns(len(mapel))
    nilai = [c.number_input(mp, 0.0, 100.0, default, 0.5, key=f"nm{k}_{no}_{ptn}_{prodi}_{i}")
             for i, (c, mp) in enumerate(zip(cols, mapel))]
    return ptn, prodi, float(np.mean(nilai))


def kartu_hasil(res, judul):
    gx, ix = st.columns([1, 1])
    gx.plotly_chart(gauge(res["p"], res["status"], judul), key=f"g_{judul}_{no}")
    ix.markdown(f"#### {badge(res['status'])}", unsafe_allow_html=True)
    ix.caption(SARAN_ZONA[res["status"]])
    ix.caption(m.INFO_ZONA[res["status"]])
    row = res["row"]
    ix.metric("Daya tampung 2026", f"{int(row['dt_2026']):,}".replace(",", "."))
    c1, c2, c3 = st.columns(3)
    c1.metric("Keketatan prodi (DT/peminat)", f"{row['keketatan_prodi'] * 100:.1f}%")
    c2.metric("Alumni di PTN", int(row["alumni_ptn"]))
    c3.metric("Alumni di jurusan", int(row["alumni_jur"]))
    if row["keketatan_prodi"] > 1:
        st.warning("Daya tampung prodi ini lebih besar dari jumlah peminat 2025 (keketatan > 100%). "
                   "Kemungkinan prodi baru / data peminat belum lengkap — hasil model bisa terlalu optimistis.")


with tab_kalk:
    saved = PIL.get(int(no), {})
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Nama", SIS["nama"].title())
    h2.metric("Kelas", SIS["kelas"])
    h3.metric("Rata-rata rapor", f"{SIS['rata_rata']:.2f}")
    h4.metric("Nilai komposit", f"{SIS['nilai_komposit']:.3f}")
    st.divider()

    kiri, kanan = st.columns(2, gap="large")
    with kiri:
        ptn1, prodi1, nilai1 = blok_pilihan("1", "Pilihan 1 (prioritas utama)", saved)
    with kanan:
        ptn2, prodi2, nilai2 = blok_pilihan("2", "Pilihan 2 (cadangan / strategis)", saved)

    r1 = m.evaluasi(R, SIS, ptn1, prodi1, nilai1, 0, cut_a, cut_k)
    r2 = m.evaluasi(R, SIS, ptn2, prodi2, nilai2, 1, cut_a, cut_k)
    st.divider()
    if not r1 and not r2:
        st.info("Pilih PTN dan program studi di atas untuk melihat peluang kelolosan.")
    else:
        kiri, kanan = st.columns(2, gap="large")
        with kiri:
            if r1:
                kartu_hasil(r1, "Peluang Pilihan 1")
        with kanan:
            if r2:
                kartu_hasil(r2, "Peluang Pilihan 2")

        if r1:
            gab = m.gabungan(r1["p"], r2["p"] if r2 else None)
            saran = m.strategi(r1["status"], r2["status"] if r2 else "")
            st.markdown("### Evaluasi kombinasi")
            g1, g2 = st.columns([1, 2])
            g1.metric("Peluang minimal 1 lolos", pct(gab))
            kotak = {"Kombinasi Ideal (Ada Opsi Peluang Baik)": st.success, "Perlu Pengaman di Pilihan 2": st.warning,
                     "Evaluasi Ulang Kedua Pilihan": st.error}.get(saran, st.info)
            with g2:
                kotak(f"**{saran}**")

        with st.expander("🧮 Rincian perhitungan (kontribusi tiap faktor ke logit)"):
            for judul, res in (("Pilihan 1", r1), ("Pilihan 2", r2)):
                if res:
                    st.markdown(f"**{judul}** — logit z = {res['z']:.3f} → peluang = {pct(res['p'])}")
                    st.dataframe(m.kontribusi(*res["args"]), hide_index=True,
                                 column_config={"Nilai": st.column_config.NumberColumn(format="%.3f"),
                                                "Beta": st.column_config.NumberColumn(format="%.4f"),
                                                "Kontribusi": st.column_config.NumberColumn(format="%.3f")})

        b1, b2, _ = st.columns([1.2, 1.2, 3])
        if b1.button("💾 Simpan ke Pemetaan Massal", type="primary", disabled=r1 is None):
            try:
                hasil = storage.perbarui({int(no): {
                    "ptn1": ptn1, "prodi1": prodi1, "nilai1": nilai1,
                    "ptn2": ptn2 if r2 else None, "prodi2": prodi2 if r2 else None,
                    "nilai2": nilai2 if r2 else None}})
                PIL.clear()
                PIL.update(hasil)
                st.toast("Pilihan siswa tersimpan ✅")
            except Exception as e:  # noqa: BLE001
                st.error(f"Gagal menyimpan: {e}")
        if int(no) in PIL and b2.button("🗑️ Hapus pilihan tersimpan"):
            try:
                storage.perbarui({int(no): None})
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Gagal menghapus: {e}")


# ================================================================== TAB 2 — REKOMENDASI
with tab_rek:
    st.markdown("Menyaring seluruh prodi yang punya **minimal 1 mapel pendukung yang sama** dengan pilihan siswa, "
                "lengkap dengan peluang & statusnya.")
    c1, c2 = st.columns(2)
    sumber = c1.radio("Mapel pendukung diambil dari", ["Pilihan 1", "Pilihan 2"], horizontal=True)
    res_src = r1 if sumber == "Pilihan 1" else r2
    mapel_def = res_src["row"]["mapel_list"] if res_src else []
    kunci = f"{no}_{sumber}_{res_src['row']['ptn'] if res_src else ''}_{res_src['row']['prodi'] if res_src else ''}"
    acuan = c1.multiselect("Mata pelajaran acuan", R.mapel_semua, default=mapel_def, key=f"acuan_{kunci}",
                           help="Otomatis terisi dari prodi yang dipilih di Kalkulator; bisa diubah bebas.")
    nilai_rek = c2.number_input("Rata-rata nilai mapel pendukung", 0.0, 100.0,
                                float(res_src["nilai"]) if res_src else float(SIS["rata_rata"]), 0.5,
                                key=f"nilrek_{kunci}")
    status_filter = c2.radio("Filter status", [m.FILTER_BAIK, m.FILTER_BAIK_KOMP, m.FILTER_SEMUA], horizontal=True)

    if not acuan:
        st.info("Pilih minimal satu mata pelajaran acuan (atau pilih prodi di tab Kalkulator).")
    else:
        sembunyi = st.checkbox("Sembunyikan prodi dengan keketatan > 100% (data tidak wajar)", value=True,
                               help="Prodi yang daya tampungnya melebihi peminat (umumnya prodi baru) membuat model "
                                    "memberi peluang ≈ 100%. Matikan centang untuk menampilkan semuanya seperti di Excel.")
        dr, n_an = m.rekomendasi(R, SIS, acuan, nilai_rek, cut_a, cut_k, sembunyi)
        kol_st = "status1" if sumber == "Pilihan 1" else "status2"
        kol_p = "p1" if sumber == "Pilihan 1" else "p2"
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Prodi linier ditemukan", f"{len(dr):,}".replace(",", "."))
        for kc, s in zip((k2, k3, k4), m.ZONA):
            kc.metric(f"{IKON[s]} {s}", int((dr[kol_st] == s).sum()))
        if sembunyi and n_an:
            st.caption(f"{n_an} prodi disembunyikan karena keketatan > 100%.")

        f1, f2, f3, f4 = st.columns(4)
        jenjang = f1.multiselect("Jenjang", sorted(dr["jenjang"].unique()))
        prov = f2.multiselect("Provinsi", sorted(dr["provinsi"].dropna().unique()))
        ptn_f = f3.multiselect("PTN", sorted(dr["ptn"].unique()))
        cari = f4.text_input("Cari nama prodi", placeholder="mis. teknik, pendidikan")

        if status_filter == m.FILTER_BAIK:
            dr = dr[dr[kol_st] == m.Z_BAIK]
        elif status_filter == m.FILTER_BAIK_KOMP:
            dr = dr[dr[kol_st].isin([m.Z_BAIK, m.Z_KOMP])]
        if jenjang:
            dr = dr[dr["jenjang"].isin(jenjang)]
        if prov:
            dr = dr[dr["provinsi"].isin(prov)]
        if ptn_f:
            dr = dr[dr["ptn"].isin(ptn_f)]
        if cari:
            dr = dr[dr["prodi"].str.contains(cari, case=False, na=False)]
        dr = dr.sort_values(kol_p, ascending=False)

        out = pd.DataFrame({
            "Nama PTN": dr["ptn"], "Program Studi": dr["prodi"], "Mapel Pendukung": dr["jenis_mapel"],
            "DT 2026": dr["dt_2026"], "Keketatan Prodi (%)": dr["keketatan_prodi"] * 100,
            "Peluang P1 (%)": dr["p1"] * 100, "Status P1": dr["status1"].map(lambda s: f"{IKON[s]} {s}"),
            "Peluang P2 (%)": dr["p2"] * 100, "Status P2": dr["status2"].map(lambda s: f"{IKON[s]} {s}"),
            "Provinsi": dr["provinsi"], "Kab/Kota": dr["kota"]})
        st.caption(f"Menampilkan **{len(out):,}** prodi, diurutkan dari peluang tertinggi ({sumber}). "
                   "Klik judul kolom untuk mengurutkan ulang.".replace(",", "."))
        st.dataframe(out, hide_index=True, height=520, column_config={
            "Nama PTN": st.column_config.TextColumn(width="large"), "Program Studi": st.column_config.TextColumn(width="large"), "Mapel Pendukung": st.column_config.TextColumn(width="medium"),
            "Keketatan Prodi (%)": st.column_config.NumberColumn(format="%.1f"),
            "Peluang P1 (%)": st.column_config.NumberColumn(format="%.1f"),
            "Peluang P2 (%)": st.column_config.NumberColumn(format="%.1f"),
            "DT 2026": st.column_config.NumberColumn(format="%d")})
        out_x = out.assign(**{"Status P1": dr["status1"].values, "Status P2": dr["status2"].values})
        tombol_xlsx("⬇️ Unduh hasil (Excel)", out_x, f"rekomendasi_{SIS['nama'].replace(' ', '_')}.xlsx", "Rekomendasi",
                    {"Keketatan Prodi (%)": "0.0", "Peluang P1 (%)": "0.0", "Peluang P2 (%)": "0.0", "DT 2026": "0"},
                    key="x_rek")

        st.divider()
        st.markdown("#### 📌 Simpan daftar ini untuk siswa")
        st.caption("Daftar akan muncul otomatis di tautan pribadi siswa (lihat bagian bawah tab ini).")
        s1, s2 = st.columns([2, 1])
        judul_rek = s1.text_input("Judul daftar", value=f"Rekomendasi mapel {', '.join(acuan)}"[:80],
                                  key=f"jdl_{kunci}_{'|'.join(acuan)}")
        semua_rek = s2.checkbox("Tampilkan semua prodi", key=f"all_{kunci}")
        batas_rek = s2.number_input("Jumlah prodi teratas", min_value=10, value=100, step=10, key=f"bts_{kunci}",
                                    disabled=semua_rek)
        cat_rek = st.text_area("Catatan untuk siswa (opsional)", key=f"cat_{kunci}_{'|'.join(acuan)}", height=70,
                               placeholder="mis. Fokus ke prodi yang cocok dengan minat sains kamu.")
        if st.button("💾 Simpan sebagai daftar siswa", key=f"simpan_rek_{no}", type="primary"):
            try:
                import datetime as _dt
                wib = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=7)))
                storage.tambah_rek({
                    "no": int(no), "tanggal": wib.strftime("%Y-%m-%d"), "judul": judul_rek.strip() or "Daftar rekomendasi",
                    "catatan": cat_rek.strip(), "sumber": sumber, "mapel": "|".join(acuan), "nilai": float(nilai_rek),
                    "status_filter": status_filter, "jenjang": "|".join(jenjang), "provinsi": "|".join(prov),
                    "ptn": "|".join(ptn_f), "cari": cari, "sembunyi": int(sembunyi), "batas": 100000 if semua_rek else int(batas_rek)})
                st.toast("Daftar tersimpan untuk siswa ✅")
            except Exception as e:  # noqa: BLE001
                st.error(f"Gagal menyimpan daftar: {e}")


    st.divider()
    st.markdown("#### 🔗 Tautan pribadi siswa (Portal Siswa)")
    st.code(tautan.tautan(int(no)), language=None)
    if not tautan.portal_url():
        st.caption("Tautan masih berupa potongan (`?k=...`). Tambahkan `portal_url = \"https://alamat-portal-anda.streamlit.app\"` "
                   "di Secrets aplikasi ini agar tautan lengkap.")
    st.caption("Kirim tautan ini **hanya ke siswa yang bersangkutan**. Siapa pun yang memegang tautan bisa melihat halaman siswa ini.")
    try:
        daftar_s = [r for r in storage.baca_rek() if r["no"] == int(no)]
    except Exception as e:  # noqa: BLE001
        daftar_s = []
        st.error(f"Gagal membaca daftar tersimpan: {e}")
    with st.expander(f"Daftar tersimpan untuk siswa ini ({len(daftar_s)})"):
        if daftar_s:
            st.dataframe(pd.DataFrame([{"ID": r["id"], "Tanggal": r["tanggal"], "Judul": r["judul"], "Mapel": r["mapel"].replace("|", ", "),
                                        "Filter": r["status_filter"], "Teratas": r["batas"]} for r in daftar_s]), hide_index=True)
            hp1, hp2 = st.columns([3, 1])
            hid = hp1.selectbox("Hapus daftar", [r["id"] for r in daftar_s], key=f"hapus_sel_{no}",
                                format_func=lambda i: next(f"{r['tanggal']} · {r['judul']}" for r in daftar_s if r["id"] == i))
            if hp2.button("🗑️ Hapus", key=f"hapus_rek_{no}"):
                try:
                    storage.hapus_rek(hid)
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Gagal menghapus: {e}")
        else:
            st.caption("Belum ada daftar tersimpan.")


# ================================================================== TAB 3 — PEMETAAN MASSAL
with tab_mas:
    tb = m.tabel_massal(R, PIL, cut_a, cut_k)
    try:
        KET = storage.baca_ket()
    except Exception as e:  # noqa: BLE001
        KET = {}
        st.error(f"⚠️ Gagal membaca keterangan tersimpan: {e}")
    tb, per_ptn, elim, auto_ket = m.tambahkan_info_batas(R, tb, KET, pisah=True)
    terpetakan = tb[tb["Peluang P1"].notna()]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total siswa", len(tb))
    k2.metric("Sudah dipetakan", len(terpetakan), f"{len(terpetakan) / len(tb) * 100:.0f}%", delta_color="off")
    k3.metric("🟢 Pilihan 1 peluang baik", int((tb["Status P1"] == m.Z_BAIK).sum()))
    k4.metric("🔴 Perlu evaluasi ulang", int((tb["Saran Strategi"] == "Evaluasi Ulang Kedua Pilihan").sum()))

    if len(terpetakan):
        g1, g2 = st.columns(2)
        sc = terpetakan["Saran Strategi"].value_counts().reset_index()
        sc.columns = ["Strategi", "Jumlah"]
        g1.plotly_chart(px.bar(sc, x="Jumlah", y="Strategi", orientation="h", title="Saran strategi kombinasi",
                               color="Strategi", color_discrete_map={
                                   "Kombinasi Ideal (Ada Opsi Peluang Baik)": "#16a34a", "Perlu Pengaman di Pilihan 2": "#f59e0b",
                                   "Evaluasi Ulang Kedua Pilihan": "#dc2626", "Isi Pilihan 2 sebagai pengaman": "#64748b"})
                        .update_layout(showlegend=False, height=300, yaxis_title=None), key="g_strat")
        st_df = pd.concat([terpetakan["Status P1"].value_counts().rename("Pilihan 1"),
                           terpetakan["Status P2"].replace("", np.nan).value_counts().rename("Pilihan 2")], axis=1
                          ).reindex(list(m.ZONA)).fillna(0).reset_index(names="Status")
        fig = go.Figure([go.Bar(name=c, x=st_df["Status"], y=st_df[c]) for c in ("Pilihan 1", "Pilihan 2")])
        fig.update_layout(barmode="group", title="Sebaran status", height=300)
        g2.plotly_chart(fig, key="g_status")

    batas_ui.render_pemantau(R, per_ptn, elim, "mas")

    f1, f2, f3, f4 = st.columns(4)
    kelas_f = f1.multiselect("Kelas", sorted(tb["Kelas"].unique()))
    strat_f = f2.multiselect("Saran strategi", sorted(x for x in tb["Saran Strategi"].unique() if x))
    cari = f3.text_input("Cari nama siswa")
    hanya = f4.checkbox("Hanya yang sudah dipetakan")
    sb = st.selectbox("Status batas PTN", ["Semua", "⚠️ Lewat batas", "✅ Dalam batas"], key="mas_sb")
    v = tb.copy()
    if kelas_f:
        v = v[v["Kelas"].isin(kelas_f)]
    if strat_f:
        v = v[v["Saran Strategi"].isin(strat_f)]
    if cari:
        v = v[v["Nama Siswa"].str.contains(cari, case=False, na=False)]
    if hanya:
        v = v[v["Peluang P1"].notna()]
    if sb != "Semua":
        v = v[v["Status Batas"] == sb]

    tampil = v.drop(columns=["Keterangan"]).copy()      # gabungan otomatis+manual cukup di Excel & Tampilan
    for c in ("Peluang P1", "Peluang P2", "Peluang Min. 1 Lolos"):
        tampil[c] = tampil[c] * 100
    for c in ("Status P1", "Status P2"):
        tampil[c] = tampil[c].map(lambda s: f"{IKON[s]} {s}" if s else "")
    ver = st.session_state.setdefault("ver_ket", 0)
    kunci_ed = hashlib.md5(",".join(map(str, tampil["No"])).encode()).hexdigest()[:8]
    ed = st.data_editor(tampil, hide_index=True, height=480, key=f"ed_ket_{ver}_{kunci_ed}",
                        disabled=[c for c in tampil.columns if c != "Catatan Manual"], column_config={
        "Keterangan Otomatis": st.column_config.TextColumn(width="large", help="Dihitung otomatis (batas PTN, prodi sama). Tidak bisa diubah."),
        "Catatan Manual": st.column_config.TextColumn(width="large", help="Ketik catatan Anda sendiri. Tersimpan permanen setelah klik Simpan; tidak menghapus keterangan otomatis."),
        "PTN Pilihan 1": st.column_config.TextColumn(width="large"), "Prodi Pilihan 1": st.column_config.TextColumn(width="large"), "PTN Pilihan 2": st.column_config.TextColumn(width="large"), "Prodi Pilihan 2": st.column_config.TextColumn(width="large"), "Nama Siswa": st.column_config.TextColumn(width="medium"), "Saran Strategi": st.column_config.TextColumn(width="large"),
        "Nilai Komposit": st.column_config.NumberColumn(format="%.2f"),
        "Nilai Pendukung P1": st.column_config.NumberColumn(format="%.2f"),
        "Nilai Pendukung P2": st.column_config.NumberColumn(format="%.2f"),
        "Peluang P1": st.column_config.NumberColumn("Peluang P1 (%)", format="%.1f"),
        "Peluang P2": st.column_config.NumberColumn("Peluang P2 (%)", format="%.1f"),
        "Peluang Min. 1 Lolos": st.column_config.NumberColumn("Peluang min. 1 lolos (%)", format="%.1f")})
    st.caption("✍️ **Keterangan Otomatis** (batas PTN, prodi sama) selalu dihitung ulang dan tidak bisa diubah. Isi **Catatan Manual** "
               "sesuka Anda; klik **Simpan keterangan** setelah selesai, **sebelum** mengganti filter. Catatan tersimpan permanen dan "
               "ditampilkan bersama keterangan otomatis (diawali 📝) di kolom Keterangan Excel & dashboard Tampilan.")
    if st.button("💾 Simpan keterangan", key="simpan_ket"):
        try:
            asli_k = tampil.set_index("No")["Catatan Manual"]
            baru_k = ed.set_index("No")["Catatan Manual"]
            perubahan = {}
            for n_ in baru_k.index:
                b_ = baru_k[n_].strip() if isinstance(baru_k[n_], str) else ""
                a_ = asli_k[n_].strip() if isinstance(asli_k[n_], str) else ""
                if b_ != a_:
                    perubahan[int(n_)] = b_ or None          # kosong = hapus catatan manual (keterangan otomatis tidak terpengaruh)
            if perubahan:
                storage.perbarui_ket(perubahan)
                st.session_state["ver_ket"] = ver + 1
                st.toast(f"Catatan manual {len(perubahan)} siswa tersimpan ✅")
                st.rerun()
            else:
                st.toast("Tidak ada perubahan untuk disimpan.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Gagal menyimpan keterangan: {e}")
    tombol_xlsx("⬇️ Unduh Excel", v.drop(columns=["Keterangan Otomatis", "Catatan Manual"]), "pemetaan_massal_snbp_2027.xlsx", "Pemetaan", FMT_MASSAL, key="x_mas")

    with st.expander("📥 Impor pilihan banyak siswa sekaligus (CSV / Excel)"):
        st.markdown("Unduh templat, isi kolom PTN & Prodi (harus sama dengan nama di database), lalu unggah kembali. "
                    "Nilai pendukung boleh dikosongkan → otomatis memakai rata-rata rapor siswa.")
        tmpl = pd.DataFrame({c: [""] * len(R.siswa) for c in m.TEMPLATE_COLS})
        tmpl["Nama Siswa"] = R.siswa["nama"].values
        tombol_xlsx("⬇️ Unduh templat (Excel)", tmpl, "templat_pilihan_siswa.xlsx", "Templat", key="x_tmpl")
        if "pesan_impor" in st.session_state:
            n_ok, errs_ = st.session_state.pop("pesan_impor")
            st.success(f"{n_ok} siswa berhasil diimpor.")
            if errs_:
                st.warning("Sebagian baris dilewati:\n\n" + "\n".join(f"- {e}" for e in errs_[:30]))
        up = st.file_uploader("Unggah file", type=["csv", "xlsx"])
        if up is not None and st.button("Proses impor"):
            try:
                dfi = pd.read_excel(up) if up.name.lower().endswith("xlsx") else pd.read_csv(up)
                hasil, errs = m.impor_pilihan(R, dfi)
                if hasil:
                    storage.perbarui(hasil)
                st.session_state["pesan_impor"] = (len(hasil), errs)
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Gagal membaca file: {e}")


    with st.expander("🔗 Daftar tautan siswa (siap dibagikan)"):
        st.markdown("Tautan **tetap sama untuk tiap siswa** walau peringkat berubah. Urutan, peringkat, dan nama di daftar ini "
                    "**selalu mengikuti data terbaru**, jadi cukup unduh ulang kapan pun dibutuhkan.")
        if not tautan.portal_url():
            st.warning("`portal_url` belum diisi di Secrets, jadi tautan di bawah masih potongan (`?k=...`).")
        tdf = R.siswa.sort_values(["peringkat", "no"])[["peringkat", "nama", "kelas", "no"]].rename(
            columns={"peringkat": "Peringkat", "nama": "Nama Siswa", "kelas": "Kelas"})
        tdf["Tautan"] = [tautan.tautan(n) for n in tdf["no"]]
        kolom_t = ["Peringkat", "Nama Siswa", "Kelas", "Tautan"]
        link_cols = ("Tautan",)
        if tautan.portal_url():
            from urllib.parse import quote
            tdf["Kirim lewat WhatsApp"] = [
                "https://wa.me/?text=" + quote(f"Halo {nm.title()}, ini tautan pribadi rekomendasi prodi SNBP kamu: {lk}")
                for nm, lk in zip(tdf["Nama Siswa"], tdf["Tautan"])]
            kolom_t.append("Kirim lewat WhatsApp")
            link_cols = ("Tautan", "Kirim lewat WhatsApp")
        tdf = tdf[kolom_t].reset_index(drop=True)
        st.dataframe(tdf, hide_index=True, height=300, column_config={"Nama Siswa": st.column_config.TextColumn(width="large")})
        lembar = [("Semua siswa", tdf, {}, link_cols)] + [
            (f"Kelas {k}", tdf[tdf["Kelas"] == k].reset_index(drop=True), {}, link_cols) for k in sorted(tdf["Kelas"].unique())]
        tombol_xlsx_multi("⬇️ Unduh daftar tautan (Excel: 1 lembar semua + 1 lembar per kelas)", lembar,
                          "tautan_portal_siswa.xlsx", key="x_tautan")


# ================================================================== TAB — BATAS PTN
with tab_batas:
    st.markdown("Daftar **batas maksimal pendaftar** untuk seluruh PTN — tampil walau belum ada siswa yang memilih.")
    daftar_batas = batas_ui.render_daftar_batas(R, per_ptn, "app")
    if daftar_batas is not None and len(daftar_batas):
        tombol_xlsx("⬇️ Unduh daftar batas (Excel)", daftar_batas, "batas_pendaftar_per_ptn.xlsx", "Batas PTN",
                    batas_ui.FMT_BATAS, key="x_batas")


# ================================================================== TAB 4 — MODEL & VALIDASI
with tab_model:
    P = R.params
    st.markdown("Model **regresi logistik (Bayesian MAP)** dikalibrasi pada data pemetaan SNBP 2026 SMAN 1 Ciampea.")
    nama = {"intercept": "Intercept (konstanta)", "nilai": "Nilai komposit", "pendukung": "Indeks mapel pendukung (÷ rata-rata rapor)",
            "alumni_ptn": "Alumni di PTN", "alumni_jur": "Alumni di jurusan",
            "keketatan_prodi": "Keketatan prodi (%)", "keketatan_kampus": "Keketatan kampus (%)",
            "pilihan_2": "Pilihan ke-2 (penalti)"}
    tp = pd.DataFrame({"Variabel": list(nama.values()), "Beta": [P[k] for k in nama],
                       "Odds ratio": [np.exp(P[k]) for k in nama]})
    c1, c2 = st.columns([3, 2])
    c1.dataframe(tp, hide_index=True, column_config={"Beta": st.column_config.NumberColumn(format="%.6f"),
                                                      "Odds ratio": st.column_config.NumberColumn(format="%.4f")})
    c2.markdown("**Ambang zona (dipakai sekarang)**")
    c2.markdown(f"- {IKON[m.Z_BAIK]} {m.Z_BAIK} ≥ **{cut_a * 100:.1f}%**\n"
                f"- {IKON[m.Z_KOMP]} {m.Z_KOMP} ≥ **{cut_k * 100:.1f}%**\n"
                f"- {IKON[m.Z_RISIKO]} {m.Z_RISIKO} < {cut_k * 100:.1f}%")

    H = R.hist.copy()
    PH = m.pend_hist(H)
    if PH is None:
        st.warning("Validasi data historis dilewati: file data/historis.csv belum punya kolom **pend_kal** (nilai pendukung ÷ "
                   "rata-rata rapor) atau **rata_rata**. Tambahkan salah satunya agar validasi tampil. Perhitungan siswa tidak terpengaruh.")
    else:
        z = m.logit(P, H["nilai"], PH, H["alumni_ptn"], H["alumni_jur"], H["keketatan_prodi"],
                    H["keketatan_kampus"], (H["pilihan_ke"] == 2).astype(int))
        H["peluang"] = m.prob(z)
        H["zona"] = m.status(H["peluang"], cut_a, cut_k)
        y = (H["aktual"] == "YA").astype(int)
        st.markdown("### Validasi pada data historis")
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Jumlah data", len(H))
        v2.metric("Lolos aktual", int(y.sum()))
        v3.metric("ROC-AUC (dihitung ulang)", f"{m.auc(y, H['peluang']):.4f}")
        v4.metric("Brier score", f"{np.mean((H['peluang'] - y) ** 2):.4f}")
        g1, g2 = st.columns(2)
        ct = pd.crosstab(H["zona"], H["aktual"]).reindex(list(m.ZONA)).fillna(0).astype(int)
        g1.markdown("**Zona model vs hasil aktual**")
        g1.dataframe(ct)
        H["Hasil aktual"] = H["aktual"].map({"YA": "Lolos", "TIDAK": "Tidak lolos"})
        H["Peluang model (%)"] = H["peluang"] * 100
        g2.plotly_chart(px.box(H, x="Hasil aktual", y="Peluang model (%)", points="all",
                               title="Sebaran peluang model").update_layout(height=320), key="g_box")
        with st.expander("Lihat 198 data historis"):
            st.dataframe(H.drop(columns=["logit_excel", "peluang_excel", "zona_excel", "Hasil aktual", "Peluang model (%)"]), hide_index=True)


# ================================================================== TAB 5 — DATABASE
with tab_ref:
    st.markdown(f"Database **{len(R.ptn)} PTN** dan **{len(R.prodi):,} program studi**.".replace(",", "."))
    f1, f2, f3, f4 = st.columns(4)
    p_f = f1.multiselect("PTN ", R.ptn_list)
    j_f = f2.multiselect("Jenjang ", sorted(R.prodi["jenjang"].unique()))
    m_f = f3.multiselect("Mapel pendukung", R.mapel_semua)
    c_f = f4.text_input("Cari prodi ", placeholder="mis. kedokteran")
    d = R.prodi
    if p_f:
        d = d[d["ptn"].isin(p_f)]
    if j_f:
        d = d[d["jenjang"].isin(j_f)]
    if m_f:
        d = d[d["mapel_list"].apply(lambda L: bool(set(m_f).intersection(L)))]
    if c_f:
        d = d[d["prodi"].str.contains(c_f, case=False, na=False)]
    st.caption(f"{len(d):,} prodi ditemukan.".replace(",", "."))
    st.dataframe(d[["ptn", "prodi", "jenjang", "dt_2025", "peminat_2025", "dt_2026", "keketatan_prodi",
                    "alumni_jur", "jenis_mapel", "provinsi", "kota"]].rename(columns={
        "ptn": "PTN", "prodi": "Program Studi", "jenjang": "Jenjang", "dt_2025": "DT 2025",
        "peminat_2025": "Peminat 2025", "dt_2026": "DT 2026", "keketatan_prodi": "Keketatan",
        "alumni_jur": "Alumni Jurusan", "jenis_mapel": "Mapel Pendukung", "provinsi": "Provinsi", "kota": "Kab/Kota"}),
        hide_index=True, height=560, column_config={"Keketatan": st.column_config.NumberColumn(format="%.3f"),
                                                    "PTN": st.column_config.TextColumn(width="large"), "Program Studi": st.column_config.TextColumn(width="large"), "Mapel Pendukung": st.column_config.TextColumn(width="medium")})
    tombol_xlsx("⬇️ Unduh hasil (Excel)", tabel_prodi(d), "data_prodi.xlsx", "Data Prodi",
                {"Keketatan": "0.000"}, key="x_prodi")

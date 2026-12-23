"""Pengelompokan daftar rekomendasi SMANIC menurut mapel pendukung.
Untuk acuan mis. [Biologi, Kimia]: Biologi, Kimia, Biologi + Kimia, lalu 'Dengan mapel lain'
(prodi yang memuat mapel acuan tetapi juga mapel lain, mis. Biologi + Matematika)."""
LAIN = "Dengan mapel lain"


def kelompokkan(d, acuan):
    """d: hasil m.rekomendasi/saring_rek (punya kolom mapel_list). Mengembalikan [(label, DataFrame)], urutan:
    mapel sendiri-sendiri, gabungan, lalu 'Dengan mapel lain'. Kelompok kosong dilewati."""
    acuan = [a for a in acuan if a]
    urut = {a: i for i, a in enumerate(acuan)}
    ac = set(acuan)

    def label(L):
        s = set(L)
        if not s <= ac:
            return LAIN
        if len(s) == 1:
            return next(iter(s))
        return "Gabungan: " + " + ".join(sorted(s, key=lambda x: urut[x]))

    if d.empty:
        return []
    lab = d["mapel_list"].apply(label)

    def kunci(lbl):
        if lbl == LAIN:
            return (9, 0, lbl)
        if lbl.startswith("Gabungan: "):
            return (1, lbl.count("+") + 2, lbl)
        return (0, urut.get(lbl, 0), lbl)

    return [(l, d[lab == l]) for l in sorted(lab.unique(), key=kunci)]


def baca_mapel(teks, nilai_default):
    """Urai kolom `mapel` daftar tersimpan. Format baru 'Biologi=89|Matematika=90'; format lama 'Biologi|Kimia'
    (satu nilai untuk semua). Mengembalikan dict {mapel: nilai} (urutan dipertahankan)."""
    hasil = {}
    for x in str(teks).split("|"):
        x = x.strip()
        if not x:
            continue
        if "=" in x:
            nm, _, v = x.rpartition("=")
            try:
                hasil[nm.strip()] = float(v)
                continue
            except ValueError:
                x = nm.strip()
        hasil[x] = float(nilai_default)
    return hasil


def tulis_mapel(nilai_map):
    return "|".join(f"{k}={v:g}" for k, v in nilai_map.items())


def rekomendasi_per_mapel(m, ref, sis, nilai_map, cut_a, cut_k, sembunyikan_anomali=True):
    """Seperti m.rekomendasi, tetapi nilai pendukung dihitung per prodi dari nilai tiap mapel milik siswa:
    prodi satu mapel memakai nilai mapel itu; prodi multi mapel memakai rata-rata nilai mapel yang dimiliki siswa
    di antara mapel prodi tersebut (mapel yang tidak dimiliki diabaikan). Mengembalikan (df, n_anomali)."""
    import numpy as np
    punya = set(nilai_map)
    d = ref.prodi
    d = d[d["mapel_list"].apply(lambda L: bool(punya.intersection(L)))].copy()
    n_anomali = int((d["keketatan_prodi"] > 1).sum())
    if sembunyikan_anomali:
        d = d[d["keketatan_prodi"] <= 1]
    if d.empty:
        for c in ("pend", "p1", "p2", "status1", "status2"):
            d[c] = []
        return d, n_anomali
    d["pend"] = d["mapel_list"].apply(lambda L: float(np.mean([nilai_map[x] for x in L if x in nilai_map])))
    d["p1"] = m.prodi_batch(ref.params, d, sis["nilai_komposit"], d["pend"].to_numpy(), 0)
    d["p2"] = m.prodi_batch(ref.params, d, sis["nilai_komposit"], d["pend"].to_numpy(), 1)
    d["status1"] = m.status(d["p1"], cut_a, cut_k)
    d["status2"] = m.status(d["p2"], cut_a, cut_k)
    return d, n_anomali

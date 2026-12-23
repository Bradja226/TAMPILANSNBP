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

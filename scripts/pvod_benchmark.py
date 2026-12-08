"""PVOD'un 10 tesisinde naif / fizik / AI karşılaştırması.

  python scripts/pvod_benchmark.py --pvod data/pvod --out docs/PVOD_SONUCLAR.md

Her tesis için zamana göre bölme (son %30 gün test), yalnızca gündüz hataları.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zenith import load_config  # noqa: E402
from zenith.pipeline import run_df  # noqa: E402
from zenith.pvod import load_station  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pvod", default="data/pvod")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "PVOD_SONUCLAR.md"))
    a = ap.parse_args()

    base = load_config(a.config)
    stations = pd.read_csv(Path(a.pvod) / "metadata.csv")["Station_ID"]
    rows = []
    for st in stations:
        df, cfg = load_station(a.pvod, st, base)
        r = run_df(df, cfg, out_dir=Path("/tmp") / f"zenith_{st}")
        m = {x["model"]: x for x in r["metrics"]}
        rows.append({
            "Tesis": st,
            "MW": cfg["pv"]["kwp"] / 1000,
            "Test (gün)": r["test_days"],
            "Naif nRMSE %": m["Naif (dün = yarın)"]["nRMSE_pct"],
            "Fizik nRMSE %": m["Fizik modeli"]["nRMSE_pct"],
            "AI nRMSE %": m["AI (P50)"]["nRMSE_pct"],
            "AI beceri %": m["AI (P50)"]["skill_pct"],
            "P10–P90 kapsam %": r["coverage_p10_p90"],
        })
        print(f"{st}: AI nRMSE %{rows[-1]['AI nRMSE %']:.1f}  fizik %{rows[-1]['Fizik nRMSE %']:.1f}"
              f"  kapsam %{rows[-1]['P10–P90 kapsam %']:.0f}")

    t = pd.DataFrame(rows)
    ai_wins = int((t["AI nRMSE %"] < t["Fizik nRMSE %"]).sum())
    gap = t["Fizik nRMSE %"] - t["AI nRMSE %"]
    clear_wins = int((gap >= 0.5).sum())
    ties = ", ".join(t.loc[gap.abs() < 0.5, "Tesis"])
    med = t[["Naif nRMSE %", "Fizik nRMSE %", "AI nRMSE %", "AI beceri %", "P10–P90 kapsam %"]].median()

    def tr(x):
        return f"{x:.1f}".replace(".", ",")

    def md(df):
        cols = list(df.columns)
        lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] + ["---:"] * (len(cols) - 1)) + " |"]
        for _, r in df.iterrows():
            cells = [str(r[c]) if c == "Tesis" else tr(r[c]) if isinstance(r[c], float) else str(r[c])
                     for c in cols]
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines)

    text = f"""# PVOD sonuçları: 10 tesiste ertesi gün tahmini

**Özet:** AI modelinin fizik modelinden daha düşük hata verdiği tesis: {ai_wins}/{len(t)}. Farkın 0,5 puanı aştığı, yani anlamlı olduğu tesis: {clear_wins}/{len(t)}.{f" Şu tesislerde iki model pratikte berabere: {ties}." if ties else ""} Medyan nRMSE: naif %{tr(med['Naif nRMSE %'])}, fizik %{tr(med['Fizik nRMSE %'])}, AI %{tr(med['AI nRMSE %'])}. Konformal kalibrasyondan sonra P10–P90 aralığının medyan kapsamı %{med['P10–P90 kapsam %']:.0f} (hedef %80).

{md(t)}

**Nasıl ölçüldü:** Her tesiste son %30 gün test dönemi, model bu günleri eğitimde görmedi. Hata yalnızca gündüz saatlerinde ölçüldü. nRMSE, RMSE'nin kurulu güce oranı. Beceri, naif modele (dün = yarın) göre RMSE azalması.

**Dikkat edilmesi gerekenler**

- **Kısa veri:** Veri 2018–2019 arasında 101 ile 348 gün. Model bir yılı bile tam görmedi, test dönemi çoğunlukla eğitimde olmayan bir mevsime denk geliyor.
- **Tahmin ufku belirsiz:** NWP'nin kaç saat önceden yayımlandığı makalede belirtilmemiş. Gerçek gün öncesi tahminde hata daha yüksek olabilir.
- **Tüketim varsayımsal:** PVOD'da tüketim verisi yok. Mesaj ve paneldeki tüketim, demo fabrika profilinin tesis gücüne ölçeklenmiş hali.
- **Bulutluluk tahmini yok:** NWP ışınımı ile açık gök ışınımı oranından türetildi.
- **station04 ve station09:** Metadata ile ölçüm uyuşmuyor. station04'te ölçülen en yüksek güç (26,8 MW) kurulu gücü (20 MW) aşıyor; station09'da ise en yüksek güç 12 MW'ta kalıyor. Bu yüzden fizik modeli bu iki tesiste büyük hata yapıyor; AI dünkü performans oranından bu farkı öğreniyor.
- **Kapsam:** Kısa test dönemli station03 (45 gün) ve tutarsız station04'te P10–P90 kapsamı hedefin belirgin altında (%56 ve %49).

Kaynak: Yao ve ark. (2021), *Solar Energy* 230:122–130; veri doi:10.11922/sciencedb.01094. Veri yalnızca bilimsel araştırma amacıyla kullanılabilir.

## Nasıl tekrar üretilir?

1. PVOD'u [Science Data Bank](https://www.scidb.cn/en/detail?dataSetId=f8f3d7af144f441795c5781497e56b62) adresinden indir, `data/pvod/` altına aç (`metadata.csv`, `station00.csv` … `station09.csv`). Bu klasör git'e eklenmez.
2. Tek tesis için panel: `python run.py --pvod data/pvod --station station01`
3. 10 tesisin tablosu (yaklaşık 2 dk): `python scripts/pvod_benchmark.py --pvod data/pvod`
"""
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(text, encoding="utf-8")
    print(f"\n{a.out} yazıldı.")


if __name__ == "__main__":
    main()

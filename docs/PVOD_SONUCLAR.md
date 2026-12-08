# PVOD sonuçları: 10 tesiste ertesi gün tahmini

**Özet:** AI modelinin fizik modelinden daha düşük hata verdiği tesis: 10/10. Farkın 0,5 puanı aştığı, yani anlamlı olduğu tesis: 7/10. Şu tesislerde iki model pratikte berabere: station01, station03, station05. Medyan nRMSE: naif %18,4, fizik %13,2, AI %11,3. Konformal kalibrasyondan sonra P10–P90 aralığının medyan kapsamı %76 (hedef %80).

| Tesis | MW | Test (gün) | Naif nRMSE % | Fizik nRMSE % | AI nRMSE % | AI beceri % | P10–P90 kapsam % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| station00 | 6,6 | 90 | 16,5 | 12,4 | 10,6 | 35,8 | 86,6 |
| station01 | 20,0 | 104 | 22,2 | 15,2 | 14,9 | 32,8 | 77,0 |
| station02 | 17,0 | 95 | 17,6 | 11,7 | 10,8 | 38,4 | 90,7 |
| station03 | 20,0 | 45 | 18,6 | 10,6 | 10,6 | 43,0 | 56,0 |
| station04 | 20,0 | 104 | 29,6 | 26,0 | 18,7 | 36,8 | 49,2 |
| station05 | 35,0 | 30 | 19,8 | 12,6 | 12,3 | 37,6 | 92,2 |
| station06 | 15,0 | 97 | 13,8 | 13,8 | 9,0 | 35,1 | 75,5 |
| station07 | 20,0 | 103 | 18,2 | 13,8 | 11,8 | 34,8 | 61,3 |
| station08 | 20,0 | 103 | 18,6 | 12,6 | 11,7 | 37,2 | 67,4 |
| station09 | 20,0 | 75 | 9,7 | 22,4 | 7,7 | 20,4 | 84,5 |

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

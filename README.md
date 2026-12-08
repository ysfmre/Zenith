# Zenith · Ertesi Gün Güneş Üretim Tahmini (v0.1)

Bir GES'in **yarınki üretimini 15 dakikalık dilimlerle** tahmin eder, fabrikanın tüketimiyle aynı grafikte gösterir ve firmaya kısa bir mesaj verir: **"Yarın üretim yapabilecek mi?"**

> **Not:** Bu sürüm **sentetik demo verisiyle** çalışır. Veri Gaziantep iklimine benzetilmiştir: bulut, sıcaklık, toz ve hatalı hava tahmini içerir. Gerçek veri (PVOD, PVDAQ, ODTÜ, pilot fabrikalar) `--csv` ile bağlanır. Aşağıdaki sonuçlar demo verisine aittir.

## Hızlı başlangıç

```bash
pip install -r requirements.txt
python run.py          # demo verisiyle uçtan uca çalıştırma (~15 sn)
python -m pytest -q    # testler
```

Çıktılar (`outputs/`):

| Dosya | İçerik |
| --- | --- |
| `dashboard.html` | Tarayıcıda açılan panel. Bağımlılık yok, çevrimdışı çalışır |
| `forecast_tomorrow.csv` | 96 satır: P10 / P50 / P90 üretim, fizik modeli, açık gök, tüketim (İrem'in optimizasyon girdisi) |
| `result.json` | Mesaj, metrikler, grafik verisi |

Örnek mesaj:

> Yarın (9 Aralık Çarşamba), parçalı bulutlu. Kısmen, yarın üretim normalin altında kalacak. Tahmini üretim: 2.228 kWh (olası aralık 1.527–3.263 kWh). En verimli saatler 09:15–15:45. Bu saatlerde güneş, tüketiminizin %48'ini karşılıyor; ağır yükleri bu aralığa alın.

## Nasıl çalışıyor?

```
hava tahmini (ışınım, sıcaklık, bulut) ─┐
güneş geometrisi + panel bilgisi ───────┼─► fizik modeli (kW) ─┐
dünkü performans oranı, kuru gün sayısı ┘                      ├─► AI: kantil GBM ─► P10/P50/P90
                                                               │
fabrika tüketimi (vardiya profili / sayaç) ───────────────────┴─► mesaj + panel
```

1. **Naif temel:** yarın = bugün. Bu, hiç model kurmadan ulaşılan seviye.
2. **Fizik modeli** (`solar.py`): GHI → Erbs ayrıştırması → eğik yüzeye düşen ışınım (POA) → hücre sıcaklığı → AC güç.
3. **AI modeli** (`model.py`): Fizik modelinin çıktısını da girdi olarak alır (hibrit). Toz birikimi gibi sistematik hataları düzeltir. Her kantil için ayrı bir model eğitilir.
4. **Mesaj** (`advisor.py`): Tahmin edilen üretim açık gök üretimiyle karşılaştırılır (güneşli / parçalı / kapalı). Ardından en verimli saat aralığı, güneşin karşıladığı tüketim payı ve tüketimi aşan üretim hesaplanır.

**Değerlendirme kuralları:** Veri zamana göre bölünür (eğitim 2024 – Mayıs 2026, test Haziran – Aralık 2026). Hata yalnızca gündüz saatlerinde ölçülür. Model, gerçekleşen hava değil **bir gün önce yayımlanmış tahmin** ile beslenir. Böylece sızıntı (leakage) olmaz.

## Demo sonuçları (sentetik veri, 191 günlük test)

| Model | MAE (kW) | RMSE (kW) | nRMSE (% kWp) | Beceri (%) |
| --- | ---: | ---: | ---: | ---: |
| Naif (dün = yarın) | 36,4 | 91,4 | 9,1 | 0 |
| Fizik modeli | 45,2 | 75,3 | 7,5 | 18 |
| **AI (P50)** | **24,2** | **52,0** | **5,2** | **43** |

P10–P90 aralığı, gerçek değerlerin **%67**'sini kapsıyor. Hedef %80 olduğu için aralık şu an fazla dar (iyileştirme listesinde).

## Parametreler: kim neyi günceller?

Tüm parametreler `config.yaml` dosyasında. Kodu değiştirmeye gerek yok.

| Bölüm | Sorumlu | İçerik |
| --- | --- | --- |
| `site`, `pv` | Hayrunnisa | konum, kWp, eğim, yön, sıcaklık katsayısı, kayıplar |
| `consumption` | İrem | vardiyalar, pazar oranı, tatil günleri |
| `advisor` | İrem / ekip | güneşli / parçalı eşikleri, en iyi pencere kuralı |
| `model` | Yusuf Emre | kantiller, test başlangıcı, model ayarları |

## Gerçek veri bağlamak

CSV'deki sütun adları ortak şemaya eşlenir: `time`, `power_kw`, `ghi_fc`, `temp_fc`, `cloud_fc`, `load_kw`.

```bash
python run.py --csv data/pvod_station00.csv \
  --map time=date_time power_kw=power ghi_fc=nwp_globalirrad temp_fc=nwp_temperature
```

- Veri 15 dakikalık eksene oturtulur. Daha sık ölçülmüş veri (5 dk, 1 dk) ortalaması alınarak 15 dakikaya indirgenir.
- `load_kw` verilmezse config'teki vardiya profili kullanılır.
- `cloud_fc` verilmezse ışınım / açık gök oranından kaba bir vekil türetilir.
- Son ölçüm gününün ertesi günü için hava tahmini satırları bulunmalıdır, yoksa tahmin yapılamaz.
- PVOD sütun adları indirildikten sonra kontrol edilmelidir; yukarıdaki eşleme örnektir.

## Proje yapısı

```
config.yaml            parametreler
run.py                 komut satırı girişi
src/zenith/
  solar.py             güneş geometrisi, açık gök, POA, PV güç modeli
  data.py              ortak 15 dk şema, demo verisi, CSV yükleyici
  consumption.py       vardiya bazlı tüketim profili
  model.py             özellikler, naif / fizik / kantil GBM, metrikler
  advisor.py           "yarın üretim yapabilecek mi?" mesajı
  pipeline.py          uçtan uca akış
  dashboard.py         HTML panel
tests/                 pytest
```

## Sonraki adımlar

- [ ] PVOD'u bağla ve sonuçları demo verisiyle karşılaştır (sütun eşlemesi + `test_start`).
- [ ] Hava tahminini Open-Meteo **Previous Runs** API'sinden çek (gün öncesi ufuk).
- [ ] P10–P90 kapsamını %80'e çek (konformal kalibrasyon).
- [ ] Fizik modelini `pvlib` ile doğrula; kantil modeli LightGBM'e taşı (`model._new_model`).
- [ ] İrem ile çıktı formatını kesinleştir (`forecast_tomorrow.csv`).
- [ ] Hayrunnisa'nın değişken listesini `FEATURES`'a ekle, SHAP ile katkılarını göster.
- [ ] EPİAŞ saatlik fiyatını (PTF) ekleyip mesaja TL değerini koy.

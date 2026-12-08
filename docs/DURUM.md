# Proje durumu · Yapay zekâ ve yazılım

Son güncelleme: 8 Aralık 2026 · Sorumlu: Yusuf Emre

**Özet:** Ertesi gün üretim tahmininin ilk sürümü (v0.1) uçtan uca çalışıyor: 15 dakikalık tahmin, üretim ve tüketimi aynı grafikte gösteren panel ve firmaya "yarın üretim yapabilecek mi?" mesajı hazır. Ancak hepsi **sentetik demo verisiyle** çalışıyor. Bir sonraki kritik adım gerçek veriyi bağlamak.

## Görev tanımındaki teslimlere göre durum

| Teslim | Son tarih | Durum |
| --- | --- | --- |
| Yöntem ve araç önerisi (1 sayfa) | 11 Aralık | Taslak hazır (Claude Docs). Toplantı yorumlarına göre 1 sayfaya indirilecek |
| Bir konum için saatlik veri tablosu ve hazırlama betiği | 18 Aralık | Erken tamamlandı: 15 dk ortak şema, `data.py` (demo + CSV yükleyici) |
| Temel model ve ilk sonuçlar | 18 Aralık | Erken tamamlandı: naif + fizik modeli, metrikler |
| İlk yapay zekâ prototipi ve karşılaştırma | 25 Aralık | Demo veride tamamlandı. Gerçek veride tekrar edilecek |

## Ne yapıldı

- **Kod (v0.1):** fizik modeli (güneş geometrisi, POA, sıcaklık), kantil gradient boosting (P10/P50/P90), vardiya bazlı tüketim, mesaj, HTML panel, testler. Ayrıntılar README'de.
- **Demo sonuçları (sentetik veri, 191 günlük test):** AI modeli naif modele göre RMSE'yi %43, fizik modeline göre %31 azaltıyor (52 kW, 75 kW ve 91 kW).
- **Veri araştırması:** 15 dakikalık ya da daha sık ölçülmüş açık setler belirlendi (aşağıda).
- **Hava tahmini kaynağı:** Open-Meteo **Previous Runs** API'si (gün öncesi ufuk, Ocak 2024'ten beri). Ücretsiz kullanım yalnızca ticari olmayan amaçlar için.

## Veri setleri

| Set | Çözünürlük | Neden | Durum |
| --- | --- | --- | --- |
| PVOD (Çin, 10 tesis) | 15 dk, hava tahmini dahil | Hibrit yöntemi doğrudan test eder | İndirilecek |
| HKUST çatı GES'leri (Hong Kong, 60 tesis) | 5 dk | Çatı ölçeği, Zenith'e en yakın senaryo | İndirilecek |
| NREL PVDAQ (ABD) | 15 dk | Eğitim hacmi, CC BY 4.0 | İndirilecek |
| Çin Devlet Şebekesi (8 santral) | 15 dk | Gün öncesi tahmin karşılaştırması | Yedek |
| DKASC Alice Springs | 5 dk | Güneydoğu'ya benzer iklim | 5.000 hücreyi aşarsa izin gerekir |
| EPİAŞ PTF | saatlik | Mesaja TL değerini eklemek için | Sonraki sürüm |

Veri dosyaları repoya **eklenmez** (`data/` klasörü `.gitignore` içinde). Lisans ve KVKK nedeniyle yalnızca indirme kodu paylaşılır.

## Açık konular ve riskler

- **Gerçek üretim verisi yok:** Tüm sonuçlar sentetik veriye ait. Bunun için PVOD'u bağlamak ilk iş.
- **Tüketim verisi yok:** Şimdilik vardiya profili kullanılıyor. Gerçek sayaç verisi İrem ve pilot fabrikalardan gelecek.
- **Belirsizlik aralığı dar:** P10–P90 aralığı gerçek değerlerin %67'sini kapsıyor, hedef %80. Çözüm konformal kalibrasyon.
- **Araçlar:** LightGBM yerine scikit-learn kullanıldı, `pvlib` ile doğrulama henüz yapılmadı. İkisi de tek fonksiyonluk değişiklik.
- **Lisans:** Zenith ücretli hizmete geçince Open-Meteo ticari lisansı gerekecek. Gözde ile görüşülecek.

## Ekipten beklenenler

| Kişi | Konu |
| --- | --- |
| Hayrunnisa | Değişken listesi; panel eğimi, yönü ve kayıplar (`config.yaml` → `pv`) |
| İrem | `forecast_tomorrow.csv` formatının onayı; vardiya ve tüketim parametreleri; mesaj eşikleri |
| Mizan | ODTÜ ve pilot fabrika verisinin süresi, çözünürlüğü ve teslim tarihi |
| Asel | Açık veri setlerinin biçimi ve zaman dilimi (UTC mi, yerel saat mi?) |
| Gözde | Veri lisansları (Open-Meteo CC BY 4.0, Solcast, DKASC) ve KVKK |

## Sonraki adımlar (sırayla)

1. PVOD'u indir, sütun eşlemesini yap, demo veri sonuçlarıyla karşılaştır.
2. Open-Meteo Previous Runs'tan Gaziantep için hava tahmini çeken `ingest.py` betiğini yaz.
3. Konformal kalibrasyonla P10–P90 kapsamını %80'e çek.
4. Hayrunnisa'nın değişkenlerini ekle, SHAP ile katkılarını göster.
5. EPİAŞ PTF'yi bağla, mesaja TL değerini ekle.

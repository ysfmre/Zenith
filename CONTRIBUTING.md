# Nasıl katkı verilir?

## Çalışma düzeni

1. `main` dalına doğrudan commit atılmaz. Her iş için yeni bir dal açılır:
   ```bash
   git checkout main && git pull
   git checkout -b ozellik/kisa-aciklama      # örn. veri/pvod-baglama, model/konformal
   ```
2. Değişiklik yapılır ve testler çalıştırılır: `python -m pytest -q`
3. Dal GitHub'a gönderilir ve bir **Pull Request** açılır. PR açıklamasında ne değiştiği ve nasıl test edildiği yazılır.
4. PR'ı Yusuf Emre inceler ve birleştirir (merge).

## Dal adları

| Önek | Ne için |
| --- | --- |
| `veri/` | veri kaynakları, indirme ve hazırlama betikleri |
| `model/` | tahmin modelleri, özellikler, değerlendirme |
| `arayuz/` | panel ve mesaj |
| `docs/` | dokümantasyon |
| `duzeltme/` | hata düzeltmeleri |

## Parametreler

Parametre değişiklikleri (`config.yaml`) de PR ile yapılır. PR açıklamasında değerin kaynağı yazılır, örneğin: "panel eğimi 25° → 30°, kaynak: Hayrunnisa'nın notu, 15 Aralık".

## Repoya asla girmeyecekler

- **Veri dosyaları:** `data/` klasöründe tutulur ve git'e eklenmez. Lisanslar (DKASC, Solcast) ve KVKK nedeniyle yalnızca indirme kodu paylaşılır.
- **Firma ve sayaç verileri:** Anonimleştirilmiş olsa bile repoya konmaz.
- **API anahtarları ve şifreler:** `.env` dosyasında tutulur, bu dosya git'e eklenmez.
- **Proposal, toplantı notları ve GÜNDER belgeleri:** Ekibin ortak klasöründe kalır.

# Analitik AI Agent

CSV/Excel yükleyin: agent veriyi temizler, sütunları tanır, analiz planını önerir (siz onaylar ya da düzeltirsiniz),
dashboard, PowerPoint sunumu ve Excel raporu üretir, sorularınızı yanıtlar ve kararlarınızı kaydeder.

Sayılar Python'da hesaplanır. Gemini yalnızca plan önerisi, yorum ve sohbet için kullanılır.

## Çalıştırma
```bash
pip install -r requirements.txt
streamlit run app.py
```
Gemini için `.streamlit/secrets.toml` dosyasına `GEMINI_API_KEY = "..."` yazın (GitHub'a yüklemeyin).
Gemini'ye sütun adları, örnek değerler ve özet sonuçlar gönderilir; gizli veride anonimleştirin.

## Yapı
- `agent/data.py` okuma, temizleme, sütun tanıma
- `agent/plan.py` analiz planı
- `agent/analyze.py` hesaplamalar
- `agent/llm.py` Gemini
- `agent/dashboard.py`, `agent/report.py` çıktılar

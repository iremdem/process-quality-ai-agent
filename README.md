# Process & Quality AI Agent

Herhangi bir CSV/XLSX dosyasını yüklediğinizde sütun adlarına kilitlenmeden şema profilleyen, veri kalitesi ve çapraz tutarsızlık kontrolleri yapan, deterministik Python analizleri (`Pareto`, `ABC`, `SPC`, çapraz matris) çalıştıran ve tek JSON sözleşmesinden **HTML dashboard**, **Excel**, **PPTX** üreten modüler araç.
Sayısal hesaplamalar ve doğrulamalar src/ altında deterministik olarak yürütülür.

İsteğe bağlı LLM katmanı yalnızca yorum ve aksiyon taslağı için ayrılır; metrik üretmez.
## Çalıştırma
```bash
pip install -r requirements.txt
streamlit run app.py

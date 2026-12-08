# GeoHazard GMPE servisi: değiştirilmemiş OpenQuake hazardlib + ince FastAPI sarmalayıcı (AGPL-3.0).
# Bağımlılıklar GEM'in sabitlenmiş tekerlekleri (requirements-oq-linux64.txt = oq-engine v3.23.2
# requirements-py311-linux64.txt); motor sürümü GeoHazard'ın GSIM kataloğuyla (3.23.2) aynı tutulur.
FROM python:3.11.6-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 OQ_DISTRIBUTE=no
# hazardlib içe aktarılırken numba onlarca çekirdek derler (soğuk açılış ~36 s, süreç başına ~+100 MB
# kalıcı bellek). Önbellek imajda bir kez üretilir; NUMBA_CPU_NAME=generic, derleme ve çalışma
# makinesinin CPU'su farklı olsa da önbelleğin geçerli kalmasını sağlar (ölçüm: istek süresi aynı).
ENV NUMBA_CACHE_DIR=/app/.numba_cache NUMBA_CPU_NAME=generic
# Taban imajın sistem paketleri (libexpat dahil) derleme anında güncellenir.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \n && useradd -m -u 1000 -s /bin/bash gmpe
WORKDIR /app
COPY requirements-oq-linux64.txt requirements-service.txt ./
RUN pip install --no-cache-dir -r requirements-oq-linux64.txt \
 && pip install --no-cache-dir --no-deps "openquake.engine==3.23.2" \
 && pip install --no-cache-dir -r requirements-service.txt
COPY gmpe_service ./gmpe_service
COPY tests/data/rupture_model.xml /tmp/warmup_rupture.xml
RUN python -m gmpe_service.warmup /tmp/warmup_rupture.xml \
 && rm /tmp/warmup_rupture.xml && chown -R gmpe:gmpe /app/.numba_cache
USER gmpe
EXPOSE 8080
# Varsayılan tek süreç: her uvicorn işçisi OpenQuake'i ayrıca yükler (~330-400 MB). /v1/scenario
# senkron uç olduğu için tek süreçte de eşzamanlı istekler iş parçacığı havuzunda koşar. Başlatıcı
# soketi IPv4+IPv6 açar (tek süreçli uvicorn :: üzerinde yalnız IPv6 dinler; bkz. serve.py).
CMD ["python", "-m", "gmpe_service.serve"]

"""İmaj derlemesinde numba önbelleğini doldurur (``python -m gmpe_service.warmup RUPTURE_XML``).

hazardlib içe aktarılırken ve ilk hesapta numba çekirdekleri derlenir. Önbellek (``NUMBA_CACHE_DIR``)
imajda hazır olursa servis açılışta derleme yapmaz: açılış saniyelere iner, her süreç derleyicinin
bıraktığı ek belleği taşımaz. Hesap sonucu kullanılmaz; yalnız derleme tetiklenir.
"""

from __future__ import annotations

import sys
from pathlib import Path

from gmpe_service import compute


def main(rupture_path: str) -> None:
    xml = Path(rupture_path).read_bytes()
    sites = [compute.Site(29.5, 40.0, 760.0, True), compute.Site(30.5, 40.8, 400.0, False)]
    compute.scenario(xml, sites, ["AkkarEtAlRjb2014", "BooreEtAl2014", "KaleEtAl2015Turkey"],
                     ["PGA", "SA(0.2)", "SA(1.0)"], 2.0, 300.0)


if __name__ == "__main__":
    main(sys.argv[1])

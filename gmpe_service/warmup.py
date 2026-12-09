"""İmaj derlemesinde numba önbelleğini doldurur (``python -m gmpe_service.warmup RUPTURE_XML``).

hazardlib içe aktarılırken ve ilk hesapta numba çekirdekleri derlenir. Önbellek (``NUMBA_CACHE_DIR``)
imajda hazır olursa servis açılışta derleme yapmaz: açılış saniyelere iner, her süreç derleyicinin
bıraktığı ek belleği taşımaz. Hesap sonucu kullanılmaz; yalnız derleme tetiklenir.

numba önbellek kaydını kaynak dosyanın ``(st_mtime, st_size)`` damgasına bağlar. İmaj katmanı dışa
aktarılırken dosya zamanlarının saniye altı kısmı düşer; derlemede ``…991.25`` olan damga çalışmada
``…991.0`` okunur, kayıt geçersiz sayılır ve her açılışta yeniden derlenir (ölçüm: 33 s). Bu yüzden
derlemeden önce OpenQuake kaynaklarının zamanı tam saniyeye yuvarlanır.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path



def _whole_second_mtimes(root: Path) -> None:
    for path in root.rglob("*.py"):
        st = path.stat()
        os.utime(path, (int(st.st_atime), int(st.st_mtime)))


def main(rupture_path: str) -> None:
    import openquake

    for root in openquake.__path__:
        _whole_second_mtimes(Path(root))
    from gmpe_service import compute  # hazardlib (ve numba derlemesi) damgalar düzeldikten sonra

    xml = Path(rupture_path).read_bytes()
    sites = [compute.Site(29.5, 40.0, 760.0, True), compute.Site(30.5, 40.8, 400.0, False)]
    compute.scenario(xml, sites, ["AkkarEtAlRjb2014", "BooreEtAl2014", "KaleEtAl2015Turkey"],
                     ["PGA", "SA(0.2)", "SA(1.0)"], 2.0, 300.0)


if __name__ == "__main__":
    main(sys.argv[1])

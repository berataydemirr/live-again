"""Küçük sunucuda bellek taşmasın diye ffmpeg ve OpenCV iş parçacığı sınırları.

Kapsayıcı içinde ffmpeg ve OpenCV, makinenin tüm çekirdeklerini görüp her biri için kare
tamponu ayırabiliyor; FastAPI Cloud Hobby'de video işlenirken sunucu bellekten düşüyordu.
"""

import cv2

# ffmpeg çıkış seçeneği: kodlayıcı en fazla 2 iş parçacığı kullanır
THREADS = ["-threads", "2"]
# Genel seçenek: filtre grafiği (xfade, scale) tek iş parçacığında
FILTER = ["-filter_complex_threads", "1"]


def limit_opencv() -> None:
    # OpenCL (GPU) yolu yüz taramasında ~150 MB ek bellek tutuyor; CPU yolu yeterli
    cv2.ocl.setUseOpenCL(False)
    cv2.setNumThreads(2)


limit_opencv()

"""Sesli komutlar: "Lavuk, Tarkan Kuzu Kuzu çal". Konuşma yalnız bu bilgisayarda yazıya çevrilir, saklanmaz."""

import asyncio
import logging
import os
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from livekit import rtc

import sohbet  # döngüsel içe aktarma: 'from sohbet import ...' burada çalışmaz

log = logging.getLogger("micup.dinle")

HZ = 16000
KARE_MS = 30
SESSIZLIK = 700 // KARE_MS  # bu kadar sessizlik cümleyi bitirir
EN_KISA = 500 // KARE_MS
EN_UZUN = 10_000 // KARE_MS
ESIK = 0.01  # konuşma sayılacak en düşük RMS

# Whisper'a ipucu: bu olmadan kısa komutları ("geç", "dur") sık sık yanlış duyuyor.
IPUCU = "Lavuk, müzik, hey bot, çal, geç, dur, devam et, çık"
_isci = ThreadPoolExecutor(1)
_model = None


def _modeli_al():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8", cpu_threads=4)
    return _model


async def modeli_yukle():
    await asyncio.get_running_loop().run_in_executor(_isci, _modeli_al)


def yaziya_cevir(ses, ipucu=IPUCU):
    bolumler, _ = _modeli_al().transcribe(
        ses,
        language="tr",
        beam_size=3,
        vad_filter=True,
        condition_on_previous_text=False,
        hotwords=ipucu,
    )
    return " ".join(b.text.strip() for b in bolumler if b.no_speech_prob < 0.6)


def sirayla_cevir(ses):
    """Replik için ipucusuz çeviri; sesli komutlarla aynı sıraya girer."""
    return _isci.submit(yaziya_cevir, ses, None).result()


class Dinleyici:
    def __init__(self, komut_geldi):
        self._komut_geldi = komut_geldi
        self._gorevler = set()
        self._bekleyen = 0

    def izle(self, iz, kimlik):
        self._baslat(self._iz_oku(iz, kimlik))

    def _baslat(self, coro):
        gorev = asyncio.create_task(coro)
        self._gorevler.add(gorev)
        gorev.add_done_callback(self._gorevler.discard)

    def kapat(self):
        for gorev in list(self._gorevler):
            gorev.cancel()

    async def _iz_oku(self, iz, kimlik):
        akis = rtc.AudioStream(iz, sample_rate=HZ, num_channels=1, frame_size_ms=KARE_MS)
        kuyruk = asyncio.Queue(200)

        async def pompa():
            async for olay in akis:
                if not kuyruk.full():
                    kuyruk.put_nowait(np.frombuffer(olay.frame.data, np.int16).astype(np.float32) / 32768)
            await kuyruk.put(None)

        pompala = asyncio.create_task(pompa())
        try:
            await self.bol(kuyruk, kimlik)
        finally:
            pompala.cancel()
            await akis.aclose()

    async def bol(self, kuyruk, kimlik):
        """Ses karelerini sessizliklerden bölüp her cümleyi işler. None gelince biter."""
        onceki = deque(maxlen=10)  # cümlenin ilk hecesi kaçmasın
        cumle, sessiz, gurultu = [], 0, 0.002
        while True:
            try:
                # Mikrofon kapanınca kare gelmeyebilir; yarım cümleyi bekletme.
                kare = await asyncio.wait_for(kuyruk.get(), 0.8 if cumle else None)
            except asyncio.TimeoutError:
                kare, sessiz = np.zeros(0, np.float32), SESSIZLIK
            if kare is None:
                if len(cumle) >= EN_KISA:
                    await self._isle(np.concatenate(cumle), kimlik)
                return
            rms = float(np.sqrt(np.mean(kare**2))) if len(kare) else 0.0
            konusuyor = rms > max(ESIK, gurultu * 3)
            if not cumle:
                if not konusuyor:
                    gurultu = 0.95 * gurultu + 0.05 * rms
                    onceki.append(kare)
                    continue
                cumle, sessiz = list(onceki), 0
                onceki.clear()
            cumle.append(kare)
            sessiz = 0 if konusuyor else sessiz + 1
            if sessiz >= SESSIZLIK or len(cumle) >= EN_UZUN:
                if len(cumle) - sessiz >= EN_KISA and self._bekleyen < 3:
                    self._baslat(self._isle(np.concatenate(cumle), kimlik))
                cumle = []

    async def _isle(self, ses, kimlik):
        self._bekleyen += 1
        try:
            metin = await asyncio.get_running_loop().run_in_executor(_isci, yaziya_cevir, ses)
        finally:
            self._bekleyen -= 1
        komut = sohbet.komut_ayikla(metin, sesli=True)
        if komut and komut[0] != "?":
            log.info("Sesli komut: %s %s", *komut)
            await self._komut_geldi(*komut, kimlik)

"""Makes a finished map packet small enough to send. shrink.py IN.pdf OUT.pdf [COLORS]

Map pictures have few colors, so each is stored as numbers into a short color list, without the blur of JPEG: 16 colors where nobody can see the difference, COLORS (32) elsewhere. See-through pictures lose the colors nobody sees and keep 16 steps of transparency.
Needs pikepdf, Pillow and numpy.
"""
import os
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pikepdf
from PIL import Image
from pikepdf import Name


def pack(a, bits):
    """Rows of small numbers put together to whole bytes."""
    n = 8 // bits; w = -(-a.shape[1] // n) * n; b = np.zeros((a.shape[0], w), np.uint8); b[:, :a.shape[1]] = a
    return zlib.compress(sum(b[:, i::n] << (8 - bits * (i + 1)) for i in range(n)).astype(np.uint8).tobytes(), 9)


def thin(a, alpha, n=6):
    """Line work in a few colors and 7 steps of transparency, where nobody can see the difference on white paper; None where somebody could. (THIN=1)"""
    paper = lambda c, t: c.astype(np.float32) * t[..., None] + 255 * (1 - t[..., None]); q = np.rint(alpha / 255 * 7).astype(np.uint8); solid = a[q >= 4]      # noqa: E731
    if len(solid) < 6000: return None
    pal = Image.fromarray(solid[:len(solid) // 1000 * 1000].reshape(-1, 1000, 3)).quantize(n, Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE); x = np.asarray(Image.fromarray(a).quantize(palette=pal, dither=Image.Dither.NONE)).copy()
    left = np.where(q > 0, np.arange(x.shape[1])[None], 0); np.maximum.accumulate(left, 1, out=left); x = x[np.arange(len(x))[:, None], left]; colors = pal.getpalette()[:3 * n]; x = np.minimum(x, n - 1)      # what nobody sees takes the color to its left
    off = np.abs(paper(np.array(colors, np.uint8).reshape(-1, 3)[x], q / np.float32(7)) - paper(a, alpha / np.float32(255))).max(2)
    return (pack(x, 4), 4, bytes(colors), n, pack(np.rint(q * (15 / 7)).astype(np.uint8), 4)) if off.mean() < 1.8 and (off > 24).mean() < .015 and (off > 48).mean() < .001 else thin(a, alpha, 12) if n < 12 else None


def flat(a, near=16, most=15):
    """A map of flat colors that was stored as JPEG: every shade goes back to the color it came from. None for a picture with real shades. (THIN=1)"""
    code, count = np.unique(a.reshape(-1, 3).astype(np.uint32) @ np.array([65536, 256, 1], np.uint32), return_counts=True); rgb = np.stack([code >> 16, code >> 8 & 255, code & 255], 1).astype(np.int16); order = np.argsort(-count); pal, left = [], count.astype(np.int64).copy(); total = count.sum()
    for i in order:
        if left[i] == 0: continue
        if len(pal) == most or left[i] < total * 2e-5: break
        pal.append(rgb[i]); left[np.abs(rgb - rgb[i]).max(1) <= near] = 0
    if left.sum() > .06 * total: return None
    pal = np.array(pal); at = np.argmin(((rgb[:, None].astype(np.int32) - pal[None]) ** 2).sum(2), 1).astype(np.uint8); x = at[np.searchsorted(code, a.reshape(-1, 3).astype(np.uint32) @ np.array([65536, 256, 1], np.uint32))].reshape(a.shape[:2]); bits = 1 if len(pal) <= 2 else 2 if len(pal) <= 4 else 4
    return pack(x, bits), bits, pal.astype(np.uint8).tobytes(), len(pal), None


def small(job):
    key, size, rgb, alpha, colors = job; w, h = size; a = np.frombuffer(rgb, np.uint8).reshape(h, w, 3).copy(); soft = None
    if alpha is not None and os.environ.get('THIN') and (t := thin(a, np.frombuffer(alpha, np.uint8).reshape(h, w))): return key, *t
    if alpha is not None:
        m = (np.frombuffer(alpha, np.uint8).reshape(h, w).astype(np.uint16) + 8) // 17; a[m == 0] = 0; soft = pack(m.astype(np.uint8), 4); colors = 16
    if alpha is None and os.environ.get('THIN') and (t := flat(a)): return key, *t
    pic = Image.fromarray(a)
    for n in sorted({16, colors}):
        q = pic.quantize(n, Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE); off = np.abs(np.asarray(q.convert('RGB')).astype(np.int16) - a).max(2)
        if off.mean() < 1.5 and (off > 24).mean() < .004: break
    x = np.asarray(q); used = int(x.max()) + 1; bits = 1 if used <= 2 else 2 if used <= 4 else 4 if used <= 16 else 8
    return key, pack(x, bits), bits, bytes(q.getpalette()[:used * 3]), used, soft


def main(src, out, colors=32):
    pdf = pikepdf.open(src); jobs = []
    for o in pdf.objects:
        if not (isinstance(o, pikepdf.Stream) and o.get('/Subtype') == '/Image' and o.get('/ColorSpace') == '/DeviceRGB' and o.Width * o.Height > 40000): continue
        jobs.append(o)
    def read():
        for o in jobs:
            im = pikepdf.PdfImage(o).as_pil_image().convert('RGB'); s = o.get('/SMask'); yield o.objgen, im.size, im.tobytes(), s.read_bytes() if s is not None and s.Width == im.width and s.Height == im.height and s.BitsPerComponent == 8 else None, colors
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 4))) as pool:
        todo = read(); live = []; done = few = 0
        while True:
            while len(live) < 8 and (j := next(todo, None)): live.append(pool.submit(small, j))
            if not live: break
            key, data, bits, pal, used, soft = live.pop(0).result(); o = pdf.get_object(key); done += 1; few += bits <= 4
            o.write(data, filter=Name.FlateDecode); o.BitsPerComponent = bits; o.ColorSpace = pikepdf.Array([Name.Indexed, Name.DeviceRGB, used - 1, pikepdf.String(pal)])
            if soft is not None: o.SMask.write(soft, filter=Name.FlateDecode); o.SMask.BitsPerComponent = 4
    pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.generate, compress_streams=True); print(done, 'pictures,', few, 'with 16 colors or fewer,', os.path.getsize(src) >> 20, 'MB to', round(os.path.getsize(out) / 2 ** 20, 1), 'MB')


if __name__ == '__main__': main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 32)

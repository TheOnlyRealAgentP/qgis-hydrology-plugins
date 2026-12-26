"""Reading and writing rasters with GDAL, always as float32 or int32 with meters worked out."""
import math

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions(); ogr.UseExceptions(); osr.UseExceptions()
FEET = 0.3048


class Grid:
    """A raster in memory with its place on the ground."""

    def __init__(self, array, transform, wkt):
        self.array, self.transform, self.wkt = array, tuple(transform), wkt
        if self.transform[2] or self.transform[4]:
            raise ValueError('This raster is rotated. Warp it to a north-up grid first.')

    @property
    def shape(self):
        return self.array.shape

    @property
    def srs(self):
        s = osr.SpatialReference()
        if self.wkt:
            s.ImportFromWkt(self.wkt)
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        return s

    @property
    def cell(self):
        """Cell width and height in meters. Degrees are converted at the middle of the raster."""
        w, h = abs(self.transform[1]), abs(self.transform[5])
        if self.wkt and self.srs.IsGeographic():
            lat = math.radians(self.transform[3] + self.transform[5] * self.shape[0] / 2)
            return (w * (111412.84 * math.cos(lat) - 93.5 * math.cos(3 * lat)),
                    h * (111132.92 - 559.82 * math.cos(2 * lat) + 1.175 * math.cos(4 * lat)))
        unit = self.srs.GetLinearUnits() if self.wkt else 1.0
        return w * unit, h * unit

    def like(self, array):
        return Grid(array, self.transform, self.wkt)

    def xy(self, rows, cols):
        """Cell centers in map units."""
        t = self.transform
        return t[0] + (np.asarray(cols) + 0.5) * t[1], t[3] + (np.asarray(rows) + 0.5) * t[5]

    def rowcol(self, x, y):
        t = self.transform
        return (np.floor((np.asarray(y) - t[3]) / t[5]).astype(int), np.floor((np.asarray(x) - t[0]) / t[1]).astype(int))

    def sample(self, x, y):
        """Bilinear values at map points; NaN outside or next to missing data."""
        t = self.transform
        c, r = (np.asarray(x, float) - t[0]) / t[1] - 0.5, (np.asarray(y, float) - t[3]) / t[5] - 0.5
        rows, cols = self.shape
        inside = (r >= -0.5) & (c >= -0.5) & (r <= rows - 0.5) & (c <= cols - 0.5)
        r, c = np.clip(r, 0, rows - 1), np.clip(c, 0, cols - 1)
        a, b = np.minimum(r.astype(int), max(rows - 2, 0)), np.minimum(c.astype(int), max(cols - 2, 0))
        f, g, z = r - a, c - b, self.array
        a1, b1 = np.minimum(a + 1, rows - 1), np.minimum(b + 1, cols - 1)
        v = (z[a, b] * (1 - g) + z[a, b1] * g) * (1 - f) + (z[a1, b] * (1 - g) + z[a1, b1] * g) * f
        return np.where(inside, v, np.nan)

    def dataset(self, kind=None):
        """An in-memory GDAL copy, for warping and rasterizing."""
        a = self.array
        ds = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, kind or (gdal.GDT_Int32 if a.dtype.kind in 'iu' else gdal.GDT_Float32))
        ds.SetGeoTransform(self.transform)
        if self.wkt:
            ds.SetProjection(self.wkt)
        b = ds.GetRasterBand(1); b.WriteArray(a); b.SetNoDataValue(0 if a.dtype.kind in 'iu' else float('nan'))
        return ds


def read(path, band=1, whole=False):
    """A band as float32 with NaN for no data, or as int32 with 0 for no data."""
    ds = gdal.Open(str(path))
    b = ds.GetRasterBand(band)
    a, nodata = b.ReadAsArray(), b.GetNoDataValue()
    mask = np.zeros(a.shape, bool) if nodata is None or nodata != nodata else a == a.dtype.type(nodata)
    if whole:
        a = np.where(mask | ~np.isfinite(a), 0, a).astype(np.int32)
    else:
        a = a.astype(np.float32) * np.float32(b.GetScale() or 1) + np.float32(b.GetOffset() or 0)
        a[mask] = np.nan
    return Grid(a, ds.GetGeoTransform(), ds.GetProjection())


def create(path, shape, transform, wkt, kind='f', description=''):
    """An empty compressed, tiled GeoTIFF, to be filled and then finished."""
    kind, nodata, predictor = {'f': (gdal.GDT_Float32, -9999.0, 3), 'b': (gdal.GDT_Byte, 255, 2), 'i': (gdal.GDT_Int32, 0, 2)}[kind]
    ds = gdal.GetDriverByName('GTiff').Create(str(path), shape[1], shape[0], 1, kind,
                                              ['TILED=YES', 'COMPRESS=DEFLATE', f'PREDICTOR={predictor}', 'BIGTIFF=IF_SAFER', 'NUM_THREADS=ALL_CPUS'])
    ds.SetGeoTransform(transform)
    if wkt:
        ds.SetProjection(wkt)
    b = ds.GetRasterBand(1); b.SetNoDataValue(nodata); b.SetDescription(description)
    return ds


def finish(ds, smooth=True, statistics=True):
    """Overviews, so big rasters stay quick to draw, and statistics for the colors."""
    levels = [n for n in (2, 4, 8, 16, 32, 64) if max(ds.RasterXSize, ds.RasterYSize) / n > 256]
    if levels:
        ds.BuildOverviews('AVERAGE' if smooth else 'NEAREST', levels)
    if statistics:
        ds.GetRasterBand(1).ComputeStatistics(True)
    ds.FlushCache()


def write(path, grid, description=''):
    a = grid.array; real = a.dtype.kind == 'f'
    ds = create(path, a.shape, grid.transform, grid.wkt, 'f' if real else 'b' if a.dtype == np.uint8 else 'i', description)
    ds.GetRasterBand(1).WriteArray(np.where(np.isnan(a), -9999.0, a).astype(np.float32) if real else a)
    finish(ds, real, np.isfinite(a).any() and a.dtype != np.uint8)
    return str(path)


def match(grid, to, smooth=True):
    """The same raster on another raster's grid."""
    if grid.shape == to.shape and np.allclose(grid.transform, to.transform) and grid.srs.IsSame(to.srs):
        return grid
    whole = grid.array.dtype.kind in 'iu'
    out = to.like(np.full(to.shape, 0 if whole else np.nan, np.int32 if whole else np.float32)).dataset()
    coarser = abs(to.transform[1]) > 1.5 * abs(grid.transform[1])
    how = gdal.GRA_NearestNeighbor if whole or not smooth else gdal.GRA_Average if coarser else gdal.GRA_Bilinear
    gdal.Warp(out, grid.dataset(), resampleAlg=how)
    a = out.ReadAsArray()
    return to.like(a.astype(np.int32) if whole else a.astype(np.float32))


def rasterize(shapes, to, touched=False):
    """Burn (wkb, number) pairs into an int32 raster on another raster's grid."""
    out = to.like(np.zeros(to.shape, np.int32))
    ds = out.dataset()
    src = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown)
    layer = src.CreateLayer('m', to.srs if to.wkt else None)
    layer.CreateField(ogr.FieldDefn('v', ogr.OFTInteger))
    for wkb, value in shapes:
        f = ogr.Feature(layer.GetLayerDefn()); f.SetGeometry(ogr.CreateGeometryFromWkb(bytes(wkb))); f['v'] = int(value)
        layer.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], layer, options=['ATTRIBUTE=v'] + (['ALL_TOUCHED=TRUE'] if touched else []))
    return out.like(ds.ReadAsArray().astype(np.int32))

// Vidéo EVI2 MODIS, France métropolitaine et outre-mer, 2000 à aujourd'hui (étape 1 sur 2, à coller dans le Code Editor de GEE).
// GEE exporte une vidéo par territoire dans sa projection (Lambert-93, UTM pour les DROM) ; habillage_video.py assemble ensuite la mise en page.
// etape 1 : 6 masques (territoire sans les plans d'eau) enregistrés en assets, à lancer une seule fois.
// etape 2 : vidéos france_evi2_<ZONE>_<ANNEE>.mp4 et CSV des dates, exportés vers Google Drive.
// EVI2 = 2.5 * (PIR - R) / (PIR + 2.4 * R + 1) (Jiang et al. 2008), calculé sur MOD13Q1 v6.1.
// Les grilles ZONES doivent rester identiques à celles de habillage_video.py.

var CONFIG = {
  etape: 1,
  assetDir: 'projects/cefemodisessai/assets/', // à remplacer par son propre projet Cloud
  dataset: 'MODIS/061/MOD13Q1',
  startDate: '2000-02-18',
  endDate: null, // null = aujourd'hui
  maxSummaryQA: 1, // 0 = bon, 1 = marginal, 2 = neige, 3 = nuage
  smoothing: 1, // médiane glissante sur ± n composites pour combler les nuages
  waterOccurrence: 50, // pixel traité comme de l'eau au-delà de 50 % d'occurrence (JRC GSW)
  anneesParMorceau: 5, // une vidéo par territoire et par tranche de 5 ans
  folder: 'GEE_exports',
  prefix: 'france_evi2'
};

var EVI2_VIS = {
  min: 0,
  max: 0.7,
  palette: ['f5ebad', 'e1cd73', 'c3b73b', '98a512', '6a9508', '39831c', '116d2a', '10542c', '193b23']
};
var COL = {bg: '12161b', nodata: '5b636d', snow: 'dde8f2'};

// Grille d'export de chaque territoire : projection, taille en pixels, emprise en mètres
var ZONES = [
  {id: 'FRA', crs: 'EPSG:2154', dims: '1074x1008', rect: [3139, 5993674, 1262941, 7176058], pick: 'point', pt: [2.5, 46.5]},
  {id: 'GLP', crs: 'EPSG:32620', dims: '364x272', rect: [599464, 1742842, 740696, 1848378], pick: 'rect'},
  {id: 'GUF', crs: 'EPSG:32622', dims: '364x558', rect: [76464, 163740, 456480, 746292], pick: 'point', pt: [-53.0, 4.0]},
  {id: 'MTQ', crs: 'EPSG:32620', dims: '364x272', rect: [662517, 1585151, 764073, 1661039], pick: 'rect'},
  {id: 'REU', crs: 'EPSG:32740', dims: '364x272', rect: [291637, 7627007, 400837, 7708607], pick: 'rect'},
  {id: 'MYT', crs: 'EPSG:32738', dims: '364x272', rect: [478071, 8557215, 554511, 8614335], pick: 'rect'}
];

var ETAPE = Number(CONFIG.etape);
print('Étape lancée :', ETAPE);

function region(z) {
  return ee.Geometry.Rectangle(z.rect, z.crs, false);
}

function maskId(z) {
  return CONFIG.assetDir + CONFIG.prefix + '_masque_' + z.id;
}

// Étape 1 : masques des territoires (limites LSIB 2017, plans d'eau JRC retirés)
if (ETAPE === 1) {
  var BOUNDS = ee.FeatureCollection('USDOS/LSIB/2017');
  var WATER = ee.Image('JRC/GSW1_4/GlobalSurfaceWater').select('occurrence').unmask(0).gte(CONFIG.waterOccurrence);
  ZONES.forEach(function(z) {
    var fc = z.pick === 'point' ? BOUNDS.filterBounds(ee.Geometry.Point(z.pt)) : BOUNDS.filterBounds(region(z));
    var mask = ee.Image(0).byte().paint(fc, 1).and(WATER.not()).rename('valid');
    if (z.id === 'FRA') {
      print('Masque métropole :', ui.Thumbnail({image: mask, params: {region: region(z), crs: z.crs, dimensions: 400, min: 0, max: 1}}));
    }
    Export.image.toAsset({
      image: mask.toByte(),
      description: CONFIG.prefix + '_masque_' + z.id,
      assetId: maskId(z),
      region: region(z),
      crs: z.crs,
      dimensions: z.dims,
      maxPixels: 1e9,
      pyramidingPolicy: {'.default': 'mode'}
    });
  });
}

// Collection MODIS et calcul de l'EVI2
var end = CONFIG.endDate ? ee.Date(CONFIG.endDate) : ee.Date(Date.now()).advance(1, 'day');
var mod = ee.ImageCollection(CONFIG.dataset).filterDate(CONFIG.startDate, end).sort('system:time_start');

function toEvi2(img) {
  var refl = img.select(['sur_refl_b01', 'sur_refl_b02']).resample('bilinear').multiply(0.0001);
  var evi2 = refl.expression('2.5 * (n - r) / (n + 2.4 * r + 1)', {n: refl.select('sur_refl_b02'), r: refl.select('sur_refl_b01')}).rename('EVI2');
  var ok = img.select('SummaryQA').lte(CONFIG.maxSummaryQA);
  return evi2.updateMask(ok).set('system:time_start', img.get('system:time_start'));
}
var evi2Col = mod.map(toEvi2);
var HALF_WINDOW = 16 * CONFIG.smoothing + 1; // en jours

// EVI2 d'un composite, trous de nuages comblés par la médiane des composites voisins
function frameEvi2(img) {
  if (CONFIG.smoothing === 0) return toEvi2(img);
  var t = ee.Date(img.get('system:time_start'));
  return evi2Col.filterDate(t.advance(-HALF_WINDOW, 'day'), t.advance(HALF_WINDOW, 'day')).median();
}

// Image RVB d'un composite : EVI2 en couleur, neige en blanc, territoire sans donnée en gris
function makeFrame(img, valid) {
  var vis = ee.ImageCollection([frameEvi2(img).visualize(EVI2_VIS), img.select('SummaryQA').eq(2).selfMask().visualize({palette: [COL.snow]})]).mosaic().updateMask(valid);
  var under = ee.Image(1).visualize({palette: [COL.bg]}).blend(valid.selfMask().visualize({palette: [COL.nodata]}));
  return under.blend(vis).toUint8().set('system:time_start', img.get('system:time_start'));
}

// Étape 2 : CSV des dates, puis une vidéo par territoire et par tranche d'années
if (ETAPE === 2) {
  print("Nombre d'images :", mod.size());

  var dates = ee.FeatureCollection(mod.map(function(img) {
    return ee.Feature(null, {date: ee.Date(img.get('system:time_start')).format('YYYY-MM-dd')});
  }));
  Export.table.toDrive({
    collection: dates,
    description: CONFIG.prefix + '_dates',
    folder: CONFIG.folder,
    fileNamePrefix: CONFIG.prefix + '_dates',
    fileFormat: 'CSV',
    selectors: ['date']
  });

  var test = mod.filterDate('2019-07-01', '2019-08-01').first();
  var anneeFin = new Date().getFullYear();
  ZONES.forEach(function(z) {
    var valid = ee.Image(maskId(z)).select('valid');
    if (z.id === 'FRA') {
      print('Aperçu métropole (juillet 2019) :', ui.Thumbnail({image: makeFrame(test, valid), params: {region: region(z), crs: z.crs, dimensions: 400, format: 'png'}}));
    }
    for (var y = 2000; y <= anneeFin; y += CONFIG.anneesParMorceau) {
      var morceau = mod.filterDate(ee.Date.fromYMD(y, 1, 1), ee.Date.fromYMD(y + CONFIG.anneesParMorceau, 1, 1));
      Export.video.toDrive({
        collection: morceau.map(function(img) { return makeFrame(img, valid); }),
        description: CONFIG.prefix + '_' + z.id + '_' + y,
        folder: CONFIG.folder,
        fileNamePrefix: CONFIG.prefix + '_' + z.id + '_' + y,
        framesPerSecond: 10,
        dimensions: z.dims,
        region: region(z),
        crs: z.crs,
        maxFrames: 2000
      });
    }
  });
}

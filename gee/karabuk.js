// CME434 | Parcel Atlas | Earth Engine Code Editor
// The region covers the complete OSM province polygon. No listing data is sent to Earth Engine.
// Run only in an account with access to a registered Earth Engine project.
var crs = 'EPSG:32636';
var transform40 = [40, 0, 423360, 0, -40, 4604160];
var frame = ee.Geometry.Rectangle([423360,4516160,513360,4604160],crs,false);
// Reference outline for display only. The exact OSM province polygon stays on the local backend.
var outline = ee.FeatureCollection('WM/geoLab/geoBoundaries/600/ADM1')
  .filterBounds(ee.Geometry.Point([32.623,41.196]));
print('Check one Karabük outline before capturing the map',outline.size(),outline.aggregate_array('shapeName'));
var day = '2026-09-09';
var pass = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(frame)
  .filterDate(day,ee.Date(day).advance(1,'day'))
  .filter(ee.Filter.eq('SENSING_ORBIT_NUMBER',64))
  .filter(ee.Filter.inList('MGRS_TILE',['36TVL','36TWL','36TVM','36TWM']))
  .sort('MGRS_TILE',false);
print('Check the four tiles and UTC acquisition times',pass.aggregate_array('system:index'),
      pass.aggregate_array('system:time_start').map(function(x){return ee.Date(x).format('YYYY-MM-dd HH:mm:ss');}));
print('Scene identifiers for the methods appendix', pass.aggregate_array('PRODUCT_ID'));
print('Percent cloud in each complete tile',pass.aggregate_array('CLOUDY_PIXEL_PERCENTAGE'));
var clean = function(img) {
  var scl=img.select('SCL');
  var keep=scl.eq(2).or(scl.eq(4)).or(scl.eq(5)).or(scl.eq(6)).or(scl.eq(7));
  return img.select(['B2','B3','B4','B8','B11','B12','SCL'],
    ['B02','B03','B04','B08','B11','B12','SCL']).updateMask(keep).toUint16();
};
var image = pass.map(clean).mosaic().clip(frame);
var ratio = function(a,b) {
  var x=image.select(a).float(), y=image.select(b).float();
  return x.subtract(y).divide(x.add(y).max(1));
};
var blue=image.select('B02').float(),green=image.select('B03').float();
var red=image.select('B04').float(),nir=image.select('B08').float();
var s1=image.select('B11').float(),s2=image.select('B12').float();
var bright=s1.add(red),dark=nir.add(blue);
var indices=ee.Image.cat([
  ratio('B08','B04').rename('ndvi'),ratio('B11','B08').rename('ndbi'),
  ratio('B03','B11').rename('mndwi'),ratio('B08','B12').rename('nbr'),
  bright.subtract(dark).divide(bright.add(dark).max(1)).rename('bsi')
]).setDefaultProjection(crs,transform40);
var means=indices.reduceNeighborhood({
  reducer:ee.Reducer.mean(),kernel:ee.Kernel.circle({radius:120,units:'meters',normalize:false})
}).rename(['ndvi','ndbi','mndwi','nbr','bsi']);
var rgb={bands:['B04','B03','B02'],min:0,max:2500,gamma:1.6};
Map.centerObject(outline,9);
Map.addLayer(image,rgb,'Karabük RGB | Sentinel-2A | '+day);
Map.addLayer(outline.style({color:'123c39',fillColor:'00000000',width:4}),{},'Outline shadow');
Map.addLayer(outline.style({color:'fff1c9',fillColor:'00000000',width:2}),{},'Province | geoBoundaries 6');
Map.addLayer(means.select('ndvi'),{min:-0.15,max:0.85,palette:['8d4831','ede6a5','075445']},'NDVI mean within 120 m',false);
Map.addLayer(means.select('ndbi'),{min:-0.6,max:0.5,palette:['143f4a','ece9cc','b64524']},'NDBI mean within 120 m',false);
Map.addLayer(means.select('mndwi'),{min:-0.9,max:0.5,palette:['dec884','f7f3df','286f9c']},'MNDWI mean within 120 m',false);
Map.add(ui.Label('Karabük Province, Türkiye  |  Sentinel-2A SR  |  9 September 2026 UTC',
 {position:'top-left',color:'#103F39',fontSize:'16px',fontWeight:'bold',padding:'10px'}));
Map.add(ui.Label('Modified Copernicus Sentinel data 2026  |  B4/B3/B2  |  geoBoundaries 6, CC BY 4.0  |  CME434',
 {position:'bottom-left',color:'#103F39',padding:'6px'}));
// Keep the 40 m frame for local neighbourhood calculations at the province edge.
// The app never calls GEE. Start the two tasks after checking the console output.
function emit(img,name,noData) {
  Export.image.toDrive({image:img,description:name,fileNamePrefix:name,
    folder:'CME434_ParcelAtlas',region:frame,crs:crs,crsTransform:transform40,
    maxPixels:1e8,fileFormat:'GeoTIFF',formatOptions:{cloudOptimized:true,noData:noData}});
}
emit(image.unmask(0,false).toUint16(),'karabuk_s2_20260909',0);
emit(means.unmask(-9999,false).toFloat(),'karabuk_means_20260909',-9999);

// Relève la position de chaque modèle Blender dans la scène (arbres, rochers, menhirs, bûches…)
// et l'écrit dans blender/placement.json, pour que blender/terrain.py calcule les ombres au bon endroit.
// Usage : node blender/dump.js   (Playwright installé ; THREE=chemin/three.min.js pour travailler hors ligne)
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const root=path.join(__dirname,'..');
(async()=>{
 const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 const p=await b.newPage();
 if(process.env.THREE)await p.route('**/three.min.js',r=>r.fulfill({body:fs.readFileSync(process.env.THREE),contentType:'text/javascript'}));
 await p.route('https://cdn.jsdelivr.net/**',r=>r.abort());
 await p.route('http://vallee/**',r=>{const f=path.join(root,new URL(r.request().url()).pathname);
  r.fulfill({body:fs.readFileSync(f),contentType:f.endsWith('.html')?'text/html':'application/octet-stream'})});
 await p.goto('http://vallee/index.html');
 await p.waitForFunction(()=>window.vallee&&window.vallee.ready,null,{timeout:30000});
 const data=await p.evaluate(()=>{const {scene,FIRE,fireY}=window.vallee,out={fire:[FIRE.x,fireY,FIRE.z],objects:{}};
  scene.updateMatrixWorld(true);
  scene.traverse(o=>{const n=o.geometry&&o.geometry.name;if(!n||!o.visible)return;const L=out.objects[n]=out.objects[n]||[];
   if(o.isInstancedMesh){for(let i=0;i<o.count;i++)L.push(Array.from(o.instanceMatrix.array.slice(i*16,i*16+16)))}
   else L.push(Array.from(o.matrixWorld.elements))});
  return out});
 fs.writeFileSync(path.join(__dirname,'placement.json'),JSON.stringify(data));
 console.log(Object.entries(data.objects).map(([k,v])=>k+' '+v.length).join(', '));
 await b.close()})();

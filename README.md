# Vallée au crépuscule VR

Scène de réalité virtuelle en écran partagé pour casque VR de smartphone (type Cardboard) : une vallée low-poly au coucher du soleil, avec forêt, lac, feu de camp, cercle de pierres et lucioles.

Ouvrez la page sur votre téléphone (via GitHub Pages), touchez le bouton de démarrage, puis placez le téléphone dans le casque.

## Modèles 3D (Blender)

Les arbres (2 épicéas, 1 pin sylvestre, 2 chênes, 1 bouleau, avec un vrai tronc et de vraies branches), rochers, buissons, herbes, roseaux, menhirs et bûches sont modélisés par le script Blender `blender/assets.py`, qui produit `assets.glb`. L'occlusion ambiante est calculée avec Cycles et intégrée aux couleurs des sommets, ce qui garde le rendu léger sur téléphone.

Pour régénérer les modèles :

```bash
pip install bpy pillow # Blender en module Python (Python 3.11)
python blender/assets.py
python blender/preview.py   # facultatif : rend les arbres côte à côte dans blender/preview.png
```

Si `assets.glb` ne peut pas être chargé, la page affiche les formes simples d'origine.

## Animaux (Blender)

La girafe, le cheval et le diplodocus sont modélisés par `blender/animals.py`, qui produit `animals.glb`. Chaque animal est un squelette d'articulations (hanches, genoux, cou, tête, queue) portant des pièces de corps. Chaque pièce est faite de formes simples fusionnées en une surface organique (remaillage par voxels), adoucie puis allégée. Le script ajoute ensuite les couleurs (robe, taches de la girafe, crinière, sabots) et l'occlusion ambiante calculée avec l'animal entier posé sur le sol. La page relit les articulations dans le fichier et les anime en marchant.

```bash
python blender/animals.py   # animaux -> animals.glb (quelques secondes)
```

Puis augmenter le numéro `?v=` de `animals.glb` dans `index.html`. Si le fichier ne peut pas être chargé, la page garde des animaux faits de formes simples.

## Sol, ombres et lumière (Blender)

`ground.jpg` est l'image du sol calculée par Cycles : herbe, terre, sable, roche, sentiers entre les lieux, ombres longues du soleil couchant portées par les arbres, menhirs et rochers, lumière du ciel et lueur du feu de camp. La page l'affiche telle quelle, sans calcul d'éclairage sur le téléphone.

Après une modification des modèles ou de leur placement, refaire dans l'ordre :

```bash
python blender/assets.py      # modèles -> assets.glb
node blender/dump.js          # positions des objets dans la page -> blender/placement.json (Playwright)
python blender/terrain.py     # sol -> ground.jpg (environ 2 min)
```

Puis augmenter les numéros `?v=` de `assets.glb` et `ground.jpg` dans `index.html`, pour que les navigateurs ne gardent pas l'ancienne version en cache.

## Version

Le numéro de version s'affiche en bas du menu (`<p id="ver" data-v="…">` dans `index.html`). L'augmenter à chaque mise en ligne (texte et `data-v`) : à l'ouverture, la page compare son numéro avec celui de la page en ligne et se recharge si une version plus récente existe, ce qui évite l'ancienne version gardée en cache.

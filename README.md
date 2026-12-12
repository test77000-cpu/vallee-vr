# Vallée au crépuscule VR

Scène de réalité virtuelle en écran partagé pour casque VR de smartphone (type Cardboard) : une vallée low-poly au coucher du soleil, avec forêt, lac, feu de camp, cercle de pierres et lucioles.

Ouvrez la page sur votre téléphone (via GitHub Pages), touchez le bouton de démarrage, puis placez le téléphone dans le casque.

## Modèles 3D (Blender)

Les arbres (2 épicéas, 1 pin sylvestre, 2 chênes, 1 bouleau, avec un vrai tronc et de vraies branches), rochers, buissons, herbes, roseaux, menhirs et bûches sont modélisés par le script Blender `blender/assets.py`, qui produit `assets.glb`. L'occlusion ambiante est calculée avec Cycles et intégrée aux couleurs des sommets, ce qui garde le rendu léger sur téléphone.

Pour régénérer les modèles :

```bash
pip install bpy        # Blender en module Python (Python 3.11)
python blender/assets.py
python blender/preview.py   # facultatif : rend les arbres côte à côte dans blender/preview.png
```

Si `assets.glb` ne peut pas être chargé, la page affiche les formes simples d'origine.

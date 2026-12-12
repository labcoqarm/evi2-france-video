# La végétation de la France en vidéo, 2000-2026

Une vidéo de l'indice de végétation EVI2, composite par composite, sur la France métropolitaine et les cinq départements d'outre-mer. Les images viennent du satellite MODIS ; Google Earth Engine les prépare et un script Python monte la vidéo finale.

![Une année de la vidéo (2023)](figures/annee_2023.gif)

https://github.com/user-attachments/assets/ac81c831-0218-4a68-a0e2-0dd2c38fa332

La vidéo complète en pleine qualité se télécharge ici : [france_evi2.mp4](https://github.com/labcoqarm/evi2-france-video/releases/latest/download/france_evi2.mp4) (MP4, 1080 x 1080, 67 Mo).

## Ce que montre la vidéo

Chaque image est un composite MODIS de 16 jours : 614 composites, du 18 février 2000 au 16 octobre 2026. Plus le vert est foncé, plus la végétation est active. On suit le cycle des saisons, les cultures moissonnées l'été, la neige sur les Alpes et les Pyrénées, et les années sèches.

![Juillet 2022](figures/apercu.png)

En juillet 2022, pendant la sécheresse, les plaines de l'ouest et du centre jaunissent, de la Bretagne au Bassin aquitain, quand le Massif central et l'est restent verts. Dans le même temps, la Guyane reste d'un vert uniforme.

La vidéo est carrée (1080 x 1080 px) pour rester lisible sur un téléphone comme sur un ordinateur. Elle dure 2 min 38 s, avec 4 composites par seconde, soit environ 6 s par année.

## Méthode

L'indice est l'EVI2 = 2,5 × (PIR − R) / (PIR + 2,4 × R + 1) (Jiang et al. 2008), calculé sur les réflectances rouge et proche infrarouge de MOD13Q1 v6.1 (250 m). Il sature moins que le NDVI sur les couverts denses, ce qui compte pour la Guyane.

Seuls les pixels « bons » ou « marginaux » (SummaryQA ≤ 1) sont gardés, et la neige (SummaryQA = 2) est affichée en blanc. Les trous laissés par les nuages sont comblés par la médiane des composites voisins (± 1) ; ce qui reste vide apparaît en gris.

Les limites des territoires viennent de la LSIB 2017 du Département d'État américain, et les plans d'eau (occurrence JRC Global Surface Water ≥ 50 %) sont retirés. Chaque territoire est exporté dans sa propre projection, Lambert-93 pour la métropole et UTM pour les DROM, puis Python assemble les six vidéos sans reprojection.

## Refaire la vidéo

1. Masques (GEE, environ 2 min). Coller `france_evi2_video.js` dans le Code Editor de Google Earth Engine, remplacer `assetDir` par son propre projet Cloud, laisser `etape: 1`, puis cliquer sur Run et sur Run all dans Tasks.
2. Vidéos (GEE, de 2 à 5 h). Passer à `etape: 2` et relancer. Le script crée 36 tâches (6 territoires × 6 tranches de 5 ans) et le CSV des dates, qui arrivent dans le dossier `GEE_exports` de Google Drive.
3. Téléchargement. Télécharger ce dossier Drive dans `GEE_exports/`, à côté des scripts. Les sous-dossiers du zip de Drive sont acceptés.
4. Montage (Python, environ 5 min). Installer les dépendances avec `pip install imageio imageio-ffmpeg pillow matplotlib numpy`, puis lancer `python habillage_video.py`. Sans argument, le script prend `GEE_exports` et le CSV trouvé dedans, ce qui permet de le lancer avec le bouton Run de Spyder.

`python habillage_video.py --max 10` fait un essai rapide sur 10 composites. `--cps 3` ralentit la vidéo, et `--sans-echelle` et `--sans-nord` retirent les barres d'échelle et les flèches du nord.

## Contenu du dépôt

```
france_evi2_video.js   export GEE : masques, vidéos par territoire, CSV des dates
habillage_video.py     montage : mise en page, date, frise, légende, échelles, nord, sources
GEE_exports/           sorties GEE (les MP4 ne sont pas versionnés, seul le CSV des dates l'est)
figures/               image et GIF du README
```

## Limites

- À 250 m, les petites îles de Guadeloupe et de Mayotte tiennent en quelques pixels.
- La Martinique et la Guadeloupe sont souvent grises : la couverture nuageuse y bouche beaucoup de composites.
- Terra, le satellite qui porte MODIS, est en fin de mission. Pour prolonger la série au-delà, il faudra passer à VIIRS (VNP13A1).

## Sources

NASA LP DAAC (MODIS MOD13Q1 v6.1), US Dept. of State (LSIB 2017), JRC (Global Surface Water). MODIS est diffusé sans restriction d'usage par la NASA, la LSIB est dans le domaine public, Global Surface Water est réutilisable librement avec mention de la source (Commission européenne). Jiang Z., Huete A., Didan K., Miura T. (2008), Development of a two-band enhanced vegetation index without a blue band, *Remote Sensing of Environment*, 112(10), 3833-3845.

Réalisation : Armand Lecoq, 2026.

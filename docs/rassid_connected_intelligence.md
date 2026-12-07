# RASSID AI · Intelligence financière connectée

## Utilisation locale

Depuis la racine, installez les dépendances avec `python -m pip install -r requirements.txt`, puis lancez `python -m streamlit run app.py`. La synthèse, les parcours, les audits et les simulations fonctionnent sans clé Gemini. L’application résout la version des données hebdomadaires avec les mécanismes d’approbation existants et utilise le classeur validé d’origine en l’absence de version approuvée applicable.

## Flux de données et contrôles

| Usage | Implémentation |
| --- | --- |
| 4.2 · Interprétation | `connected_intelligence.py` assemble les observations et calculs en affirmations typées avec identifiants, sources, dates, fréquence et unités. La synthèse est mise en cache selon les tables et leur version. Les analyses historiques et de flux utilisent les retours des outils existants. |
| 4.3 · Parcours | `connected_view.py` relie la synthèse, les flux, l’historique, la composition, l’investigation, la qualité des sources, les anomalies et l’Assistant. Le contexte de départ reste visible et les étapes utilisent les identifiants existants. Le bouton de l’Assistant soumet une question datée via le circuit habituel. |
| 4.4 · Transparence | `detection_coverage.py` lit les sorties des deux pipelines. Une observation est identifiée par catégorie, indicateur et date. L’audit mensuel fournit une ligne par observation et par méthode. |
| 4.5 · Interprétation contrôlée | Gemini peut sélectionner et ordonner des affirmations retenues par Python dans les rapports. Le texte, le type et les identifiants de preuve doivent être identiques à la version déterministe. L’Assistant et l’investigation conservent leur sélection contrainte d’outils ou de plans et leur rédaction factuelle locale. Les estimations expérimentales conservent leurs critères de validation chronologique. |
| 4.6 · Simulations | Le laboratoire réutilise le rapprochement, les montants de référence, le calcul de choc et le calcul de part existants. Le module de tests de résistance reste disponible pour les chocs de valorisation par exposition. |
| 4.7 · Marché | « L’essentiel du marché » présente le total OPCVM publié, les plus grands écarts absolus sur les actifs nets, les flux du même rapport, les signaux statistiques disponibles et une prochaine analyse. |

Les statistiques hebdomadaires et les bilans mensuels restent séparés. La comparaison des publications hebdomadaires consécutives reprend la tolérance de 4 à 10 jours de l’analyse historique. Le signal hebdomadaire utilise le calcul distinct à sept jours exactement. Un dénominateur nul rend le taux indisponible. Les flux sont comparés aux souscriptions et aux rachats du même rapport. Les sources ne précisent pas l’intervalle cumulé des flux et le tableau de bord ne calcule pas de cumul. Les montants hebdomadaires restent à l’échelle des classeurs.

Le MAD hebdomadaire compare chaque variation à 26 variations historiques valides au maximum, avec au moins huit observations et un seuil strict de 3,5 en valeur absolue. L’éligibilité hebdomadaire requiert une variation calculable et un historique suffisant. Un score indéfini peut donc exclure une observation éligible de l’ensemble analysé. L’éligibilité mensuelle correspond à une fenêtre d’archive disponible pour la cible. Les deux modèles peuvent ensuite produire zéro, un ou deux scores pour ce mois. Le taux de signalement décrit une proportion d’observations signalées parmi les observations analysées. Les signaux au seuil de chaque méthode sont directement retenus, sans second filtre.

Pour un choc appliqué au rapport courant, le montant simulé est le montant publié multiplié par `1 + choc / 100`. Pour remplacer une variation observée, ce facteur s’applique au rapport antérieur comparable, puis l’écart est mesuré par rapport au montant courant. Pour chaque scénario compatible, on ajoute la somme des écarts au total publié et on recalcule les parts. Les souscriptions et les rachats sont simulés séparément et donnent un flux net hypothétique. Les simulations restent des exercices d’hypothèses.

## Démonstration jury · données effectivement disponibles

1. Ouvrir le tableau de bord. Le rapport du 9 novembre 2026 indique un actif net total de 832 893 254 046,76 contre 817 896 726 807,09 le 30 octobre, soit +1,83 % en dix jours. Le rapport du 9 novembre publie 28 503 666 394,27 de souscriptions, 19 597 911 398,30 de rachats, et 8 905 754 995,97 de flux nets calculés. Les lignes sources et l’intervalle sont consultables sous « Preuves et limites ».
2. Dans les signaux récents, ouvrir l’examen de la catégorie **Monétaire du 9 octobre 2026**. Le signal correspond à une variation de **+18,87 %** sur sept jours et à un score robuste de **+4,77**. Générer la note d’investigation pour voir la référence et les limites. La conclusion documentée est le franchissement d’un seuil statistique.
3. Suivre « Vérifier les sources et la couverture ». Dans l’audit hebdomadaire du tableau de bord, vérifier la réconciliation **308 observations**, **175 éligibles et analysées**, **133 sans score**, **7 signaux**, **168 observations analysées sans signal**. La couverture est de **56,82 %** et le taux de signalement de **4,00 %**. Télécharger la liste horodatée des observations et de leurs sources.
4. Ouvrir l’Assistant depuis le parcours ou vérifier les signaux mensuels avec une sélection explicite du bilan. Les bilans mensuels répondent à une autre question que le signal hebdomadaire du 9 octobre.
5. Dans le laboratoire, utiliser « Actif net publié », sélectionner **Actions** et appliquer **−10 %** au 9 novembre. Le montant scénario est **63 656 561 017,73**, le total ajusté **825 820 302 822,57** et la part **7,71 %**. Passer à « Remplacer la variation observée » pour comparer une hypothèse appliquée à la base du 30 octobre. Télécharger le CSV de simulation.

## Vérification et limites

- La première exécution de la suite a donné 193 réussites et un échec. Le contenu du CSV d’audit correspondait après normalisation LF du fichier de référence extrait par Git sous Windows. Le test conserve la comparaison des octets après cette seule normalisation de lecture.
- La suite finale, relancée dans un nouveau processus, donne **210 tests réussis, aucun échec et aucun test ignoré**.
- Contrôle mensuel réel pour Actions, indicateur `actif`, sensibilité moyenne, de décembre 2011 à août 2026 : 177 mois dans le périmètre, 35 éligibles et analysés, 142 sans score et 7 signaux uniques. La couverture est de 19,77 % et le taux de signalement est de 20 %.
- Le contrôle protégé vérifie Explainable AI, son câblage, ses dépendances et les neuf classeurs originaux. Vérifier le radar avec `git diff HEAD -- src/risk_radar.py`.
- Les parcours transmettent le contexte et un prompt volontaire. Les anciens écrans conservent leurs propres filtres. Les choix de dates et de catégories s’effectuent explicitement lorsqu’un écran travaille sur une autre fréquence ou version. Les étapes sont marquées comme terminées lorsque l’utilisateur suit le bouton du parcours.
- L’audit ne recrée pas des observations rejetées en amont du chargement. Les doublons et autres contrôles d’intégrité restent dans le Centre de qualité des données. Les motifs mensuels distinguent les statuts de MAD. Pour Isolation Forest, le moteur n’enregistre pas la raison détaillée de chaque score indisponible.
- Les sorties narratives sont contrôlées par construction et par sélection exacte. Il n’existe pas de validation sémantique de texte libre. La langue des nouvelles sections est le français, y compris dans l’interface anglaise.
- Aucun service ou paquet d’exécution supplémentaire. Playwright est utilisé uniquement pour les vérifications hors production. La compatibilité avec Streamlit Community Cloud repose sur l’environnement et les dépendances existants. La validation du service hébergé reste séparée.

Relancer la régression avec `python -m pytest -q`. Le scénario navigateur se lance avec `python tests/browser_acceptance.py --executable <chemin-vers-Edge> --connected --screenshots docs/rassid-screenshots/connected`, depuis un environnement de test avec Playwright.

Le parcours Edge a réussi avec Gemini désactivé sur ordinateur (1440 × 900), tablette (768 × 1024) et mobile (390 × 844). Les six espaces ont été visités sur chaque format. Sur ordinateur, le test a aussi vérifié le changement vers l’anglais, l’investigation Monétaire, les vues historiques, les flux, les portefeuilles, les prévisions, la simulation de remplacement, le rapport PDF et les téléchargements CSV hebdomadaire et mensuel. Le contrôle de retour à l’accueil a mesuré zéro pixel de débordement horizontal et aucune erreur JavaScript sur les trois formats. [Captures](rassid-screenshots/connected)

## Fichiers de cette évolution

- Nouveaux services et composants : `src/connected_intelligence.py`, `src/connected_view.py`, `src/detection_coverage.py`.
- Intégrations : `app.py`, `src/executive_home.py`, `src/intelligence_view.py`, `src/copilot_view.py`, `src/financial_report.py`, `src/forecast_view.py`, `src/historical_anomaly_view.py`, `src/scenario.py`, `src/scenario_view.py`.
- Vérification : `tests/test_connected_intelligence.py`, `tests/test_historical_opcvm.py`, `tests/browser_acceptance.py`.
- Documentation et captures : `docs/rassid_connected_intelligence.md`, `docs/v3_progress.md`, `docs/rassid-screenshots/connected/`.

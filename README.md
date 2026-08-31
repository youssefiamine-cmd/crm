# docker-commercial-jaltest

Environnement Docker dédié au module **commercial_jaltest**. Séparé du serveur
natif du poste et du projet `jaltest_service` (`C:\OdooProjects\docker-odoo-v2`) :
aucun port, nom de conteneur, volume, réseau ni nom de base en commun.

## Disposition des dossiers — tout est local au projet

Ce dossier est **autonome**, calqué sur la forme de `docker-odoo-v2` : les
addons, la base et le filestore vivent tous en bind mount **sous le projet**,
plus aucun volume Docker nommé.

```
docker-commercial-jaltest\
├─ docker-compose.yml
├─ .env                     # mot de passe — jamais commité
├─ config\odoo.conf
├─ commercial_addons\       # COPIE du module (voir ci-dessous) — ignorée par git
│  └─ commercial_jaltest\
├─ postgres\                # données Postgres (bind mount) — ignorées par git
├─ filestore\               # filestore Odoo (bind mount) — ignorées par git
└─ logs\
```

| dans le conteneur | monté depuis | contenu |
|---|---|---|
| `/mnt/extra-addons` | `./commercial_addons` | le module (copie) |
| `/var/lib/postgresql` | `./postgres` | le cluster Postgres |
| `/var/lib/odoo` | `./filestore` | le filestore |

Le point de montage Postgres est `/var/lib/postgresql` (et non `.../data`) :
c'est une exigence de **postgres 18+**, qui refuse le montage sur `.../data` ;
`docker-odoo-v2` monte `.../data` parce qu'il tourne en **postgres 17**.

### `./commercial_addons` est une COPIE, pas l'arbre git

Le module éditable — celui qui porte le `.git`, le remote et l'historique —
reste à :

```
C:\OdooProjects\commercial_addons\commercial_jaltest
```

C'est là qu'on édite et qu'on `git push`. `./commercial_addons\commercial_jaltest`
n'en est qu'une **copie sans `.git`** : c'est elle que lit le conteneur.

**Conséquence : un changement de code ne se voit PAS tant qu'il n'est pas
recopié.** Après chaque édition (ou `git pull`) dans l'original, rejouer la
copie avant de redémarrer :

```powershell
robocopy C:\OdooProjects\commercial_addons\commercial_jaltest `
         C:\OdooProjects\docker-commercial-jaltest\commercial_addons\commercial_jaltest `
         /MIR /XD .git
docker compose restart odoo
```

`/XD .git` garde la copie propre ; `/MIR` reflète aussi les suppressions. La
copie n'est jamais committée dans ce dépôt-ci (voir `.gitignore`) : elle a déjà
son propre dépôt ailleurs.

### Base et filestore : à RE-restaurer une fois

Le passage aux bind mounts **abandonne** les anciens volumes nommés
`cj_pgdata` et `cj_filestore`. Leur contenu n'est pas déplacé : `./postgres` et
`./filestore` démarrent **vides**. Il faut donc rejouer **les deux** parties de
la restauration (base + filestore, section plus bas) une fois de plus. Les
anciens volumes existent peut-être encore côté Docker, mais plus rien ne les
monte.

## À faire avant le premier démarrage

Deux valeurs sont volontairement **vides** et doivent être saisies à la main :

| fichier | clé |
|---|---|
| `.env` | `POSTGRES_PASSWORD=` |
| `config/odoo.conf` | `db_password =` et `admin_passwd =` |

`POSTGRES_PASSWORD` et `db_password` doivent être **identiques**, sinon Odoo ne
se connecte pas à sa base. Tant que `POSTGRES_PASSWORD` est vide, Postgres
refuse de démarrer avec *« Database is uninitialized and superuser password is
not specified »* — l'oubli échoue bruyamment, ce qui est voulu.

**Ne pas réutiliser le mot de passe du poste ni celui de `docker-odoo-v2`** :
cette chaîne figure déjà dans 22 commits de l'historique de `commercial_jaltest`.

## Commandes

```powershell
cd C:\OdooProjects\docker-commercial-jaltest

docker compose up -d          # démarrer
docker compose ps             # état des deux conteneurs
docker compose down           # arrêter (les données SURVIVENT)
```

La base et le filestore sont désormais des **bind mounts** (`./postgres`,
`./filestore`) : `down` seul ne perd rien, et `down -v` ne les efface **pas**
non plus — un bind mount n'est pas un volume nommé. Pour repartir de zéro, on
supprime les dossiers `postgres\` et `filestore\` à la main.

```powershell
docker compose logs -f odoo   # sortie standard du conteneur
Get-Content .\logs\odoo.log -Tail 50 -Wait   # le journal détaillé
```

Les deux, parce que `odoo.conf` fixe `logfile` : l'essentiel part dans
`logs\odoo.log` et `docker compose logs` reste clairsemé. Commenter la ligne
`logfile` pour tout renvoyer vers `docker compose logs`.

Odoo répond ensuite sur **http://localhost:8071**.

## Carte des ports — qui possède quoi

| port hôte | projet | service |
|---|---|---|
| **8069** | serveur **natif** du poste | Odoo |
| **5432** | Postgres **natif** | base `commercial_jaltest_db` |
| 8070 / 8073 | `docker-odoo-v2` (**jaltest_service**) | Odoo / longpolling |
| 5433 | `docker-odoo-v2` | `postgres_db_dev` |
| **8071** | **ce projet** | Odoo |
| **8074** | **ce projet** | longpolling |
| **5434** | **ce projet** | `cj_postgres` |

Conteneurs : `cj_odoo`, `cj_postgres` — jamais `odoo19_dev` ni `postgres_db_dev`.
Données : bind mounts locaux `./postgres` et `./filestore` (plus de volume
nommé). Réseau : `cj-network`.

## Restauration — DEUX parties, jamais une seule

Un `pg_dump` **ne contient pas le filestore**. Les trois PDF du dossier
(`quotation_pdf`, `signed_quotation_pdf`, `invoice_pdf`) sont déclarés
`attachment=True` : leurs octets sont sur le disque, pas dans Postgres.
Restaurer la base seule redonne des pièces jointes **toutes cassées**.

### 1. La base

PowerShell ne redirige pas correctement un fichier binaire avec `<` : on copie
le dump **dans** le conteneur, puis on restaure depuis là.

```powershell
docker compose stop odoo          # Odoo ne doit pas tenir de connexion
docker cp C:\Temp\before_uninstall.dump cj_postgres:/tmp/before_uninstall.dump

docker compose exec -T db psql -U odoo -d postgres `
    -c "DROP DATABASE IF EXISTS commercial_jaltest;"
docker compose exec -T db psql -U odoo -d postgres `
    -c "CREATE DATABASE commercial_jaltest OWNER odoo;"

docker compose exec -T db pg_restore -U odoo -d commercial_jaltest `
    --no-owner /tmp/before_uninstall.dump
```

### Versions de Postgres : la restauration ne marche que dans UN sens

L'archive `before_uninstall.dump` a été écrite par **pg_dump 16.14**, depuis le
Postgres **16.14** du poste (service `PostgreSQL_For_Odoo`). Le conteneur, lui,
tourne **postgres:18**.

- **poste → conteneur : OK.** Un `pg_restore` 18 lit sans peine une archive
  produite par un pg_dump 16. Mesuré : sortie vide, code de retour 0.
- **conteneur → poste : NON.** Un dump pris ici sort au format 18 et le
  Postgres 16 du poste le **refusera**. Il n'y a pas de chemin de retour par
  `pg_dump`/`pg_restore` : pour repartir vers le natif, il faut re-dumper avec
  un client 16, ou passer par un export SQL en clair.

C'est asymétrique et silencieux jusqu'au moment où l'on en a besoin.

### 2. Le filestore

Source sur ce poste :

```
C:\Users\Hamza\AppData\Local\OpenERP S.A\Odoo\filestore\commercial_jaltest_db
```

(522 fichiers, ~72,6 Mo à la dernière mesure.)

### Le chemin n'est PAS /var/lib/odoo/filestore — c'est le piège

Ce `odoo.conf` ne déclare **aucun `data_dir`**. Odoo retombe donc sur son
défaut, `$HOME/.local/share/Odoo`, et `HOME` vaut `/var/lib/odoo` pour
l'utilisateur `odoo` de l'image. Le filestore vit donc à :

```
/var/lib/odoo/.local/share/Odoo/filestore/<nom_de_la_base>
```

et **pas** à `/var/lib/odoo/filestore/<nom_de_la_base>`. La preuve est dans le
volume lui-même : au premier démarrage Odoo y a créé `.local/share/Odoo/addons`
et `.local/share/Odoo/sessions`, les deux voisins du filestore dans `data_dir`.

Copier au mauvais endroit ne produit **aucune erreur** : Odoo crée simplement un
filestore vide à côté, et chaque pièce jointe renvoie un 404 le jour où on
l'ouvre. C'est le mode de panne le plus coûteux du montage, parce qu'il est
muet.

```powershell
docker compose start odoo
docker compose exec -u root odoo mkdir -p /var/lib/odoo/.local/share/Odoo/filestore
docker cp "C:\Users\Hamza\AppData\Local\OpenERP S.A\Odoo\filestore\commercial_jaltest_db" `
          cj_odoo:/var/lib/odoo/.local/share/Odoo/filestore/commercial_jaltest
docker compose exec -u root odoo chown -R odoo:odoo /var/lib/odoo/.local/share/Odoo/filestore
docker compose restart odoo
```

**Le dossier doit s'appeler `commercial_jaltest`, pas `commercial_jaltest_db`.**
Odoo cherche le filestore sous le nom de la BASE. La source s'appelle
`commercial_jaltest_db` (nom natif), la cible `commercial_jaltest` (nom dans le
conteneur) : le `docker cp` ci-dessus fait le renommage. Deux façons de se
tromper, donc — le dossier parent et le nom du dossier — et les deux échouent
en silence.

Le `mkdir` doit précéder le `docker cp` : ce dernier ne crée pas de répertoire
intermédiaire. Et il faut que le conteneur tourne pour `exec`, alors que
`docker cp` fonctionne même à l'arrêt.

Vérification (mesuré le 10/08/2026) : **508 fichiers, ~71,5 Mo** côté poste,
508 fichiers côté conteneur, tous `odoo:odoo`.

```powershell
docker compose exec odoo sh -c "find /var/lib/odoo/.local/share/Odoo/filestore/commercial_jaltest -type f | wc -l"
docker compose exec odoo sh -c "find /var/lib/odoo/.local/share/Odoo/filestore/commercial_jaltest -type f -printf '%u:%g\n' | sort -u"
```

## Un changement de version exige un `-u` explicite

Même règle que sur les deux postes natifs. Une colonne voyage comme du code,
pas comme de la donnée : `git pull` apporte la définition du champ, la base du
conteneur n'a la colonne qu'après un `-u`. Sans lui, la première lecture lève
`UndefinedColumn` et l'utilisateur voit une **page 500**, pas un écran dégradé.

```powershell
docker compose exec odoo odoo -c /etc/odoo/odoo.conf -d commercial_jaltest `
    -u commercial_jaltest --stop-after-init
docker compose restart odoo
```

Le conteneur démarre sans `-u` : rien ne se met à jour tout seul. Un répertoire
de migration ne s'exécute que si
`installed_version < dir_version <= manifest_version`.

Pour lancer les tests dans le conteneur :

```powershell
docker compose exec odoo odoo -c /etc/odoo/odoo.conf -d commercial_jaltest `
    -u commercial_jaltest --test-enable --test-tags /commercial_jaltest `
    --stop-after-init
```

## Le conteneur et le poste ne portent PAS les mêmes modules

Le nom du fichier le dit : `before_uninstall.dump` a été pris **avant** la
désinstallation des huit applications faite sur le poste. Le conteneur en
hérite donc, et les deux environnements ont divergé :

| application | conteneur | poste natif |
|---|---|---|
| `account` (Facturation) | **installé** | désinstallé |
| `sale` / `sale_management` (Ventes) | **installé** | désinstallé |
| `hr` (Employés) | **installé** | désinstallé |
| `project`, `project_todo` | **installé** | désinstallé |
| `survey` (Sondages) | **installé** | désinstallé |
| `mass_mailing` (Email Marketing) | **installé** | désinstallé |
| `spreadsheet_dashboard` | **installé** | désinstallé |

Mesuré après restauration : **87 modules installés** dans le conteneur, contre
**53** sur le poste. Et 79 tables `account_*` sont présentes ici, là où le poste
n'en garde que six, orphelines.

**Ce n'est ni un défaut ni un reste à nettoyer** : c'est l'état d'avant, celui
que le dump a figé. Le conteneur est donc l'endroit où l'on peut encore voir un
`sale.order` ou un `account.move` — le poste, non. À l'inverse, un écran qui
marche ici peut échouer nativement faute du module correspondant.

`calendar`, `contacts` et `mail` sont installés des deux côtés :
`commercial_jaltest` en dépend et ne démarrerait pas sans eux.

Pour aligner le conteneur sur le poste, il faudrait y rejouer les huit
désinstallations — opération distincte, non faite ici.

## Ce que ce dossier ne fait pas

- Il ne touche pas au serveur natif du port 8069, qui se lance et s'arrête à la
  main.
- Il ne touche à rien dans `C:\OdooProjects\docker-odoo-v2`.
- Il ne modifie pas l'original du module : `./commercial_addons` est une
  **copie**. L'arbre éditable avec son `.git` reste à
  `C:\OdooProjects\commercial_addons\commercial_jaltest`, et c'est lui qu'on
  édite et qu'on pousse. Éditer la copie serait perdre son travail à la
  prochaine recopie.

## L'image, et sa dérive

`odoo:19.0` est une étiquette **glissante**. Le poste natif tourne
`19.0.20260711`, et il n'existe pas d'étiquette publiée correspondant à ce build
exact. Le conteneur s'écartera donc du natif au fil des `docker pull` — neuf
jours d'écart avaient déjà suffi à déplacer des numéros de ligne entre
`20260702` et `20260711`.

Pour figer : relever le digest après le premier pull
(`docker image inspect odoo:19.0 --format '{{index .RepoDigests 0}}'`) et
remplacer `image: odoo:19.0` par `image: odoo@sha256:...`.

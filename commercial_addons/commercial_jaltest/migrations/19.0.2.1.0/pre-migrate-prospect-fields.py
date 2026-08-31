# Part of the Commercial Jaltest project.
"""Reprise des anciens champs de qualification vers les nouveaux.

Sans ce script, l'étape 2 détruirait des données : Odoo supprime la colonne
d'un champ retiré du modèle. On crée donc les nouvelles colonnes à la main et
on y recopie l'ancien contenu AVANT que le registre ne soit mis à jour.

Correspondances :
  - les six cases « besoins » + leurs détails  -> jaltest_needs (texte libre)
  - license_type                               -> jaltest_license_type
  - source_id                                  -> social_source
  - activity_sector / fleet_size               -> ajoutés en fin de jaltest_needs
"""

# source_id et social_source occupent la même place : un canal d'acquisition.
SOURCE_MAP = {
    'phone': 'telephone',
    'salon': 'salon',
    'website': 'site_web',
    # 'visit' et 'referral' n'ont pas d'équivalent : ils tombent sur 'autre'
    # plutôt que d'être perdus.
    'visit': 'autre',
    'referral': 'autre',
}

# Le texte repris doit rester lisible : on écrit « Licence (AGV) », pas la
# clé technique « agv ».
LICENSE_LABELS = {
    'trucks': "Trucks",
    'agv': "AGV",
    'ohw': "OHW",
    'marine': "Marine",
    'full': "Full",
}


def _column_exists(cr, table, column):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
    """, (table, column))
    return bool(cr.fetchone())


def migrate(cr, version):
    if not version:
        return

    # Les nouvelles colonnes sont créées ici : le registre ne les connaît pas
    # encore, mais _auto_init les conservera telles quelles ensuite.
    for column, coltype in (
        ('jaltest_needs', 'text'),
        ('jaltest_license_type', 'varchar'),
        ('social_source', 'varchar'),
        ('prospect_status', 'varchar'),
        ('prospect_date', 'date'),
        ('import_batch', 'varchar'),
    ):
        cr.execute(f'ALTER TABLE res_partner ADD COLUMN IF NOT EXISTS "{column}" {coltype}')

    # --- Besoins : concaténation des cases cochées ---------------------
    labels = [
        ('need_license', "Licence", 'license_type'),
        ('need_cable', "Câbles", 'cable_detail'),
        ('need_device', "Interface", 'device_model'),
        ('need_update', "Mise à jour", None),
        ('need_training', "Formation", None),
        ('need_other', "Autre", 'need_other_detail'),
    ]
    pieces = []
    for flag, label, detail in labels:
        if not _column_exists(cr, 'res_partner', flag):
            continue
        if detail == 'license_type' and _column_exists(cr, 'res_partner', detail):
            # Le détail de la licence est une sélection : on écrit son libellé.
            cases = " ".join(
                f"WHEN license_type = '{key}' THEN ' ({lbl})'"
                for key, lbl in LICENSE_LABELS.items()
            )
            pieces.append(
                f"CASE WHEN {flag} THEN '{label}' || COALESCE(CASE {cases} END, '') END"
            )
        elif detail and _column_exists(cr, 'res_partner', detail):
            pieces.append(
                f"""CASE WHEN {flag} THEN '{label}' ||
                        CASE WHEN {detail} IS NOT NULL AND {detail} != ''
                             THEN ' (' || {detail} || ')' ELSE '' END
                    END"""
            )
        else:
            pieces.append(f"CASE WHEN {flag} THEN '{label}' END")

    if pieces:
        cr.execute(f"""
            UPDATE res_partner
               SET jaltest_needs = concat_ws(', ', {', '.join(pieces)})
             WHERE jaltest_needs IS NULL
               AND concat_ws(', ', {', '.join(pieces)}) != ''
        """)

    # --- Secteur et parc : conservés en fin de texte plutôt que perdus --
    has_sector = _column_exists(cr, 'res_partner', 'activity_sector')
    has_fleet = _column_exists(cr, 'res_partner', 'fleet_size')
    if has_sector or has_fleet:
        extra = []
        if has_sector:
            extra.append("CASE WHEN activity_sector IS NOT NULL AND activity_sector != ''"
                         " THEN 'Secteur : ' || activity_sector END")
        if has_fleet:
            extra.append("CASE WHEN fleet_size IS NOT NULL AND fleet_size > 0"
                         " THEN 'Parc : ' || fleet_size || ' véhicule(s)' END")
        cr.execute(f"""
            UPDATE res_partner
               SET jaltest_needs = concat_ws(E'\\n',
                       NULLIF(jaltest_needs, ''), {', '.join(extra)})
             WHERE concat_ws(', ', {', '.join(extra)}) != ''
        """)

    # --- Type de licence ------------------------------------------------
    if _column_exists(cr, 'res_partner', 'license_type'):
        cr.execute("""
            UPDATE res_partner SET jaltest_license_type = license_type
             WHERE license_type IS NOT NULL AND jaltest_license_type IS NULL
        """)

    # --- Origine --------------------------------------------------------
    if _column_exists(cr, 'res_partner', 'source_id'):
        for old, new in SOURCE_MAP.items():
            cr.execute("""
                UPDATE res_partner SET social_source = %s
                 WHERE source_id = %s AND social_source IS NULL
            """, (new, old))

    # --- Statut : jamais deviné, tout le monde part « à qualifier » -----
    cr.execute("""
        UPDATE res_partner SET prospect_status = 'pending'
         WHERE prospect_status IS NULL AND commercial_stage IS NOT NULL
    """)

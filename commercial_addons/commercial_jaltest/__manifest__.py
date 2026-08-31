# Part of the Commercial Jaltest project.
{
    'name': "Commercial Jaltest",
    'version': '19.0.15.0.0',
    'category': 'Sales',
    'summary': "Import de prospects, passage en contact et suivi documentaire Jaltest",
    'description': """
Commercial Jaltest
==================

Un seul parcours : importer des prospects depuis un fichier Excel, sélectionner
les prospects intéressés, les passer en contact en un clic, puis travailler
chaque contact dans un formulaire sans onglets, où six sections nommées se
succèdent et où chacune ne s'affiche qu'à l'étape qui la concerne.

Ce module est autonome : il ne dépend que de modules standards d'Odoo et n'a
aucun lien avec le module « Jaltest Service ».
    """,
    'author': "Commercial Jaltest",
    'website': "https://www.jaltest.com",
    'license': 'LGPL-3',
    # Ni sale_management ni account : le module ne crée plus ni devis ni
    # facture. Les PDF sont produits hors d'Odoo et simplement téléversés.
    'depends': [
        'base',
        'mail',
        'calendar',
        'contacts',
    ],
    'data': [
        # Sécurité : les groupes doivent exister avant tout le reste.
        'security/commercial_security.xml',
        'security/ir.model.access.csv',
        # Séquences
        'data/ir_sequence_data.xml',
        # Catalogue des gammes : les vues et l'import le référencent.
        'data/jaltest_interest_data.xml',
        # Catalogue produit. noupdate="1" dans le fichier : les corrections
        # faites à l'écran ne doivent pas être écrasées au prochain -u.
        'data/jaltest_product_data.xml',
        'data/ir_cron_data.xml',
        # L'assistant d'import est chargé avant la liste des prospects : le
        # bouton d'en-tête de celle-ci résout %(action_commercial_prospect_import)d
        # au chargement, l'action doit donc déjà exister.
        'wizard/prospect_import_views.xml',
        # Vues
        'views/jaltest_product_views.xml',
        'views/jaltest_equipment_views.xml',
        # Avant commercial_deal_views.xml : le bouton « Rechercher un
        # équipement » y résout %(action_jaltest_equipment_lookup)d au
        # chargement, l'action doit donc déjà exister.
        'views/jaltest_equipment_lookup_views.xml',
        'views/res_partner_views.xml',
        'views/commercial_demo_views.xml',
        'views/commercial_quotation_views.xml',
        'views/commercial_deal_views.xml',
        'views/commercial_support_case_views.xml',
        'views/commercial_dashboard_views.xml',
        # Rapports
        'report/commercial_quotation_report.xml',
        # menus.xml en dernier : il référence les actions définies ci-dessus.
        'views/menus.xml',
    ],
    'demo': [
        'data/demo_data.xml',
    ],
    # Le fichier ci-dessous existe bien sur le disque : il a été créé AVANT
    # d'être déclaré ici, et sa présence vérifiée. Ne jamais inverser cet ordre.
    # Un chemin sans joker qui ne correspond à aucun fichier ne lève aucune
    # erreur : ir_asset._get_paths le prend pour une URL de pièce jointe
    # (ir_asset.py:366-367) et l'ajoute au bundle avec full_path=None, ce qui
    # casse la compilation SCSS sans le moindre traceback — client web blanc
    # en HTTP 200.
    'assets': {
        'web.assets_backend': [
            'commercial_jaltest/static/src/scss/jaltest_form_layout.scss',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}

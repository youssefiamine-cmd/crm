# Part of the Commercial Jaltest project.
{
    'name': "Commercial Jaltest Theme",
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': "Habillage de l'application Commercial Jaltest",
    'description': """
Commercial Jaltest Theme
========================

Ce module habille l'application « Commercial Jaltest » : liste, recherche,
pastilles de statut, barre superieure et barre laterale verticale. Il n'ajoute
aucun modele, aucune vue et aucune donnee.

Il est SEPARE de commercial_jaltest volontairement : l'habillage peut etre
desinstalle sans toucher au metier, et le module fonctionnel reste lisible.

CE N'EST PLUS UN MODULE DE FEUILLES DE STYLE UNIQUEMENT
-------------------------------------------------------

Il embarque depuis la barre laterale UN fichier JavaScript,
static/src/js/navbar_patch.js, qui surcharge UNE methode du client web :
NavBar.adapt().

Ce que fait ce correctif : sur grand ecran, il empeche adapt() de s'executer.
Rien d'autre. Aucun autre point du NavBar n'est touche, le DOM n'est pas
modifie, et sous 768 px la methode d'origine est appelee normalement.

Pourquoi il est necessaire : adapt() mesure la largeur de .o_menu_sections et
deplace dans un menu « + » ce qu'il juge en debordement. La feuille de style
fait de cette liste une colonne verticale de 230 px ; la mesure conclut alors
que TOUTES les entrees debordent et les masque. Sans ce correctif, la barre
laterale s'affiche vide, avec un unique bouton « + » a l'interieur. Aucune
regle CSS ne permet d'y echapper — le detail du raisonnement est en tete du
fichier.

CE QU'UNE MISE A JOUR D'ODOO PEUT CASSER : adapt() est une methode interne,
sans contrat de stabilite. Si une version future la renomme, la decoupe ou
change sa facon de mesurer, le patch cessera de mordre et le symptome sera une
barre laterale vide ou un menu « + » inattendu. Ce sera un probleme de
JavaScript, pas de CSS : relire navbar_patch.js et navbar.js avant de chercher
dans les .scss.
    """,
    'author': "Commercial Jaltest",
    'website': "https://www.jaltest.com",
    'license': 'LGPL-3',
    'depends': [
        'web',
        'commercial_jaltest',
    ],
    'data': [],
    # Les trois fichiers ci-dessous existent sur le disque : ils ont ete crees
    # AVANT d'etre declares ici, et leur presence verifiee. Ne jamais inverser
    # cet ordre. Un chemin sans joker qui ne correspond a aucun fichier ne leve
    # aucune erreur : ir_asset._get_paths le prend pour une URL de piece jointe
    # et l'ajoute au bundle avec full_path=None, ce qui casse la compilation
    # SCSS sans le moindre traceback — client web blanc en HTTP 200.
    #
    # variables.scss EN PREMIER, et ce n'est pas cosmetique : Odoo compile le
    # bundle d'un seul tenant, donc les $variables ne sont visibles que dans
    # les fichiers declares APRES celui qui les definit.
    'assets': {
        'web.assets_backend': [
            'commercial_jaltest_theme/static/src/scss/variables.scss',
            'commercial_jaltest_theme/static/src/scss/list.scss',
            'commercial_jaltest_theme/static/src/scss/layout.scss',
            # Le JS n'entre pas dans la regle d'ordre ci-dessus : il est
            # compile dans un flux separe du SCSS et ne lit aucune $variable.
            # La regle « le fichier existe sur le disque AVANT d'etre declare
            # ici », elle, vaut pour lui aussi — un chemin sans joker qui ne
            # correspond a rien empoisonne le bundle en silence.
            'commercial_jaltest_theme/static/src/js/navbar_patch.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}

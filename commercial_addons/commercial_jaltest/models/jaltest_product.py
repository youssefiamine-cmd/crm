# Part of the Commercial Jaltest project.

from odoo import fields, models


class JaltestProduct(models.Model):
    """Catalogue produit Jaltest : licences, câbles, interfaces, formations.

    Modèle propre au module, et non `product.template`. Le lien vers le
    catalogue des ventes aurait exigé `product` dans `depends`, ce que ce
    module s'interdit — la même décision avait déjà été prise pour
    `product_ref` sur l'équipement. Il aurait aussi partagé les
    enregistrements avec l'app Ventes : renommer un article là-bas renommait
    l'entrée du catalogue ici, et supprimer un article obligeait à choisir
    entre refuser la suppression depuis une app tierce, détacher les lignes
    d'équipement en silence, ou les supprimer avec.

    Pas de prix, et ce n'est pas un oubli : ce module ne produit ni devis ni
    facture, les PDF viennent d'ailleurs. Un champ qu'on doit penser à cacher
    dans chaque vue finit par apparaître dans celle qu'on a oubliée.

    Même motif que `jaltest.interest`, éprouvé : un catalogue en données, une
    clé stable, et `active` pour retirer sans détruire.
    """
    _name = 'jaltest.product'
    _description = "Produit Jaltest"
    _order = 'sequence, default_code, name'
    _rec_name = 'name'

    name = fields.Char(string="Nom produit", required=True)
    # La référence est la clé lisible du catalogue : c'est elle que l'onchange
    # de l'équipement recopie, et elle qui figure sur les cartes.
    default_code = fields.Char(string="Référence", required=True, index=True)
    description = fields.Text(string="Description")
    sequence = fields.Integer(string="Séquence", default=10)
    # Archiver plutôt que supprimer : un unlink retirerait le produit des
    # lignes d'équipement qui le référencent. Un produit qui cesse d'être
    # vendu doit rester lisible sur le matériel déjà posé chez les clients.
    active = fields.Boolean(string="Actif", default=True)

    # Nouveaux champs pour la gestion des devis
    list_price = fields.Float(string="Prix de vente (HT)", default=0.0)
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string="Devise",
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    # Dans Odoo standard, les taxes sont Many2many sur account.tax. 
    # Pour rester indépendant sans installer account, on va utiliser un champ Float 
    # ou un Many2many si on veut créer un modèle commercial.tax. 
    # Mais le module dépend de contacts. Si on doit stocker les taxes, un modèle commercial.tax est requis.
    # Wait, the user didn't mention adding 'account', but said "with the necessary currency and tax information". 
    # Since we shouldn't build fiscal accounting, we can just add a tax percentage field.
    tax_percent = fields.Float(string="Taxe (%)", default=20.0)

    requires_kb_setup = fields.Boolean(
        string="Nécessite la configuration KB Diagnostics",
        default=False,
        help="Si coché, l'acceptation d'un devis contenant ce produit créera automatiquement un ticket SAV pour la configuration KB."
    )

    # Odoo 19 : _sql_constraints n'est plus supporté — model_classes.py:162-163
    # se contente d'un warning et la contrainte n'existe jamais.
    _default_code_uniq = models.Constraint(
        'UNIQUE(default_code)',
        "Deux produits Jaltest ne peuvent pas partager la même référence.",
    )

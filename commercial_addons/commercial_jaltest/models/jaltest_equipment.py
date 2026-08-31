# Part of the Commercial Jaltest project.

from odoo import _, api, fields, models
from odoo.exceptions import UserError

class JaltestEquipment(models.Model):
    """Un matériel Jaltest détenu par un client.

    Porté par le partenaire et non par le dossier : une date d'expiration
    décrit la licence d'un client, pas une ligne d'un devis. Sur le dossier,
    l'équipement serait dupliqué entre les affaires du même client, et un
    renouvellement — qui crée un nouveau dossier — le détacherait de l'ancien.

    Depuis 19.0.10.0.0 la ligne pointe vers jaltest.product, catalogue propre
    au module — jamais vers product.template, qui aurait demandé product dans
    depends et partagé ses enregistrements avec l'app Ventes.

    La référence, elle, reste du texte libre : une référence accompagnée d'un
    numéro de série décrit l'exemplaire posé chez le client, pas une catégorie.
    Le produit la propose, le commercial la corrige.
    """
    _name = 'jaltest.equipment'
    _description = "Équipement Jaltest"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    # Le plus proche de l'expiration en premier. Postgres range les NULL en
    # dernier sur un tri ASC : un matériel sans date arrive donc après ceux
    # qui en ont une.
    _order = 'expiry_date, id'
    _rec_name = 'product_ref'

    _sql_constraints = [
        ('serial_number_uniq', 'unique(serial_number)', "Le numéro de série doit être unique !"),
    ]

    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client",
        required=True,
        ondelete='cascade',
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name='jaltest.product',
        string="Produit",
        # set null et non restrict : archiver est la voie prévue pour retirer
        # un produit, mais si l'un est tout de même supprimé, la ligne doit
        # survivre avec sa référence saisie plutôt que bloquer la suppression.
        ondelete='set null',
        index=True,
    )
    # Reste un Char saisissable, et c'est le cœur du montage. Une licence ou un
    # câble portent la référence du catalogue, mais l'interface Jaltest a une
    # référence propre à chaque exemplaire, que le commercial tape à la main.
    #
    # Surtout PAS related=, même stocké avec readonly=False : un related est un
    # champ calculé (orm/fields.py:632, `self.compute = self._compute_related`)
    # dont la dépendance est le chemin lui-même (:579, `return [self.related]`).
    # Stocké, l'ORM le recalcule donc à chaque changement de product_id et
    # écrase en silence ce qui a été tapé. L'onchange ci-dessous propose, il
    # n'impose pas.
    product_ref = fields.Char(string="Référence produit", required=True)
    product_name = fields.Char(string="Nom produit", tracking=True)
    expiry_date = fields.Date(string="Date d'expiration", tracking=True)
    serial_number = fields.Char(string="Numéro de série", tracking=True, index=True)
    
    hardware_kit = fields.Char(string="Matériel / Kit", tracking=True)
    purchase_date = fields.Date(string="Date d'achat / livraison", tracking=True)
    
    status = fields.Selection(
        selection=[
            ('active', "Actif"),
            ('inactive', "Inactif"),
            ('transferred', "Transféré"),
            ('under_repair', "En réparation"),
            ('archived', "Archivé"),
        ],
        string="Statut",
        default='active',
        tracking=True,
    )
    
    notes = fields.Text(string="Notes")
    
    licence_ids = fields.One2many(
        comodel_name='jaltest.equipment.licence',
        inverse_name='equipment_id',
        string="Licences installées",
    )
    
    support_case_ids = fields.One2many(
        comodel_name='commercial.support.case',
        inverse_name='equipment_id',
        string="Historique des interventions",
    )

    @api.constrains('serial_number')
    def _check_serial_number_unique(self):
        for equipment in self:
            if equipment.serial_number:
                domain = [('serial_number', '=', equipment.serial_number), ('id', '!=', equipment.id)]
                if self.search_count(domain) > 0:
                    raise UserError(_("Le numéro de série '%s' existe déjà dans le système. Chaque équipement doit avoir un numéro de série unique.") % equipment.serial_number)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Propose la référence et le nom du catalogue, sans jamais écraser.

        Le test `if not ...` est tout l'intérêt : sur l'interface Jaltest, la
        référence est propre à l'exemplaire et saisie à la main. Sans ce garde,
        toucher un autre champ de la ligne — donc rejouer l'onchange — effacerait
        la saisie.

        La date d'expiration et le numéro de série ne sont volontairement pas
        touchés : ils décrivent l'exemplaire posé chez le client, jamais le
        produit, et deux lignes du même produit doivent garder les leurs.
        """
        for equipment in self:
            if not equipment.product_id:
                continue
            if not equipment.product_ref:
                equipment.product_ref = equipment.product_id.default_code
            if not equipment.product_name:
                equipment.product_name = equipment.product_id.name

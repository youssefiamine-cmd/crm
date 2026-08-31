# Part of the Commercial Jaltest project.

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# Ordre du pipeline. 'cancel' est hors séquence : il est traité à part.
DEAL_STATES = ['prospect', 'contact', 'demo', 'quotation', 'signed', 'invoiced', 'done']
DEAL_STATE_INDEX = {state: index for index, state in enumerate(DEAL_STATES)}

# États qui ferment un dossier. Un dossier clos n'empêche plus rien : un client
# qui renouvelle sa licence l'année suivante est une nouvelle vente.
# Constante partagée avec res_partner.action_convert_to_contact, pour que la
# règle d'unicité et le contrôle fait par la conversion ne puissent pas diverger.
CLOSED_STATES = ('done', 'cancel')

# Colonnes toujours affichées au kanban Pipeline, dans cet ordre, même vides.
#
# 'prospect' et 'cancel' en sont volontairement absents : ils n'ont pas de
# colonne vide, mais en gagnent une dès qu'un dossier s'y trouve. Ce n'est pas
# une supposition, c'est l'union faite par le cœur — voir _read_group_states.
KANBAN_STAGE_COLUMNS = ('contact', 'demo', 'quotation', 'signed', 'invoiced', 'done')


class CommercialDeal(models.Model):
    _name = 'commercial.deal'
    _description = "Dossier commercial Jaltest"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(
        string="Référence",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: _("Nouveau"),
        index='trigram',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client / Prospect",
        required=True,
        ondelete='cascade',
        tracking=True,
        index=True,
    )
    contact_id = fields.Many2one(
        comodel_name='res.partner',
        string="Contact principal",
        ondelete='set null',
        domain="['|', ('parent_id', '=', partner_id), ('id', '=', partner_id)]",
    )
    # « Nom complet » du prospect, recopié à la création du dossier.
    #
    # Ni related ni onchange, et les deux écarts sont volontaires :
    #  - related refléterait toujours la fiche et écrirait en retour dessus,
    #    donc aucune correction propre au dossier ne tiendrait ;
    #  - un onchange ne se déclencherait que dans un formulaire ouvert, alors
    #    que les dossiers naissent de la conversion en un clic, sans passer
    #    par un formulaire — tous seraient vides.
    # compute + store + readonly=False remplit à la création (precompute) puis
    # laisse la valeur tranquille : une correction saisie ici survit. Elle
    # n'est réécrite que si l'on change de partenaire, ce qui est le seul cas
    # où l'écraser est juste.
    contact_full_name = fields.Char(
        string="Nom complet",
        compute='_compute_contact_full_name',
        store=True,
        readonly=False,
        precompute=True,
    )
    # Le contact secondaire décrit le client, pas le dossier : les quatre
    # champs sont donc des reflets de la fiche partenaire, modifiables ici.
    # Une copie propre au dossier ferait diverger les deux écrans.
    secondary_contact_id = fields.Many2one(
        related='partner_id.secondary_contact_id',
        string="Contact secondaire", readonly=False)
    secondary_contact_function = fields.Char(
        related='partner_id.secondary_contact_function',
        string="Fonction", readonly=False)
    secondary_contact_phone = fields.Char(
        related='partner_id.secondary_contact_phone',
        string="Téléphone", readonly=False)
    secondary_contact_email = fields.Char(
        related='partner_id.secondary_contact_email',
        string="E-mail", readonly=False)
    user_id = fields.Many2one(
        comodel_name='res.users',
        string="Commercial",
        default=lambda self: self.env.user,
        ondelete='set null',
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string="Société",
        required=True,
        ondelete='cascade',
        default=lambda self: self.env.company,
        index=True,
    )

    demo_ids = fields.One2many(
        comodel_name='commercial.demo',
        inverse_name='deal_id',
        string="Démonstrations",
    )
    demo_count = fields.Integer(string="Nombre de démonstrations", compute='_compute_demo_count')

    # ------------------------------------------------------------------
    # La démonstration en cours, éditée directement depuis le dossier
    # ------------------------------------------------------------------
    # « En cours » = ni annulée ni réalisée : la prochaine à venir, sinon la
    # dernière passée. Une démonstration annulée ou réalisée appartient à
    # l'historique et ne revient jamais dans le formulaire en ligne.
    current_demo_id = fields.Many2one(
        comodel_name='commercial.demo',
        string="Démonstration en cours",
        compute='_compute_current_demo_id',
    )

    # Les cinq champs saisissables. Ni related ni stockés, et les deux écarts
    # sont volontaires :
    #  - related exigerait une démonstration existante pour être écrit ; or
    #    l'écran doit proposer des valeurs AVANT qu'aucune n'existe, et ne
    #    rien enregistrer tant que l'utilisateur n'a pas enregistré ;
    #  - stockés, ils dupliqueraient la démonstration dans le dossier, avec
    #    deux sources de vérité à tenir en phase.
    # Calculés + readonly=False + un inverse PARTAGÉ : Odoo n'appelle alors
    # l'inverse qu'une fois par enregistrement, avec les cinq valeurs déjà en
    # cache, au lieu de cinq écritures successives sur la même démonstration.
    demo_date_start = fields.Datetime(
        string="Date et heure de début",
        compute='_compute_demo_fields', inverse='_inverse_demo_fields',
        readonly=False)
    demo_duration = fields.Float(
        string="Durée (heures)",
        compute='_compute_demo_fields', inverse='_inverse_demo_fields',
        readonly=False)
    demo_location = fields.Char(
        string="Lieu",
        compute='_compute_demo_fields', inverse='_inverse_demo_fields',
        readonly=False)
    demo_contact_id = fields.Many2one(
        comodel_name='res.partner',
        string="Personne rencontrée",
        domain="['|', ('parent_id', '=', partner_id), ('id', '=', partner_id)]",
        compute='_compute_demo_fields', inverse='_inverse_demo_fields',
        readonly=False)
    # Html comme sur la démonstration : un Text tronquerait le formatage à
    # chaque aller-retour.
    demo_notes = fields.Html(
        string="Compte rendu",
        compute='_compute_demo_fields', inverse='_inverse_demo_fields',
        readonly=False)

    previous_demo_ids = fields.One2many(
        comodel_name='commercial.demo',
        string="Démonstrations précédentes",
        compute='_compute_previous_demos',
    )
    previous_demo_count = fields.Integer(
        string="Nombre de démonstrations précédentes",
        compute='_compute_previous_demos',
    )

    state = fields.Selection(
        selection=[
            ('prospect', "Prospect"),
            ('contact', "Contact"),
            ('demo', "Démonstration"),
            ('quotation', "Devis"),
            ('signed', "Bon de commande"),
            ('invoiced', "Facturé"),
            ('done', "Clôturé"),
            ('cancel', "Annulé"),
        ],
        string="État",
        default='prospect',
        required=True,
        tracking=True,
        copy=False,
        index=True,
        group_expand='_read_group_states',
    )
    # Date d'entrée dans l'étape courante. write_date ne répond pas à la
    # question : il bouge au moindre write, y compris sur un champ sans rapport.
    #
    # Pas de default=, et c'est volontaire : _init_column
    # (orm/models.py:3142-3160, relu sur 20260702) applique le défaut d'un
    # nouveau champ à toutes les lignes existantes pendant la mise à jour du
    # registre. Un default aurait donc daté du jour de la migration les
    # dossiers déjà en base, et le script 19.0.5.0.0 — qui ne remplit que les
    # valeurs nulles — n'aurait plus rien trouvé à reprendre, sans une ligne de
    # journal pour le signaler. Le tampon est posé dans create() à la place.
    state_since = fields.Datetime(
        string="Dans cette étape depuis",
        readonly=True,
        copy=False,
    )
    # Jamais stocké : la valeur dépend du jour où on la lit, donc une version
    # stockée serait juste le jour de son écriture et fausse le lendemain, en
    # silence — même raisonnement que le « expiré » refusé sur l'équipement.
    # Les filtres « sans mouvement » n'en ont pas besoin : ils comparent
    # state_since à une date relative, directement dans le domaine.
    days_in_state = fields.Integer(
        string="Jours dans l'étape",
        compute='_compute_days_in_state',
    )

    # ------------------------------------------------------------------
    # Document : demande de création de compte client
    # ------------------------------------------------------------------
    # attachment=True comme les trois PDF du workflow : le fichier part dans
    # ir.attachment et la table ne porte pas les octets.
    account_request_file = fields.Binary(
        string="Demande de création de compte", attachment=True)
    account_request_filename = fields.Char(string="Nom du fichier")
    
    is_new_client = fields.Boolean(
        string="Nouveau client",
        compute='_compute_is_new_client',
        store=True
    )
    has_third_party_equipment = fields.Boolean(
        string="Matériel d'un autre distributeur",
        default=False
    )
    distributor_change_file = fields.Binary(
        string="Demande de changement de distributeur",
        attachment=True
    )
    distributor_change_filename = fields.Char(string="Nom du fichier changement dist.")

    @api.depends('partner_id.commercial_stage')
    def _compute_is_new_client(self):
        for deal in self:
            deal.is_new_client = (deal.partner_id.commercial_stage != 'client')

    # ------------------------------------------------------------------
    # Devis (Quotations) - Nouveau modèle
    # ------------------------------------------------------------------
    quotation_ids = fields.One2many(
        comodel_name='commercial.quotation',
        inverse_name='deal_id',
        string="Devis"
    )
    quotation_count = fields.Integer(
        string="Nombre de devis",
        compute='_compute_quotation_count'
    )

    @api.depends('quotation_ids')
    def _compute_quotation_count(self):
        for deal in self:
            deal.quotation_count = len(deal.quotation_ids)

    # ------------------------------------------------------------------
    # Documents : devis signé
    # ------------------------------------------------------------------
    signed_quotation_pdf = fields.Binary(string="Devis signé", attachment=True, copy=False)
    signed_quotation_pdf_name = fields.Char(string="Nom du fichier devis signé", copy=False)
    signature_date = fields.Date(string="Date de signature", copy=False, tracking=True)
    signed_by = fields.Char(string="Signé par (client)", copy=False, tracking=True)

    # ------------------------------------------------------------------
    # Documents : facture
    # ------------------------------------------------------------------
    invoice_pdf = fields.Binary(string="Facture (PDF)", attachment=True, copy=False)
    invoice_pdf_name = fields.Char(string="Nom du fichier facture", copy=False)
    invoice_date = fields.Date(string="Date de facture", copy=False, tracking=True)
    invoice_number = fields.Char(string="Numéro de facture", copy=False, tracking=True)
    invoice_amount = fields.Monetary(string="Montant facturé", copy=False, tracking=True, currency_field='company_currency_id')
    company_currency_id = fields.Many2one(related='company_id.currency_id')

    # ------------------------------------------------------------------
    # Clôture
    # ------------------------------------------------------------------
    closing_note = fields.Text(string="Note de clôture")
    closing_date = fields.Date(string="Date de clôture", copy=False, tracking=True)

    # ------------------------------------------------------------------
    # Reflets de la fiche partenaire, modifiables depuis le dossier
    # ------------------------------------------------------------------
    jaltest_needs = fields.Text(
        related='partner_id.jaltest_needs', string="Besoins Jaltest",
        readonly=False)
    jaltest_interest_ids = fields.Many2many(
        related='partner_id.jaltest_interest_ids', string="Intérêts",
        readonly=False)

    # Demande de démonstration, propre au DOSSIER depuis 19.0.8.0.0.
    #
    # Ce n'était qu'un reflet de la fiche client, si bien que deux dossiers du
    # même partenaire partageaient la même réponse et que l'écrire ici écrivait
    # là-bas. Le dossier porte maintenant son propre interrupteur : la fiche
    # client garde le sien, intact, et les deux ne se parlent plus.
    demo_requested = fields.Boolean(
        string="Démonstration demandée", default=False)
    # Affichage seul : aucun widget booléen ne rend du texte (le registre en
    # compte quatre — case, interrupteur, étoile, icône). Un Char calculé sans
    # inverse est aussi ce qui rend la colonne définitivement non modifiable :
    # la case, elle, redeviendrait cliquable le jour où cette liste passerait
    # en editable="bottom", et cocher crée une démonstration dans l'agenda.
    demo_requested_label = fields.Char(
        string="Démonstration (Oui/Non)",
        compute='_compute_demo_requested_label',
        # Implicite pour un champ calculé sans inverse ; écrit explicitement
        # parce que c'est ici la propriété recherchée, pas un effet de bord.
        readonly=True)
    equipment_ids = fields.One2many(
        related='partner_id.equipment_ids', string="Équipement",
        readonly=False)
    equipment_count = fields.Integer(
        related='partner_id.equipment_count', string="Nombre d'équipements")
    # Coordonnées du client, pour la liste. related et non recopiées : elles
    # n'ont pas de version « propre au dossier », contrairement au nom complet
    # qui, lui, se corrige ici.
    partner_email = fields.Char(
        related='partner_id.email', string="Email du client", readonly=False)
    partner_phone = fields.Char(
        related='partner_id.phone', string="Téléphone du client", readonly=False)

    # ------------------------------------------------------------------
    # Calculs
    # ------------------------------------------------------------------
    @api.model
    def _read_group_states(self, values, domain):
        """Colonnes fixes du kanban, même sans dossier dedans.

        **Signature relue sur ce build, pas reprise de mémoire.** Trois
        paramètres après self, et non les quatre `(values, domain, order)` des
        versions plus anciennes. Les deux chemins d'appel concordent :

        - `orm/models.py:2347` (chemin ORM) : `group_expand(self, values, domain)` ;
        - `web/models/models.py:942` (chemin client web) :
          `field.determine_group_expand(self, values, domain)`, qui relaie vers
          `orm/fields.py:1930-1932`.

        `values` porte les états réellement peuplés. **Il ne faut pas les
        réinjecter** : le cœur fait l'union tout seul, et c'est ce qui laisse
        'prospect' et 'cancel' apparaître quand ils portent des dossiers, sans
        colonne vide le reste du temps —
        `orm/models.py:2374-2376` réinjecte les groupes réels omis, et
        `web/models/models.py:948-952` fait `dict.fromkeys(expand_values)` puis
        `update()` avec les groupes réels, ce qui ajoute les clés absentes.

        À savoir : côté client web l'expansion n'a lieu que si le contexte porte
        `read_group_expand` (`web/models/models.py:908-918`). C'est le client qui
        le pose (`relational_model.js:860`) ; un `web_read_group` appelé sans lui
        ne développe rien.
        """
        return list(KANBAN_STAGE_COLUMNS)

    @api.depends('demo_ids')
    def _compute_demo_count(self):
        data = dict(self.env['commercial.demo']._read_group(
            [('deal_id', 'in', self.ids)], ['deal_id'], ['__count'],
        ))
        for deal in self:
            deal.demo_count = data.get(deal, 0)

    @api.depends('demo_ids.date_start', 'demo_ids.state')
    def _compute_current_demo_id(self):
        now = fields.Datetime.now()
        for deal in self:
            # cancel et done ne sont JAMAIS en cours : une démonstration
            # annulée ou réalisée est de l'historique, et la remettre dans le
            # formulaire en ligne la rendrait modifiable après coup.
            open_demos = deal.demo_ids.filtered(
                lambda d: d.state in ('draft', 'confirmed') and d.date_start)
            upcoming = open_demos.filtered(lambda d: d.date_start >= now)
            if upcoming:
                deal.current_demo_id = min(upcoming, key=lambda d: d.date_start)
            elif open_demos:
                deal.current_demo_id = max(open_demos, key=lambda d: d.date_start)
            else:
                deal.current_demo_id = False

    # Les dépendances passent par demo_ids et NON par current_demo_id.date_start :
    # pour savoir quels dossiers recalculer quand une démonstration change, Odoo
    # doit remonter la relation en SQL, ce qu'un Many2one calculé non stocké ne
    # permet pas — « Cannot convert commercial.deal.current_demo_id to SQL
    # because it is not stored ». demo_ids est un vrai One2many, donc traversable.
    @api.depends('current_demo_id',
                 'demo_ids.date_start', 'demo_ids.duration', 'demo_ids.location',
                 'demo_ids.contact_id', 'demo_ids.notes', 'demo_ids.state',
                 'partner_id', 'contact_id')
    def _compute_demo_fields(self):
        """Reflète la démonstration en cours, ou propose des valeurs.

        Sans démonstration, l'écran ne reste pas vide : il propose le prochain
        jour ouvré à 10 h, l'adresse du client et le contact du dossier. Rien
        n'est écrit pour autant — la création à l'enregistrement est l'affaire
        de l'étape suivante.
        """
        for deal in self:
            demo = deal.current_demo_id
            if demo:
                deal.demo_date_start = demo.date_start
                deal.demo_duration = demo.duration
                deal.demo_location = demo.location
                deal.demo_contact_id = demo.contact_id
                deal.demo_notes = demo.notes
            else:
                deal.demo_date_start = deal._proposed_demo_start()
                deal.demo_duration = deal._proposed_demo_duration()
                deal.demo_location = (
                    deal.partner_id._one_line_address() if deal.partner_id else False)
                deal.demo_contact_id = deal.contact_id
                deal.demo_notes = False

    def _inverse_demo_fields(self):
        """Reporte les cinq champs sur la démonstration en cours.

        Tant qu'aucune démonstration n'existe il n'y a rien à écrire : les
        valeurs restent dans le formulaire, et la création à l'enregistrement
        viendra les reprendre. Seules les valeurs réellement changées sont
        écrites — un write inutile réveillerait la synchronisation agenda
        (commercial_demo.write, synced_fields).
        """
        for deal in self:
            demo = deal.current_demo_id
            if not demo:
                continue
            vals = {}
            if demo.date_start != deal.demo_date_start:
                vals['date_start'] = deal.demo_date_start
            if demo.duration != deal.demo_duration:
                vals['duration'] = deal.demo_duration
            if (demo.location or False) != (deal.demo_location or False):
                vals['location'] = deal.demo_location or False
            if demo.contact_id != deal.demo_contact_id:
                vals['contact_id'] = deal.demo_contact_id.id or False
            if (demo.notes or False) != (deal.demo_notes or False):
                vals['notes'] = deal.demo_notes or False
            if vals:
                demo.write(vals)

    @api.depends('demo_ids', 'current_demo_id')
    def _compute_previous_demos(self):
        for deal in self:
            previous = deal.demo_ids - deal.current_demo_id
            deal.previous_demo_ids = previous
            deal.previous_demo_count = len(previous)

    def _proposed_demo_start(self):
        """Prochain jour ouvré à 10 h — le même calcul que la fiche client.

        La méthode ne lit que self.env, elle s'appelle donc sur un recordset
        vide sans dépendre d'un partenaire.
        """
        return self.env['res.partner']._next_working_day_start()

    def _proposed_demo_duration(self):
        # Import local et non en tête de fichier : res_partner importe déjà
        # CLOSED_STATES d'ici, l'import dans les deux sens serait circulaire.
        from .res_partner import DEMO_DEFAULT_DURATION
        return DEMO_DEFAULT_DURATION

    @api.depends('demo_requested')
    def _compute_demo_requested_label(self):
        for deal in self:
            deal.demo_requested_label = _("Oui") if deal.demo_requested else _("Non")

    @api.depends('state_since')
    def _compute_days_in_state(self):
        now = fields.Datetime.now()
        for deal in self:
            # Un dossier sans tampon se lit « 0 jour » plutôt qu'une ancienneté
            # infinie : la couleur de la carte doit signaler ce qui traîne, pas
            # une donnée manquante.
            deal.days_in_state = (now - deal.state_since).days if deal.state_since else 0

    @api.depends('partner_id')
    def _compute_contact_full_name(self):
        """Recopie le « Nom complet » du prospect, sans écraser une saisie.

        Le test `if not deal.contact_full_name` est ce qui rend le champ
        modifiable : sans lui, chaque recalcul reviendrait sur la correction
        du commercial. Changer de partenaire vide d'abord le champ (ci-dessous)
        pour que la nouvelle valeur puisse s'installer.
        """
        for deal in self:
            if not deal.contact_full_name:
                deal.contact_full_name = deal.partner_id.contact_full_name or False

    # ------------------------------------------------------------------
    # Règles dures sur les documents
    # ------------------------------------------------------------------
    @api.constrains('partner_id', 'state')
    def _check_single_open_deal(self):
        """Un partenaire ne porte qu'un seul dossier ouvert à la fois.

        Doublure du contrôle fait par la conversion, pour la même raison que
        _check_required_documents : un write() par RPC, un import ou une action
        serveur ne doivent pas pouvoir contourner la règle. La conversion reste
        le mécanisme principal — elle ignore et compte proprement ; cette
        contrainte n'est que le plancher.

        Le comptage se fait en sudo, et c'est tout l'objet du correctif :
        commercial_deal_rule_personal ne montre à un commercial que ses propres
        dossiers, si bien que sans sudo la contrainte laisserait passer
        exactement le doublon qu'elle interdit — celui ouvert sur un partenaire
        déjà travaillé par un collègue. Le sudo ne sert qu'à LIRE ; rien n'est
        écrit sous ce mode, et il ne s'étend pas au-delà de cette requête.
        """
        open_deals = self.filtered(lambda deal: deal.state not in CLOSED_STATES)
        if not open_deals:
            return

        rows = self.env['commercial.deal'].sudo()._read_group(
            [('partner_id', 'in', open_deals.partner_id.ids),
             ('state', 'not in', CLOSED_STATES)],
            ['partner_id'], ['__count'],
        )
        # _read_group renvoie des tuples, et la clé many2one est un recordset.
        for partner, count in rows:
            if count > 1:
                raise ValidationError(_(
                    "Le partenaire « %s » a déjà un dossier commercial ouvert.\n"
                    "Un seul dossier peut être en cours à la fois : clôturez ou "
                    "annulez le précédent avant d'en ouvrir un autre.",
                    partner.display_name,
                ))

    # _check_required_documents a été RETIRÉ en 19.0.12.0.0.
    #
    # Il refusait l'état « Bon de commande » sans le PDF du devis signé, et
    # « Clôturé » sans celui de la facture. C'était la doublure des boutons :
    # un write() par RPC, import ou action serveur ne pouvait pas sauter une
    # étape documentaire.
    #
    # La règle est levée volontairement : l'étape avance désormais toute seule
    # à chaque enregistrement, et rien ne doit plus arrêter l'utilisateur. Un
    # dossier peut donc atteindre « Clôturé » sans aucun PDF — c'est le
    # comportement demandé, pas un oubli. Le contrôle d'unicité
    # (_check_single_open_deal) reste en place : il interdit un second dossier
    # ouvert, pas un changement d'étape.

    # ------------------------------------------------------------------
    # Surcharges ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _("Nouveau"):
                vals['name'] = self.env['ir.sequence'].with_company(
                    vals.get('company_id') or self.env.company.id
                ).next_by_code('commercial_jaltest.deal') or _("Nouveau")
            # setdefault, pas d'affectation : une valeur explicite — reprise de
            # données, test — doit survivre.
            vals.setdefault('state_since', now)

        model = self
        if any(vals.get('demo_requested') for vals in vals_list):
            model = self.with_context(jaltest_deal_demo_flow=True)
        deals = super(CommercialDeal, model).create(vals_list)

        for deal, vals in zip(deals, vals_list):
            if vals.get('demo_requested'):
                deal._create_demo_from_form(vals)
        return deals

    def write(self, vals):
        """Horodate l'entrée dans l'étape, et seulement quand elle change.

        Le tri n'est pas une optimisation : vals est commun à tout le
        recordset, donc tamponner sans trier remettrait le compteur à zéro sur
        les dossiers déjà dans l'état écrit. Une écriture en masse, ou un
        glisser-déposer relâché dans sa propre colonne, effacerait alors
        l'ancienneté au lieu de la conserver — exactement ce que la carte doit
        montrer.

        Une valeur explicite de state_since passe intacte, pour la même raison
        que le setdefault de create().

        Le second rôle de cette surcharge est la démonstration en ligne. Cocher
        « Démonstration demandée » écrit sur le partenaire, qui planifierait
        aussitôt ; le drapeau de contexte fait taire ce chemin pour que rien ne
        soit créé avant l'enregistrement, avec les valeurs réellement saisies.
        Le refus de suppression est vérifié AVANT super() : rien ne doit être
        écrit si l'on va refuser.

        Le troisième rôle, depuis 19.0.12.0.0, est l'avancement automatique :
        enregistrer fait passer le dossier à l'étape suivante. Il est posé ICI
        et non dans une seconde surcharge, pour que l'horodatage de state_since
        et le flux de la démonstration restent dans le même chemin — deux
        write() empilés se marcheraient dessus.
        """
        demo_flow = 'demo_requested' in vals
        records = self
        if demo_flow:
            if not vals['demo_requested']:
                self._check_demo_deletion_allowed()
            records = self.with_context(jaltest_deal_demo_flow=True)

        # Relevé AVANT super() : c'est lui qui dira, à la fin, quels dossiers
        # ont déjà changé d'étape pendant CETTE écriture — le flux de la
        # démonstration déplace contact -> demo tout seul, et l'avancement
        # automatique ne doit pas en ajouter un second par-dessus.
        states_before = {deal.id: deal.state for deal in self}

        if 'state' in vals and 'state_since' not in vals:
            changed = records.filtered(lambda deal: deal.state != vals['state'])
            result = True
            if changed:
                result = super(CommercialDeal, changed).write(
                    dict(vals, state_since=fields.Datetime.now()))
            unchanged = records - changed
            if unchanged:
                result = super(CommercialDeal, unchanged).write(vals) and result
        else:
            result = super(CommercialDeal, records).write(vals)

        # Sync binary fields to commercial.document for history and centralization
        if vals.get('signed_quotation_pdf'):
            for deal in self:
                self.env['commercial.document'].create({
                    'name': deal.signed_quotation_pdf_name or "Devis signé",
                    'document_type': 'signed_quotation',
                    'deal_id': deal.id,
                    'partner_id': deal.partner_id.id,
                    'file_data': deal.signed_quotation_pdf,
                    'file_name': deal.signed_quotation_pdf_name or "devis_signe.pdf",
                })
        if vals.get('invoice_pdf'):
            for deal in self:
                self.env['commercial.document'].create({
                    'name': deal.invoice_pdf_name or f"Facture {deal.invoice_number or ''}",
                    'document_type': 'invoice',
                    'deal_id': deal.id,
                    'partner_id': deal.partner_id.id,
                    'file_data': deal.invoice_pdf,
                    'file_name': deal.invoice_pdf_name or "facture.pdf",
                })

        if demo_flow:
            if vals['demo_requested']:
                records._create_demo_from_form(vals)
            else:
                records._delete_current_demo()

        if 'state' in vals:
            self._check_conditional_documents(vals['state'])

        # En dernier, une fois le flux démonstration passé : il peut avoir
        # déplacé l'étape lui-même, et c'est ce qu'on veut savoir.
        self._auto_advance_on_save(vals, states_before)
        return result

    def _check_conditional_documents(self, target_state):
        """Valide la présence des documents requis en fonction du contexte."""
        # On ne bloque pas les retours en arrière ou les annulations
        position = DEAL_STATE_INDEX.get(target_state, -1)
        if position < 0:
            return

        for deal in self:
            # Pour arriver à devis ou au-delà
            if position >= DEAL_STATE_INDEX['quotation']:
                if deal.is_new_client and not deal.account_request_file:
                    raise UserError(_(
                        "Pour un nouveau client, la Demande de création de compte est obligatoire avant d'atteindre l'étape « %s » (dossier « %s »).",
                        target_state, deal.display_name,
                    ))
                if deal.has_third_party_equipment and not deal.distributor_change_file:
                    raise UserError(_(
                        "Le fichier « Changement de distributeur » est obligatoire avant d'atteindre l'étape « %s » (dossier « %s »).",
                        target_state, deal.display_name,
                    ))
            
            # Pour le Bon de commande
            # Pour le Bon de commande
            if position >= DEAL_STATE_INDEX['signed']:
                accepted_quote = deal.quotation_ids.filtered(lambda q: q.state == 'accepted')
                if not accepted_quote:
                    raise UserError(_(
                        "Un devis à l'état 'Accepté' est obligatoire avant d'atteindre l'étape « %s » (dossier « %s »).",
                        target_state, deal.display_name,
                    ))
                    
                has_order_doc = self.env['commercial.document'].search_count([
                    ('deal_id', '=', deal.id),
                    ('document_type', 'in', ['signed_quotation', 'purchase_order']),
                    ('status', '=', 'valid')
                ]) > 0
                
                if not (has_order_doc or deal.signed_quotation_pdf):
                    raise UserError(_(
                        "Un devis signé ou un bon de commande est obligatoire avant d'atteindre l'étape « %s » (dossier « %s »).",
                        target_state, deal.display_name,
                    ))
                
                # Check for KB Diagnostics form if required
                if accepted_quote:
                    if any(line.product_id.requires_kb_setup for line in accepted_quote.line_ids):
                        kb_doc = self.env['commercial.document'].search([
                            ('deal_id', '=', deal.id),
                            ('document_type', '=', 'kb_diagnostics'),
                            ('status', '=', 'valid')
                        ], limit=1)
                        if not kb_doc:
                            raise UserError(_(
                                "Le formulaire KB Diagnostics est obligatoire pour activer la commande, car le devis accepté contient des produits le nécessitant."
                            ))
            
            # Pour la Facturation ou Clôture
            if position >= DEAL_STATE_INDEX['invoiced']:
                has_invoice_doc = self.env['commercial.document'].search_count([
                    ('deal_id', '=', deal.id),
                    ('document_type', '=', 'invoice'),
                    ('status', '=', 'valid')
                ]) > 0
                
                if not (has_invoice_doc or deal.invoice_pdf):
                    raise UserError(_(
                        "La facture PDF est obligatoire avant d'atteindre l'étape « %s » (dossier « %s »).",
                        target_state, deal.display_name,
                    ))

    def _auto_advance_on_save(self, vals, states_before):
        """Avance d'une étape à l'enregistrement — d'une seule, jamais deux.

        Quatre garde-fous, dans cet ordre :

        1. **L'écriture change déjà l'étape** — on ne touche à rien. C'est ce
           qui rend la barre d'état cliquable utilisable : un clic sur
           « Facturé » y va, il ne saute pas à « Clôturé ».
        2. **Récursion** — l'avancement écrit lui-même sur state ; le drapeau de
           contexte le dit, et le garde-fou 1 suffirait déjà puisque cette
           écriture-là porte 'state'. Les deux sont là parce que le premier
           protège d'un appel imbriqué venu d'ailleurs.
        3. **Étape déjà bougée pendant cette écriture** — comparaison à
           states_before. Le flux de la démonstration fait passer
           contact -> demo ; sans ce contrôle, enregistrer avec
           « Démonstration demandée » cochée avancerait de deux crans.
        4. **Ni depuis « Annulé », ni au-delà de la dernière étape.** 'cancel'
           est hors séquence : il n'est pas dans DEAL_STATES, donc son index
           vaut -1 et il est écarté deux fois plutôt qu'une.

        Le regroupement par étape cible n'est pas une optimisation : vals est
        commun au recordset, mais l'étape suivante ne l'est pas — deux dossiers
        à des étapes différentes n'avancent pas vers la même.
        """
        if 'state' in vals:
            return
        if self.env.context.get('jaltest_auto_advance'):
            return

        last_state = DEAL_STATES[-1]
        by_target = {}
        for deal in self:
            current = deal.state
            if current != states_before.get(deal.id):
                continue
            if current == 'cancel' or current == last_state:
                continue
            position = DEAL_STATE_INDEX.get(current, -1)
            if position < 0 or position + 1 >= len(DEAL_STATES):
                continue
            by_target.setdefault(DEAL_STATES[position + 1], []).append(deal.id)

        for target, ids in by_target.items():
            # write() et non une affectation : c'est lui qui horodate
            # state_since, comme n'importe quel changement d'étape.
            self.browse(ids).with_context(jaltest_auto_advance=True).write(
                {'state': target})
        return True

    # ------------------------------------------------------------------
    # La démonstration en ligne : création et suppression à l'enregistrement
    # ------------------------------------------------------------------
    def _check_demo_deletion_allowed(self):
        """Refuse de détruire une démonstration qui porte du travail saisi.

        Odoo ne sait pas poser une question au moment de l'enregistrement : un
        write() ne renvoie pas d'action, seul un bouton le peut. Le refus tient
        donc lieu de garde-fou, et la suppression volontaire se fait depuis la
        fiche de la démonstration, au menu Agenda — ce dossier ne montre plus
        de bouton pour cela.

        Le contrôle lit demo.notes et demo.result sur la démonstration, pas les
        champs du dossier : il continue donc de fonctionner alors même que le
        compte rendu n'est plus affiché ici.
        """
        from .res_partner import EMPTY_HTML
        for deal in self:
            demo = deal.current_demo_id
            if not demo:
                continue
            has_notes = (demo.notes or '').strip() not in EMPTY_HTML
            if not demo.result and not has_notes:
                continue
            if demo.result and has_notes:
                carried = _("un résultat et un compte rendu")
            elif demo.result:
                carried = _("un résultat")
            else:
                carried = _("un compte rendu")
            raise UserError(_(
                "La démonstration « %s » porte %s.\n"
                "Décocher « Démonstration demandée » la supprimerait, avec son "
                "événement d'agenda. Ouvrez-la depuis le menu Agenda pour la "
                "supprimer ou la clôturer si c'est bien ce que vous voulez.",
                demo.display_name, carried,
            ))

    def _create_demo_from_form(self, vals=None):
        """Crée la démonstration à l'enregistrement, avec les valeurs saisies.

        Les valeurs viennent de vals quand l'utilisateur a touché les champs, et
        des propositions sinon : un formulaire enregistré sans y toucher doit
        produire la même démonstration que celle qu'il affichait.

        auto_created reste False : la fiche client ne doit pas pouvoir la
        supprimer en silence, contrairement à celles qu'elle crée elle-même.
        """
        vals = vals or {}
        Demo = self.env['commercial.demo']
        created = Demo
        advanced = self.browse()
        for deal in self:
            # Même garde-fou anti-doublon que côté partenaire.
            if deal.current_demo_id:
                continue
            advanced |= deal
            created |= Demo.create({
                'partner_id': deal.partner_id.id,
                'deal_id': deal.id,
                'user_id': (deal.user_id or self.env.user).id,
                'company_id': deal.company_id.id or self.env.company.id,
                'date_start': vals.get('demo_date_start') or deal._proposed_demo_start(),
                'duration': vals.get('demo_duration') or deal._proposed_demo_duration(),
                'location': vals.get('demo_location', deal.demo_location) or False,
                'contact_id': vals.get('demo_contact_id') or deal.contact_id.id or False,
                'notes': vals.get('demo_notes') or False,
                'state': 'draft',
            })
        if created:
            # L'agenda suit tout de suite : une démonstration enregistrée doit
            # apparaître sans attendre une confirmation.
            created._sync_calendar_event()

        # L'étape suit l'interrupteur, mais dans un seul sens et depuis un seul
        # état : Contact devient Démonstration. Un dossier déjà au devis ou plus
        # loin ne bouge pas, et rien ici ne fait jamais reculer une étape —
        # décocher, clôturer ou annuler une démonstration laissent l'étape où
        # elle est. La clé est 'demo', lue sur la Selection du champ state.
        to_move = advanced.filtered(lambda deal: deal.state == 'contact')
        if to_move:
            # write() et non une affectation : c'est lui qui horodate
            # state_since, exactement comme un changement d'étape à la main.
            to_move.write({'state': 'demo'})
        return created

    def _delete_current_demo(self):
        """Supprime la démonstration en cours, événement d'agenda compris.

        Le contrôle de ce qui serait perdu a déjà eu lieu dans
        _check_demo_deletion_allowed ; ici on supprime sans autre question.
        """
        for deal in self:
            demo = deal.current_demo_id
            if demo:
                demo.unlink()
        return True

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default=default)
        for vals in vals_list:
            vals.setdefault('name', _("Nouveau"))
        return vals_list

    # ------------------------------------------------------------------
    # Onchange
    # ------------------------------------------------------------------
    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        # Le bloc « contact secondaire » suit le partenaire tout seul : il est
        # relié, il n'y a plus rien à recopier ici.
        if self.partner_id and self.partner_id.commercial_user_id:
            self.user_id = self.partner_id.commercial_user_id
        # Changer de client remet le nom complet à celui du nouveau : on vide
        # d'abord, sans quoi le calcul conserverait la valeur de l'ancien.
        self.contact_full_name = self.partner_id.contact_full_name or False

    # ------------------------------------------------------------------
    # Helpers d'état
    # ------------------------------------------------------------------
    def _state_position(self):
        self.ensure_one()
        return DEAL_STATE_INDEX.get(self.state, -1)

    def _advance_to(self, target_state):
        """Avance l'état sans jamais reculer : rend les boutons idempotents.

        Un second clic sur un bouton déjà appliqué ne fait rien plutôt que de
        réécrire l'état ou de repartir en arrière.
        """
        self.ensure_one()
        if self.state == 'cancel':
            raise UserError(_(
                "Le dossier « %s » est annulé. Remettez-le en brouillon avant de continuer.",
                self.display_name,
            ))
        if self._state_position() < DEAL_STATE_INDEX[target_state]:
            self.state = target_state
            return True
        return False

    # ------------------------------------------------------------------
    # Boutons du workflow
    # ------------------------------------------------------------------
    def action_plan_demo(self):
        """Ouvre un formulaire de démonstration pré-rempli."""
        self.ensure_one()
        self._advance_to('demo')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Planifier une démonstration"),
            'res_model': 'commercial.demo',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_deal_id': self.id,
                'default_partner_id': self.partner_id.id,
                'default_contact_id': self.contact_id.id,
                'default_user_id': self.user_id.id or self.env.user.id,
                'default_company_id': self.company_id.id,
            },
        }

    def action_mark_quotation(self):
        """Passe le dossier à l'état Devis."""
        for deal in self:
            if not deal.quotation_ids:
                raise UserError(_(
                    "Veuillez créer au moins un devis avant de continuer (dossier « %s »).",
                    deal.display_name,
                ))
            deal._advance_to('quotation')
        return True

    def action_mark_signed(self):
        """Passe le dossier à l'état signé. Idempotent."""
        for deal in self:
            if not deal.signed_quotation_pdf:
                raise UserError(_(
                    "Veuillez téléverser le PDF du devis signé avant de marquer le "
                    "dossier « %s » comme signé.", deal.display_name,
                ))
            if not deal.signature_date:
                raise UserError(_(
                    "Veuillez renseigner la date de signature du dossier « %s ».",
                    deal.display_name,
                ))
            # Un second clic ne réécrit rien et ne duplique aucun message.
            if deal._advance_to('signed'):
                if deal.partner_id.commercial_stage != 'client':
                    deal.partner_id.commercial_stage = 'client'
                deal.message_post(body=_(
                    "Devis signé par %s le %s.",
                    deal.signed_by or deal.partner_id.display_name,
                    fields.Date.to_string(deal.signature_date),
                ))
        return True

    def action_attach_invoice(self):
        for deal in self:
            if not deal.invoice_pdf:
                raise UserError(_(
                    "Veuillez téléverser le PDF de la facture avant de continuer "
                    "(dossier « %s »).", deal.display_name,
                ))
            deal._advance_to('invoiced')
            if not deal.invoice_date:
                deal.invoice_date = fields.Date.context_today(deal)
        return True

    def action_close(self):
        for deal in self:
            if not deal.invoice_pdf:
                raise UserError(_(
                    "Impossible de clôturer le dossier « %s » : le PDF de la facture "
                    "est manquant.", deal.display_name,
                ))
            if deal._advance_to('done'):
                deal.closing_date = fields.Date.context_today(deal)
                deal.message_post(body=_("Dossier clôturé."))
        return True

    def action_cancel(self):
        self.filtered(lambda d: d.state != 'cancel').write({'state': 'cancel'})
        return True

    def action_reset_to_draft(self):
        self.filtered(lambda d: d.state != 'prospect').write({'state': 'prospect'})
        return True

    # ------------------------------------------------------------------
    # Actions de consultation
    # ------------------------------------------------------------------
    def action_skip_demo_to_quotation(self):
        """Passe directement au devis, sans démonstration.

        Le bouton n'apparaît que si l'interrupteur est éteint et le dossier à
        l'étape Contact ; les deux contrôles sont répétés ici parce qu'un
        appel RPC ne passe pas par l'arche.

        _advance_to horodate state_since au passage, comme tout changement
        d'étape, et n'a jamais fait reculer un dossier.
        """
        self.ensure_one()
        if self.demo_requested:
            raise UserError(_(
                "Décochez « Démonstration demandée » avant de passer au devis "
                "sans démonstration (dossier « %s »).", self.display_name,
            ))
        if self.state != 'contact':
            raise UserError(_(
                "Ce raccourci ne s'utilise qu'à l'étape Contact (dossier « %s »).",
                self.display_name,
            ))
        self._advance_to('quotation')
        return True

    def action_mark_demo_done(self):
        """Relais vers commercial.demo.action_done.

        Un seul chemin vers « réalisée » : la méthode du modèle porte déjà le
        contrôle d'état et le message d'erreur. En écrire un second ici les
        ferait diverger à la première correction.

        Effet voulu : une démonstration réalisée n'est plus « en cours » (voir
        _compute_current_demo_id), elle bascule donc dans les démonstrations
        précédentes et le formulaire en ligne repropose des valeurs neuves.

        Plus aucun bouton n'y mène depuis le dossier : on clôture depuis la
        fiche de la démonstration, au menu Agenda. La méthode reste pour RPC —
        même statut que action_plan_demo.
        """
        self.ensure_one()
        if not self.current_demo_id:
            raise UserError(_("Aucune démonstration en cours sur ce dossier."))
        return self.current_demo_id.action_done()

    def action_delete_current_demo(self):
        """Suppression volontaire de la démonstration en cours.

        Plus aucun bouton n'y mène : la suppression se fait depuis la fiche de
        la démonstration, au menu Agenda. La méthode reste pour RPC et pour un
        éventuel retour du bouton — même statut que action_plan_demo.
        """
        self.ensure_one()
        if not self.current_demo_id:
            raise UserError(_("Aucune démonstration en cours sur ce dossier."))
        return self._delete_current_demo()

    def action_create_secondary_contact(self):
        """Relais vers la fiche partenaire, pour garder le bouton dans l'onglet."""
        self.ensure_one()
        return self.partner_id.action_create_secondary_contact()

    def action_view_demos(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Démonstrations"),
            'res_model': 'commercial.demo',
            'view_mode': 'list,form,calendar',
            'domain': [('deal_id', '=', self.id)],
            'context': {
                'default_deal_id': self.id,
                'default_partner_id': self.partner_id.id,
                'default_user_id': self.user_id.id or self.env.user.id,
            },
        }
